"""SEL relay behaviour of the Real Mirrored Bits load (realism "sel"), one test per documented behaviour.  Sources and page numbers:
docs/research/SEL-MIRRORED-BITS.md.  Time is injected (integer clock / virtual two-end harness), so every transition is checked exactly."""
import pytest

from mbecho import run_echo
from test_mbemu import NOM, Clock, FakeLink, feed, good
from traffic_tester.mbemu import Emulator, Settings, get_codec
from traffic_tester.mbemu.codec import Framer
from traffic_tester.mbemu.pairing import far_settings

MS = 1_000_000


def make_sel(**kw):
    kw.setdefault("baud", 9600)
    kw.setdefault("trip_every_s", 0)
    kw.setdefault("echo", "off")
    kw.setdefault("resync", False)
    s = Settings.from_dict({"proto": "A", "tx_id": 1, "rx_id": 2, **kw})
    assert s.sel
    clk, link = Clock(), FakeLink()
    e = Emulator(s, link, "t", mono=clk, real=lambda: clk.t)
    e.begin(0)
    orig = e._tx_step
    e._tx_step = lambda now: (setattr(e, "_next_tx", now), orig(now))[1]      # every pass is one message slot, on schedule
    return e, link, clk


def up(e, link, clk, bits=0):
    for i in (1, 2):
        feed(e, link, clk, i * NOM, good(bits))
    assert e.ch.rok == 1
    return 2 * NOM


def step_at(e, clk, t):
    clk.t = t
    e.step()


# ------------------------------------------------------------------ settings: defaults are SEL's, the Timed codec is unchanged
def test_new_settings_default_to_documented_sel_values():
    s = Settings()
    assert s.realism == "sel" and s.codec == "sim" and s.sel
    assert s.rok_n == 2                       # SEL-311C H.2: two consecutive good messages
    assert s.rmb_fl == "PPPPPPPP"             # SEL-487B RMBnFL default P (hold); SEL-311C RXDFLT default XXXXXXXX
    assert s.rmb_pu == [1] * 8 and s.rmb_do == [1] * 8      # RMBnPU / RMBnDO default 1
    assert s.rbad_pu_s == 10.0                # SEL-487B RBADPU default 10 s
    assert s.cbad_pct() == 2.0                # SEL-487B CBADPU default 20000 ppm
    assert s.fail_states() == [None] * 8


def test_timed_codec_and_legacy_keep_the_old_rules():
    for d in ({"codec": "trip"}, {"realism": "legacy"}):
        s = Settings.from_dict(d)
        assert not s.sel and s.cbad_pct() == 10.0
        assert s.late_limit_ns() == max(int(1.5 * s.nominal_ns()), 5 * MS)
    assert Settings.from_dict({"codec": "trip", "tx_id": 9, "rx_id": 3}).tx_id == 9      # IDs 0-31 still allowed there


def test_sel_ranges_are_enforced():
    with pytest.raises(ValueError, match="1..4"):
        Settings.from_dict({"tx_id": 9})
    with pytest.raises(ValueError, match="1..8"):
        Settings.from_dict({"rmb_pu": [9] + [1] * 7})
    with pytest.raises(ValueError, match="RMBnFL"):
        Settings.from_dict({"rmb_fl": "PP"})
    with pytest.raises(ValueError, match="RMBnFL"):
        Settings.from_dict({"rmb_fl": "PPPPPPP2"})
    assert Settings.from_dict({"realism": "legacy", "tx_id": 9, "rx_id": 3}).tx_id == 9
    assert Settings.from_dict({"rmb_fl": "01PXpx10"}).fail_states() == [0, 1, None, None, None, None, 1, 0]


def test_mirror_image_keeps_sel_settings():
    far = Settings.from_dict(far_settings({"proto": "A", "tx_id": 1, "rx_id": 2, "rmb_fl": "0PPPPPP1", "rate_mode": "paced"}))
    assert far.sel and far.tx_id == 2 and far.rx_id == 1 and far.rmb_fl == "0PPPPPP1" and far.rate_mode == "paced"


# ------------------------------------------------------------------ message rate: TXMODE = N / P (SEL-487B Table 4.18)
@pytest.mark.parametrize("baud,paced_ms", [(38400, 3.0), (19200, 3.0), (57600, 3.0)])
def test_paced_mode_never_sends_faster_than_3_ms(baud, paced_ms):
    s = Settings.from_dict({"baud": baud, "rate_mode": "paced"})
    assert s.nominal_ns() == int(paced_ms * MS)
    assert Settings.from_dict({"baud": baud}).nominal_ns() < s.nominal_ns()     # normal = back to back, faster


@pytest.mark.parametrize("baud,table_ms", [(9600, 4.0), (4800, 8.0)])
def test_paced_mode_at_low_speed_is_the_wire_time(baud, table_ms):
    s = Settings.from_dict({"baud": baud, "rate_mode": "paced"})
    wire = int(round(4 * 10 * 1e9 / baud))                                      # our 4-character message is a little longer than SEL's
    assert s.nominal_ns() == max(wire, int(table_ms * MS))
    assert s.nominal_ns() == Settings.from_dict({"baud": baud}).nominal_ns()    # SEL: paced = normal at 9600 and 4800


def test_paced_emulator_sends_at_the_paced_period():
    s = Settings.from_dict({"proto": "A", "tx_id": 1, "rx_id": 2, "baud": 38400, "rate_mode": "paced", "echo": "off", "trip_every_s": 0})
    clk, link = Clock(), FakeLink()
    e = Emulator(s, link, "t", mono=clk, real=lambda: clk.t)
    e.begin(0)
    for _ in range(1000):                       # 100 ms in 0.1 ms steps
        clk.t += MS // 10
        e.step()
    assert 33 <= len(link.sent) <= 35           # one every 3 ms (~333 per second), not one every 1.04 ms


# ------------------------------------------------------------------ ROK: a late message is not an error, a 3-message silence is
def test_one_late_message_does_not_drop_rok():
    e, link, clk = make_sel()
    t = up(e, link, clk)
    assert e.ch.late_ns == 3 * NOM + 1 or e.ch.late_ns == 3 * NOM            # 3 message times at 9600 (12.5 ms) > the 5 ms host floor
    feed(e, link, clk, t + int(2.5 * NOM), good(0))                          # 2.5 message times late: the old rules rejected this ('timing')
    assert e.ch.rok == 1 and e.ch.rejects["timing"] == 0


def test_rok_drops_when_no_message_came_in_three_message_times():
    e, link, clk = make_sel()
    t = up(e, link, clk)
    step_at(e, clk, t + 3 * NOM - MS)
    assert e.ch.rok == 1
    step_at(e, clk, t + 3 * NOM + 11 * MS)                                   # housekeeping runs every 10 ms
    assert e.ch.rok == 0 and e.ch.rejects["missing"] == 1
    drop = [x for x in e.events if x[2] == "ROK" and x[3] == 0][0]
    assert abs(drop[0] - (t + 3 * NOM)) <= 2 * MS                           # stamped at the deadline, not at the check


def test_rok_comes_back_after_two_consecutive_good_messages():
    e, link, clk = make_sel()
    t = up(e, link, clk)
    t += 4 * NOM
    step_at(e, clk, t + 11 * MS)
    assert e.ch.rok == 0
    t = clk.t
    feed(e, link, clk, t + NOM, good(0))
    assert e.ch.rok == 0
    feed(e, link, clk, t + 2 * NOM, good(0))
    assert e.ch.rok == 1


# ------------------------------------------------------------------ fail state (RMBnFL) goes through the security counts
def _drop(e, link, clk, t):
    step_at(e, clk, t + 3 * NOM + 11 * MS)
    assert e.ch.rok == 0
    return clk.t


def test_fail_state_hold_keeps_the_last_valid_value():
    e, link, clk = make_sel(rmb_fl="PPPPPPPP")
    t = up(e, link, clk, bits=0b1)
    assert e.rx.value == 0b1
    t = _drop(e, link, clk, t)
    for i in range(20):
        step_at(e, clk, t + (i + 1) * NOM)
    assert e.rx.value == 0b1 and e.io.outs[0] == 1


def test_fail_state_zero_passes_the_dropout_count_message_by_message():
    e, link, clk = make_sel(rmb_fl="0PPPPPPP", rmb_do=[3] + [1] * 7)
    t = up(e, link, clk, bits=0b11)
    t = _drop(e, link, clk, t)
    assert e.rx.value == 0b11                   # nothing jumps when ROK drops
    for n in (1, 2):
        step_at(e, clk, t + n * NOM)
        assert e.rx.value == 0b11, n
    step_at(e, clk, t + 3 * NOM)
    assert e.rx.value == 0b10                   # RMB1 after RMB1DO = 3 message slots; RMB2 (P) held


def test_fail_state_one_passes_the_pickup_count():
    e, link, clk = make_sel(rmb_fl="1PPPPPPP", rmb_pu=[2] + [1] * 7)
    t = up(e, link, clk, bits=0)
    t = _drop(e, link, clk, t)
    step_at(e, clk, t + NOM)
    assert e.rx.value == 0
    step_at(e, clk, t + 2 * NOM)
    assert e.rx.value == 1


def test_start_up_values_before_any_message():
    e, _, _ = make_sel(rmb_fl="1P0PPPP1")
    assert e.rx.value == 0b10000001             # 'hold' has nothing to hold yet: 0


def test_after_recovery_data_runs_through_the_counts_again():
    e, link, clk = make_sel(rmb_pu=[2] + [1] * 7)
    t = up(e, link, clk, bits=0)
    t = _drop(e, link, clk, t)
    for n in (1, 2):
        feed(e, link, clk, t + n * NOM, good(1))
    assert e.ch.rok == 1 and e.rx.value == 0    # ROK is back on the 2nd message; that message is the 1st count of RMB1PU = 2
    feed(e, link, clk, t + 3 * NOM, good(1))
    assert e.rx.value == 1


# ------------------------------------------------------------------ attention / re-sync (SEL-311C H.3)
def test_codec_attention_message():
    c = get_codec()
    m = c.encode_att(0b110)
    assert len(m) == 4 and c.looks_like_start(m[0])
    d = c.decode(Framer.plain(m))
    assert d.att and d.ok_structure and d.copies == [0b110] * 3 and d.msg_id is None
    assert not c.decode(Framer.plain(c.encode(0b110, 2))).att


def test_two_consecutive_errors_start_attention_with_our_txid():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    bad = bytearray(good(0))
    bad[2] ^= 1                                          # copies disagree: data redundancy error
    feed(e, link, clk, t + NOM, bytes(bad))
    assert e.att_tx is None                              # one error: still data
    feed(e, link, clk, t + 2 * NOM, bytes(bad))
    assert e.att_tx == 1 << 1 and e.att_events == 1
    step_at(e, clk, t + 3 * NOM)
    assert link.sent[-1] == get_codec().encode_att(1 << 1)
    feed(e, link, clk, t + 4 * NOM, get_codec().encode_att((1 << 1) | (1 << 2)))      # our TXID came back with the other end's
    assert e.att_tx is None
    step_at(e, clk, t + 5 * NOM)
    assert link.sent[-1] == get_codec().encode(0, 1)


def test_attention_without_our_txid_drops_rok_and_we_join_it():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    feed(e, link, clk, t + NOM, get_codec().encode_att(1 << 2))
    assert e.ch.rok == 0 and e.ch.rejects["resync"] == 1
    assert e.att_tx == (1 << 2) | (1 << 1)
    step_at(e, clk, t + 2 * NOM)
    assert link.sent[-1] == get_codec().encode_att(0b110)


def test_attention_with_only_our_txid_is_corruption_unless_loopback():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    feed(e, link, clk, t + NOM, get_codec().encode_att(1 << 1))
    assert e.ch.rok == 0 and e.att_tx == 1 << 1
    e2, link2, clk2 = make_sel(resync=True, loopback_test=True, rx_id=1)
    e2.att_tx = 1 << 1
    feed(e2, link2, clk2, NOM, get_codec().encode_att(1 << 1))
    assert e2.att_tx is None                             # loopback on: own TXID back is expected, data resumes


def test_attention_is_not_counted_as_an_error_or_as_data():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    e.att_tx = 1 << 1
    for n in range(1, 6):
        feed(e, link, clk, t + n * NOM, get_codec().encode_att(0b110))
    assert e.err_run == 0 and e.att_tx is None and e.ch.msgs_good == 2


def test_silence_counts_as_errors_and_starts_attention():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    step_at(e, clk, t + 3 * NOM + 11 * MS)
    assert e.err_run == 1 and e.att_tx is None
    step_at(e, clk, t + 7 * NOM + 22 * MS)
    assert e.att_tx == 1 << 1


def test_two_good_data_messages_end_our_attention():
    e, link, clk = make_sel(resync=True)
    t = up(e, link, clk)
    e.att_tx = 1 << 1
    feed(e, link, clk, t + NOM, good(0))
    assert e.att_tx is not None
    feed(e, link, clk, t + 2 * NOM, good(0))
    assert e.att_tx is None


# ------------------------------------------------------------------ two ends: a one-way outage takes both directions down
SEL = {"realism": "sel", "resync": True}


def test_one_way_outage_takes_both_directions_down_with_sel_resync():
    ea, eb = run_echo(delay_ms=2, loss=0.0, seconds=3.0, blackout_every_s=1.0, blackout_ms=200, blackout_from_s=1.0, direction="a2b", a=SEL, b=SEL)
    assert eb.ch.rok_drops >= 1 and eb.att_events >= 1
    assert ea.ch.rok_drops >= 1 and ea.ch.rejects["resync"] >= 1           # A heard B's attention: its own direction went down too
    assert ea.ch.rok == 1 and eb.ch.rok == 1 and ea.att_tx is None and eb.att_tx is None    # and both came back


def test_one_way_outage_leaves_the_other_direction_up_without_resync():
    ea, eb = run_echo(delay_ms=2, loss=0.0, seconds=3.0, blackout_every_s=1.0, blackout_ms=200, blackout_from_s=1.0, direction="a2b",
                      a={"realism": "sel", "resync": False}, b={"realism": "sel", "resync": False})
    assert eb.ch.rok_drops >= 1 and ea.ch.rok_drops == 0


def test_sel_end_recovers_against_an_older_emulator():
    ea, eb = run_echo(delay_ms=2, loss=0.0, seconds=3.0, blackout_every_s=1.0, blackout_ms=200, blackout_from_s=1.0, a=SEL, b={"realism": "legacy"})
    assert ea.att_events >= 1                                                 # A sent attention the older end does not know ...
    assert ea.ch.rok == 1 and eb.ch.rok == 1 and ea.att_tx is None           # ... and both ends are back up after the outage


def test_two_sel_ends_recover_from_a_two_way_outage():
    ea, eb = run_echo(delay_ms=2, loss=0.0, seconds=4.0, blackout_every_s=1.5, blackout_ms=300, blackout_from_s=1.0, a=SEL, b=SEL)
    assert ea.ch.rok == 1 and eb.ch.rok == 1 and ea.att_tx is None and eb.att_tx is None
    assert ea.status()["resync"]["started"] >= 1 and ea.summary()["mirrored"]["sel_behaviour"] is True


# ------------------------------------------------------------------ saved tests keep the old rules; the paced preset
def test_saved_sim_tests_are_pinned_to_the_old_rules_once(tmp_path):
    import json
    from traffic_tester import profiles as P
    from traffic_tester.store import Store
    st = Store(str(tmp_path))
    old = st.create_profile({"name": "old sim", "transport": "serial", "mode": "mirrored", "mirrored": {"codec": "sim"}})
    keep = st.create_profile({"name": "explicit sel", "transport": "serial", "mode": "mirrored", "mirrored": {"codec": "sim", "settings": {"realism": "sel"}}})
    timed = st.create_profile({"name": "timed", "transport": "serial", "mode": "mirrored", "mirrored": {"codec": "trip"}})
    st.db.execute("DELETE FROM settings WHERE key='mb_realism_pinned'")         # as if these were saved by the version before the SEL alignment
    st2 = Store(str(tmp_path))
    assert st2.get_profile(old["id"])["mirrored"]["settings"]["realism"] == "legacy"
    assert st2.get_profile(keep["id"])["mirrored"]["settings"]["realism"] == "sel"
    assert "realism" not in (st2.get_profile(timed["id"])["mirrored"].get("settings") or {})
    assert not Settings.from_dict(P.validate_profile(st2.get_profile(old["id"]))["mirrored"]["settings"]).sel
    new = st2.create_profile({"name": "new sim", "transport": "serial", "mode": "mirrored", "mirrored": {"codec": "sim"}})
    st3 = Store(str(tmp_path))                                                    # the pin ran once: a test saved afterwards gets the SEL rules
    assert "realism" not in (st3.get_profile(new["id"])["mirrored"].get("settings") or {})
    assert Settings.from_dict(st3.get_profile(new["id"])["mirrored"].get("settings") or {}).sel
    raw = json.loads(st3.db.execute("SELECT json FROM profiles WHERE id=?", (old["id"],)).fetchone()["json"])
    assert raw["mirrored"]["settings"]["realism"] == "legacy"


def test_sel400_paced_preset_is_sel_paced_and_says_it_is_not_wire_compatible():
    from traffic_tester import profiles as P
    ps = {p["name"]: p for p in P.builtin_presets()}
    p = P.validate_profile(ps["SEL-400 series \u2014 paced TXMODE=P (3 ms)"])
    s = Settings.from_dict({**p["mirrored"]["settings"], "baud": p["serial"]["baud"], "codec": p["mirrored"]["codec"]})
    assert p["mirrored"]["codec"] == "sim" and s.sel and s.rate_mode == "paced" and s.nominal_ns() == 3 * MS
    assert s.rmb_fl == "PPPPPPPP" and s.relay_model == "sel400p"
    text = p["description"] + " " + " ".join(p["info"].values())
    assert "not wire-compatible with SEL relays" in text.lower() or "NOT wire-compatible with SEL relays" in text
    assert "not a radio throttle" in text
    assert ps["SEL-351 / 751 / 651R class (300 series) — 240 msg/s @60 Hz"]["mirrored"]["codec"] == "trip"          # the Timed preset keeps its codec
