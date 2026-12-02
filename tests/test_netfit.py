"""Spec 17: availability / outage metrics (items 3, 4) and the fitness-for-purpose test sets (item 1)."""
import errno
import json
import time

import pytest

from traffic_tester import compare as CMP, profiles as P
from traffic_tester.gen import avail as A, node as G, proto as GP, run as GR, testset as TS
from tests.test_gen_grid import Fake, free_port, run_in_thread, wait_for


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")


# ---------------------------------------------------------------- G.826 style seconds
def kinds(text):
    return list(text.replace(" ", ""))


def test_classify_errored_and_severely_errored():
    sent = {10: 100, 11: 100, 12: 100, 13: 100, 14: 100, 15: 0}
    got = {10: 100, 11: 99, 12: 71, 13: 70, 15: 5}
    assert A.classify(sent, got, 30) == ["g", "e", "e", "s", "s"]          # 29 % errored, exactly 30 % severely, nothing = severely; a second with nothing sent is not counted
    assert A.classify(sent, got, 1) == ["g", "s", "s", "s", "s"]            # the threshold is configurable


def test_nine_ses_are_not_unavailable_ten_are():
    r = A.g826(kinds("g" * 5 + "s" * 9 + "g" * 5))
    assert r["uas"] == 0 and r["ses"] == 9 and r["es"] == 9 and r["availability_pct"] == 100
    r = A.g826(kinds("g" * 5 + "s" * 10 + "g" * 15))
    assert r["uas"] == 10 and r["ses"] == 0 and r["es"] == 0 and r["unavailable_periods"] == 1       # the 10 seconds that start it are unavailable time
    assert r["availability_pct"] == pytest.approx(100 * 20 / 30, abs=1e-4)


def test_unavailable_time_ends_only_after_ten_good_seconds():
    r = A.g826(kinds("s" * 10 + "g" * 9 + "s" + "g" * 10 + "e"))
    assert r["uas"] == 20 and r["es"] == 1 and r["ses"] == 0              # 9 good then a bad one: still unavailable; the next 10 are available again
    r = A.g826(kinds("s" * 10 + "e" * 10))
    assert r["uas"] == 10 and r["es"] == 10                                 # errored but not severely errored seconds end unavailable time
    r = A.g826(kinds("s" * 10 + "g" * 9))
    assert r["uas"] == 19                                                   # the run ends before the exit rule is met
    r = A.g826(kinds("s" * 9 + "g" + "s" * 9))
    assert r["uas"] == 0 and r["ses"] == 18                                 # not consecutive
    assert A.g826([])["availability_pct"] is None


def test_second_counter_round_trip_over_hours():
    c = A.SecCounter()
    base = 1_800_000_000
    for sec, n in [(base, 3), (base, 2), (base + 1, 1), (base + 7200, 9), (base + 1, 4)]:
        c.add(sec, n)
    w = json.loads(json.dumps(c.to_wire()))
    assert A.from_wire(w) == {base: 5, base + 1: 5, base + 7200: 9}
    big = A.SecCounter()
    for i in range(7 * 86400):
        big.add(base + i, 100)
    assert len(json.dumps(big.to_wire())) < 200_000                          # a 7-day run stays small on the wire


def test_longest_run_of_lost_packets():
    assert A.longest_run(set()) == 0
    assert A.longest_run({5}) == 1
    assert A.longest_run({1, 2, 3, 7, 8, 20}) == 3
    assert A.longest_run({1, 2}, extra=9) == 9
    t = GP.SeqTracker()
    for seq in (0, 1, 6, 7, 3, 12):                                          # 3 arrives late: the run 2..5 is split
        t.see(seq)
    assert A.longest_run(t.missing, t.max_overflow_gap) == 4


# ---------------------------------------------------------------- outages
def test_threshold_and_send_interval():
    assert A.send_interval_s(100) == pytest.approx(0.01)
    assert A.threshold_s(0.01, 3, 20) == pytest.approx(0.03)
    assert A.threshold_s(0.001, 3, 20) == pytest.approx(0.02)               # floor
    assert A.send_interval_s(10, burst=5, gap_s=0.5) == pytest.approx(0.5)
    assert A.hist_bucket(99) == 0 and A.hist_bucket(100) == 1 and A.hist_bucket(60_000) == 4


STREAM = {"id": 0, "type": "udp", "rate": {"pps": 100}, "size": {"mode": "fixed", "size": 80}}


def feed(rx, seqs, t0=1_800_000_000_000_000_000):
    for seq in seqs:                                                        # packet n sent at n*10 ms and arriving 1 ms later
        rx.on_packet(seq, t0 + seq * 10_000_000, t0 + seq * 10_000_000 + 1_000_000, 80, 100.0 + seq * 0.01)


def test_outage_detection_boundary():
    rx = G.RxStat(dict(STREAM))
    assert rx.thr_s == pytest.approx(0.03)
    feed(rx, [0, 1, 3, 4])                                                   # one lost: 20 ms gap, below the limit
    assert rx.outages.count == 0
    feed(rx, [10, 11])                                                       # 5..9 lost: 60 ms of nothing
    assert rx.outages.count == 1
    o = rx.outages.items[0]
    assert o["ms"] == pytest.approx(60, abs=0.5) and o["lost"] == 5
    n = G.RxStat({**STREAM, "avail": {"outage_intervals": 10}})
    feed(n, [0, 1, 10, 11])                                                  # 90 ms, limit now 100 ms
    assert n.outages.count == 0


def tx_dict(n, pauses=(), t0=1_800_000_000_000_000_000):
    return {"first_ns": t0, "last_ns": t0 + (n - 1) * 10_000_000, "pauses": [list(p) for p in pauses], "seq_end": n}


def test_outages_at_the_edges_and_paused_stream():
    t0 = 1_800_000_000_000_000_000
    rx = G.RxStat(dict(STREAM))
    feed(rx, range(100, 200))                                                # nothing for the first second, nothing after 2 s
    log = A.stream_outages(tx_dict(400), rx.result(), rx.thr_s)
    assert log.count == 2 and log.items[0]["from_start"] and log.items[0]["ms"] == pytest.approx(1000, abs=1)
    assert log.items[1]["open"] and log.items[1]["ms"] == pytest.approx(2000, abs=1)
    nothing = A.stream_outages(tx_dict(400), G.RxStat(dict(STREAM)).result(), 0.03)
    assert nothing.count == 1 and nothing.items[0]["open"] and nothing.items[0]["ms"] == pytest.approx(3990, abs=1)
    quiet = G.RxStat(dict(STREAM))                                           # the sender was switched off from 0.5 s to 1.5 s: not an outage
    for seq, t_ms, now in [(0, 0, 0.0), (1, 10, 0.01), (2, 1500, 1.5), (3, 1510, 1.51)]:
        quiet.on_packet(seq, t0 + t_ms * 1_000_000, t0 + t_ms * 1_000_000, 80, now)
    assert quiet.outages.count == 1
    tx = {"first_ns": t0, "last_ns": t0 + 1_510_000_000, "pauses": [[t0 + 10_000_001, t0 + 1_500_000_000]], "seq_end": 4}
    assert A.stream_outages(tx, quiet.result(), 0.03).count == 0


def test_stream_report_and_older_pi():
    tx = G.TxStat(dict(STREAM))
    rx = G.RxStat(dict(STREAM))
    t0 = 1_800_000_000_000_000_000
    for i in range(3000):                                                    # 30 s at 100/s; 12 s of it lost
        t = t0 + i * 10_000_000
        tx.offered(t, 1, i + 1)
        if not 500 <= i < 1700:
            rx.on_packet(i, t, t, 80, 100 + i * 0.01)
    r = A.stream_report(tx.result(), rx.result(), rx.thr_s, 30)
    assert r["avail"]["uas"] == 12 and r["avail"]["availability_pct"] == pytest.approx(60)
    assert r["avail"]["longest_loss_pkts"] == 1200
    assert r["outages"]["count"] == 1 and r["outages"]["max_ms"] == pytest.approx(12010, abs=1)
    assert r["outages"]["list"][0]["start_s"] == pytest.approx(4.99) and r["outages"]["list"][0]["end_s"] == pytest.approx(17.0)
    assert r["outages"]["hist"] == [0, 0, 0, 1, 0]
    assert A.stream_report({"pkts": 1}, rx.result(), 0.03, 30) is None        # a Pi with the older version sends no per-second counts


def test_lost_tail_counts_in_the_longest_run():
    tx, rx = G.TxStat(dict(STREAM)), G.RxStat(dict(STREAM))
    t0 = 1_800_000_000_000_000_000
    for i in range(100):
        tx.offered(t0 + i * 10_000_000, 1, i + 1)
    feed(rx, range(40))
    assert A.stream_report(tx.result(), rx.result(), 0.03, 30)["avail"]["longest_loss_pkts"] == 60


def test_sender_keeps_going_when_the_network_is_down():
    cfg = {"id": 0, "name": "x", "type": "udp", "dst_ip": "127.0.0.1", "dst_port": free_port(), "rate": {"pps": 200}, "size": {"mode": "fixed", "size": 80}, "duration_s": 1.0}
    st = G.TxStat(cfg)
    snd = G.Sender(cfg, "lo", st, time.monotonic())

    def down(fd, n):
        raise OSError(errno.ENETUNREACH, "no route")
    snd.tx.send = down
    snd.start()
    snd.join(5)
    assert snd.error is None and st.unsent > 100 and st.unsent == st.pkts == st.seq_end


def test_row_seconds_only_for_very_long_runs():
    assert A.row_seconds(86400) == 1 and A.row_seconds(86401) == 10 and A.row_seconds(None) == 1


# ---------------------------------------------------------------- profiles
def test_fitness_presets_are_valid_and_explained():
    fit = [p for p in P.builtin_presets() if p["kind"] == "generator" and p["gen"]["testset"]["group"] == "fit"]
    names = [p["name"] for p in fit]
    assert len(fit) == 11 and len(set(names)) == 11
    for p in fit:
        P.validate_profile(p)
        assert p["builtin"] and p["gen"]["testset"]["enabled"] and len(p["name"]) <= 80
        assert all(p["info"][k].strip() for k, _ in P.INFO_SECTIONS), p["name"]
        for s in p["gen"]["streams"]:
            t = s["target"]
            assert t["example"] and t["latency_basis"] == "half_rtt" and s["rtt_probe_pps"] > 0
    tt = {p["name"].split()[2]: p["gen"]["streams"][0]["target"]["max_latency_ms"] for p in fit if p["name"].startswith("IEC 61850-5")}
    assert tt == {"TT1": 1000, "TT2": 500, "TT3": 100, "TT4": 20, "TT5": 10, "TT6": 3}
    dtt = next(p for p in fit if p["name"].startswith("Utility DTT"))["gen"]["streams"][0]["target"]
    assert dtt["max_latency_ms"] == 60 and dtt["min_availability_pct"] == 99.9
    assert {p["gen"]["duration_s"] for p in fit if p["name"].startswith("Soak")} == {86400, 7 * 86400}
    fo = next(p for p in fit if p["name"].startswith("Failover"))
    assert fo["gen"]["avail"]["failover"] and fo["gen"]["avail"]["outage_intervals"] == 3 and fo["gen"]["streams"][0]["target"]["max_outage_ms"] == 1000


def test_old_saved_profile_and_result_still_load():
    old = {"name": "old", "kind": "generator", "net": {"peer_host": "127.0.0.1"},
           "gen": {"streams": [{"name": "a", "target": {"max_loss_pct": 0.1}}], "duration_s": 5, "rule": {"max_loss_pct": 1}}}
    p = P.validate_profile(old)
    assert p["gen"]["avail"]["ses_loss_pct"] == 30 and p["gen"]["rule"]["min_availability_pct"] is None and p["gen"]["streams"][0]["target"]["latency_basis"] == "one_way"
    summary = {"kind": "generator", "totals": {"tx_pkts": 10, "rx_pkts": 10, "tx_mbps": 1, "rx_mbps": 1, "loss_pct": 0}, "streams": [{"name": "a", "jitter_ms": 1}]}
    head = dict((h[0], h[3]) for h in CMP.headline({"summary": summary, "profile": p}))
    assert head["avail"] is None and head["outage"] is None and head["loss"] == 0
    from traffic_tester import report as R
    assert R._avail_block(summary) == []


def test_half_rtt_availability_and_outage_limits():
    m = {"loss_pct": 0, "rtt_ms": {"p99": 100.0}, "lat_ms": None, "jitter_ms": 1, "rx_mbps": 1, "tx_pkts": 10, "warnings": [],
         "avail": {"availability_pct": 99.5}, "outages": {"max_ms": 1500, "count": 1}}
    c = {x["key"]: x for x in TS.judge("a", m, {"max_latency_ms": 60, "latency_basis": "half_rtt", "min_availability_pct": 99.9, "max_outage_ms": 1000})}
    assert c["latency"]["value"] == 50 and c["latency"]["pass"] and "RTT/2" in c["latency"]["label"]       # judged without synced clocks
    assert c["availability"]["pass"] is False and c["outage"]["pass"] is False
    c2 = TS.judge("a", {**m, "avail": None, "outages": None, "rtt_ms": None}, {"max_latency_ms": 60, "latency_basis": "half_rtt", "min_availability_pct": 99, "max_outage_ms": 1})
    assert [x["pass"] for x in c2 if x["key"] != "loss"] == [None, None, None]
    x = {"name": "a", "loss_pct": 0, "jitter_ms": 1, "lat_ms": None, "rtt_ms": {"p99": 200.0}, "warnings": [], "avail": {"availability_pct": 90}, "outages": {"max_ms": 5000}}
    v = GR.verdict({"streams": [x], "totals": {"tx_pkts": 1, "rx_pkts": 1, "rx_mbps": 1}, "clocks": {}},
                   {"max_latency_ms": 60, "latency_percentile": 99, "latency_basis": "half_rtt", "min_availability_pct": 99, "max_outage_ms": 1000})
    assert len(v["reasons"]) == 3


# ---------------------------------------------------------------- a whole run on loopback
def prof(duration, **gen):
    s = {"name": "trip", "type": "udp", "rate": {"pps": 100}, "size": {"mode": "fixed", "size": 80}, "dst_port": free_port(), "rtt_probe_pps": 20}
    return P.validate_profile({"name": "fo", "kind": "generator", "net": {"peer_host": "127.0.0.1"},
                               "gen": {"streams": [s], "local_host": "127.0.0.1", "duration_s": duration, "rule": {"max_loss_pct": None, "max_outage_ms": 500}, **gen}})


def test_a_run_with_the_link_down_for_a_while_reports_the_outage_and_shows_it_live(monkeypatch):
    real = G.RxStat.on_packet
    down = {"on": False}
    monkeypatch.setattr(G.RxStat, "on_packet", lambda self, *a: None if down["on"] else real(self, *a))
    ev = []
    run, t = run_in_thread(prof(8, avail={"failover": True}), ev)
    assert wait_for(lambda: run.status == "running")
    time.sleep(2.0)
    t0 = time.monotonic()
    down["on"] = True
    time.sleep(2.5)
    down["on"] = False
    length = time.monotonic() - t0
    t.join(20)
    s = run.result
    x = s["streams"][0]
    assert x["outages"]["count"] == 1, x["outages"]
    assert x["outages"]["max_ms"] / 1000 == pytest.approx(length, abs=0.2)
    assert x["avail"]["ses"] >= 2 and x["avail"]["uas"] == 0
    assert not s["verdict"]["pass"] and "longest outage" in " ".join(s["verdict"]["reasons"])
    live = [e.get("link_down_s") for e in ev if e.get("ev") == "gstate"]
    assert max(v for v in live if v) >= 1.0 and live[-1] is None
    assert s["totals"]["avail"]["outages"] == 1
    from traffic_tester import report as R
    assert R._avail_block(s)
