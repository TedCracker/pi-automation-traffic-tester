"""1.14.1: a stale peer address after a restart, clocks that drift apart without internet, and the live round-trip card without jitter / limit."""
import time

import pytest

from traffic_tester import clock as CK, peers as PE, system
from traffic_tester.mbemu import engine as E
from traffic_tester.store import Store
from traffic_tester.update import netops


# ---------------------------------------------------------------- 1. the address the other Pi is reached at
PI1 = {"app": PE.APP_ID, "id": "aaaa1111", "name": "pi1", "version": "1.14.1", "port": 8080, "ips": ["192.168.77.1", "192.168.1.251", "10.42.0.1"]}


def _registry(tmp_path, monkeypatch, answers, my_ips=("192.168.77.2", "192.168.1.252", "10.42.0.1")):
    store = Store(str(tmp_path))
    monkeypatch.setattr(PE.Identity, "ips", staticmethod(lambda: list(my_ips)))
    me = PE.Identity(store)
    reg = PE.PeerRegistry(store, me, probe_timeout=0.2)
    asked = []

    def fetch(host, port):
        asked.append(host)
        got = answers.get(host)
        return (dict(got), "") if got else (None, f"Cannot reach {host}")
    monkeypatch.setattr(reg, "_fetch_info", fetch)
    return store, me, reg, asked


def _saved(host, ips=None, **kw):
    m = {"id": "aaaa1111", "name": "pi1", "host": host, "port": 8080, "password": "", **kw}
    if ips:
        m["ips"] = ips
    return m


def test_stale_saved_address_is_replaced_by_the_one_that_answers_and_remembered(tmp_path, monkeypatch):
    store = Store(str(tmp_path))
    store.set_setting("peers", [_saved("192.168.77.1", ["192.168.77.1", "192.168.1.251"])])
    _, me, reg, _ = _registry(tmp_path, monkeypatch, {"192.168.1.251": PI1})           # after a restart: the cable address is dead
    p = reg.fresh("aaaa1111", 0)
    assert p["reachable"] and p["host"] == "192.168.1.251"
    assert reg.client(p).host == "192.168.1.251"                                       # a test started now goes there
    saved = store.get_setting("peers")[0]
    assert saved["host"] == "192.168.1.251" and saved["ips"][0] == "192.168.1.251"
    assert PE.PeerRegistry(store, me).get("aaaa1111")["host"] == "192.168.1.251"       # and it survives the next restart


def test_addresses_are_saved_while_it_answers_so_a_restart_has_alternates(tmp_path, monkeypatch):
    answers = {"192.168.77.1": PI1, "192.168.1.251": PI1}
    store, _, reg, _ = _registry(tmp_path, monkeypatch, answers)
    reg.add_manual("192.168.77.1")
    del answers["192.168.77.1"]
    again = PE.PeerRegistry(store, reg.me, probe_timeout=0.2)
    monkeypatch.setattr(again, "_fetch_info", reg._fetch_info)
    assert again.fresh("aaaa1111", 0)["host"] == "192.168.1.251"


def test_own_hotspot_address_is_never_tried_and_a_stranger_there_does_not_hide_the_pi(tmp_path, monkeypatch):
    store = Store(str(tmp_path))
    store.set_setting("peers", [_saved("192.168.77.1", ["10.42.0.1", "192.168.1.251"])])
    other = {**PI1, "id": "bbbb2222", "name": "someone else"}
    _, _, reg, asked = _registry(tmp_path, monkeypatch, {"192.168.77.1": other, "192.168.1.251": PI1})
    p = reg.probe("aaaa1111")
    assert p["host"] == "192.168.1.251" and "10.42.0.1" not in asked


def test_password_is_not_offered_to_an_address_only_heard_on_the_network(tmp_path, monkeypatch):
    store = Store(str(tmp_path))
    store.set_setting("peers", [_saved("192.168.77.1", password="secret")])
    _, _, reg, asked = _registry(tmp_path, monkeypatch, {"192.168.1.66": PI1})
    reg.add_mdns({"id": "aaaa1111", "name": "pi1", "host": "192.168.1.66", "port": 8080, "ips": ["192.168.1.66"]})
    reg.probe("aaaa1111")
    assert "192.168.1.66" not in asked


def test_every_address_of_a_port_is_announced(monkeypatch):
    text = ("2: eth0    inet 192.168.77.1/24 brd 192.168.77.255 scope global eth0\\       valid_lft forever\n"
            "2: eth0    inet 192.168.1.251/24 brd 192.168.1.255 scope global secondary eth0\\       valid_lft forever\n")
    assert system.parse_ipv4_by_iface(text) == {"eth0": ["192.168.77.1", "192.168.1.251"]}
    from traffic_tester.gen import node as gnode
    monkeypatch.setattr(system, "interfaces", lambda: [{"name": "eth0", "wired": True, "up": True}])
    monkeypatch.setattr(gnode, "iface_ipv4", lambda n: "192.168.77.1")
    monkeypatch.setattr(system, "ipv4_by_iface", lambda: {"eth0": ["192.168.77.1", "192.168.1.251"]})
    assert PE.Identity.ips() == ["192.168.77.1", "192.168.1.251"]


def test_the_address_that_answers_beats_an_older_one_on_a_shared_network():
    assert PE.choose_address(["192.168.77.2", "192.168.1.252"], ["192.168.77.1", "192.168.1.251"], "192.168.1.251") == "192.168.1.251"


# ---------------------------------------------------------------- 2. clocks
def test_follower_steps_at_any_time_and_the_server_does_not():
    assert "makestep 1 -1" in netops.clock_text("client", "192.168.1.251").splitlines()
    assert "makestep" not in netops.clock_text("serve")


def test_an_older_follower_setup_is_written_again_once(tmp_path):
    store = Store(str(tmp_path))
    me = PE.Identity(store)
    reg = PE.PeerRegistry(store, me)
    store.set_setting("peers", [_saved("192.168.1.251")])
    reg = PE.PeerRegistry(store, me)
    store.set_setting("clock_source", "aaaa1111")
    store.set_setting("clock_applied", {"mode": "client", "server": "192.168.1.251"})   # written by 1.14.0: no step line
    calls = []
    cm = CK.ClockManager(store, me, reg, lambda m, s: calls.append((m, s)) or {"ok": True})
    cm.reconcile()
    cm.reconcile()
    assert calls == [("client", "192.168.1.251")]


def _peer(**kw):
    p = {"name": "pi2", "reachable": True, "host": "192.168.1.252", "ips": ["192.168.1.252"], "skew_ms": 3.0, "skew_unc_ms": 60.0,
         "clock": {"synced": True, "offset_ms": 0.2, "ref_ip": "192.168.1.251", "ref_local": False, "root_delay_ms": 1.0}}
    p.update(kw)
    return p


ME = {"synced": True, "offset_ms": 0.0, "ref_ip": "", "ref_local": True, "root_delay_ms": 0.0}


def test_clock_warnings(monkeypatch):
    monkeypatch.delenv("TT_ASSUME_SYNCED", raising=False)
    ips = ["192.168.1.251"]
    assert CK.compare(ME, ips, _peer(), "pi1")["level"] == "ok"
    far = CK.compare(ME, ips, _peer(skew_ms=-49388980.0), "pi1")                       # what pi2 showed: "synced", 13.7 h behind
    assert far["level"] == "bad" and "13.7 hours" in far["text"]
    slewing = _peer(skew_ms=None, clock={"synced": True, "offset_ms": -49388980.0, "ref_ip": "192.168.1.251"})     # older peer: no time of its own sent
    assert CK.compare(ME, ips, slewing, "pi1")["level"] == "bad"
    radio = _peer(clock={"synced": True, "offset_ms": 0.2, "ref_ip": "192.168.1.251", "ref_local": False, "root_delay_ms": 112.0})
    w = CK.compare(ME, ips, radio, "pi1")
    assert w["level"] == "warn" and "±56 ms" in w["text"]
    apart = _peer(clock={"synced": True, "offset_ms": 0.1, "ref_ip": "1.2.3.4"})
    assert CK.compare({**ME, "ref_ip": "5.6.7.8", "ref_local": False}, ips, apart, "pi1")["level"] == "bad"
    assert CK.compare(ME, ips, _peer(reachable=False, skew_ms=1e7), "pi1")["level"] == "unknown"


# ---------------------------------------------------------------- 3. the live round-trip card
@pytest.mark.parametrize("codec", ["trip", "sim"])
def test_cached_round_trip_figures_keep_jitter_and_limit(codec):
    emu = E.Emulator.__new__(E.Emulator)
    emu.codec = type("C", (), {"trip_frame": codec == "trip"})()
    emu.s = type("S", (), {"rtt_max_ms": 200.0})()
    emu.rtt_ms, emu.rtt_hist = [80.0, 90.0], E.LatHist()
    emu.rtt_hist.add(80.0), emu.rtt_hist.add(90.0)
    emu.rtt_n, emu.rtt_last, emu._jit_sum, emu._jit_n = 2, 90.0, 10.0, 1
    emu.rtt_alarm = emu.rtt_alarm_events = 0
    first, cached = emu.rtt_stats(), emu.rtt_stats()
    for st in (first, cached):
        assert st["jitter_ms"] == 10.0 and st["rtt_max_ms"] == 200.0 and st["one_way_est_ms"] is not None
