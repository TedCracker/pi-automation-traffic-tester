"""The "auto" serial port, the 38400 default and the "Ethernet + serial baseline" set."""
import os
import shutil
import socket
import subprocess
import time

import pytest

from traffic_tester import baseline as BL, compare as CMP, factory, plan as PL, profiles as P, system
from traffic_tester.fitness import serial_soak
from traffic_tester.store import Store
from tests.netfix import Pi, free_udp_port


def port(path, kind="usb", usb=True, openable=True):
    return {"path": path, "kind": kind, "usb": usb, "openable": openable, "label": path}


UARTS = [port("/dev/ttyAMA0", "gpio", False), port("/dev/serial0", "gpio", False), port("/dev/ttyAMA10", "debug", False), port("/dev/ttyS0", "ttyS", False)]


@pytest.fixture
def adapters(monkeypatch, tmp_path):
    """adapters(["/dev/ttyUSB0", ...], by_id={"/dev/ttyUSB1": "usb-FTDI_B"}) -> the Pi now has these, besides its own UARTs."""
    monkeypatch.setattr(factory, "_memory", Store(str(tmp_path / "data")))
    byid = tmp_path / "by-id"
    monkeypatch.setattr(factory, "SERIAL_BY_ID_DIR", str(byid))

    def set_(paths, by_id=None):
        monkeypatch.setattr(system, "list_ports", lambda: [port(p) for p in paths] + UARTS)
        shutil.rmtree(byid, ignore_errors=True)
        byid.mkdir()
        for dev, name in (by_id or {}).items():
            os.symlink(dev, byid / name)
    return set_


def test_no_adapter_is_a_clear_error_and_the_pis_own_uarts_are_never_picked(adapters):
    adapters([])
    with pytest.raises(factory.ConfigError, match="No USB-serial adapter found — plug one in or pick the port"):
        factory.resolve_serial_port("auto")
    assert factory.resolve_serial_port("/dev/ttyAMA0") == "/dev/ttyAMA0"            # picked by hand still works


def test_one_adapter_is_used(adapters):
    adapters(["/dev/ttyUSB3"])
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB3" and factory.resolve_serial_port("") == "/dev/ttyUSB3"


def test_an_adapter_that_cannot_be_opened_is_skipped(monkeypatch):
    monkeypatch.setattr(system, "list_ports", lambda: [port("/dev/ttyUSB0", openable=False), port("/dev/ttyACM0", "acm", False)])
    assert factory.resolve_serial_port("auto") == "/dev/ttyACM0"


def test_several_adapters_go_by_the_stable_by_id_name(adapters):
    adapters(["/dev/ttyUSB0", "/dev/ttyUSB1"], by_id={"/dev/ttyUSB0": "usb-ZZZ", "/dev/ttyUSB1": "usb-AAA"})
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB1"
    adapters(["/dev/ttyUSB0", "/dev/ttyUSB1"], by_id={"/dev/ttyUSB1": "usb-ZZZ"})   # one with a by-id name comes before one without
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB1"


def test_the_adapter_used_last_is_preferred_even_when_it_is_renumbered(adapters):
    ids = {"/dev/ttyUSB0": "usb-AAA", "/dev/ttyUSB1": "usb-BBB"}
    adapters(list(ids), by_id=ids)
    factory.remember_serial_port("/dev/ttyUSB1")
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB1"
    adapters(["/dev/ttyUSB0", "/dev/ttyUSB1"], by_id={"/dev/ttyUSB0": "usb-BBB", "/dev/ttyUSB1": "usb-AAA"})      # replugged: the numbers swapped
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB0"
    adapters(["/dev/ttyUSB1"], by_id={"/dev/ttyUSB1": "usb-AAA"})                    # the last one is gone
    assert factory.resolve_serial_port("auto") == "/dev/ttyUSB1"
    factory.remember_serial_port("/dev/ttyAMA0")                                     # a UART is never remembered
    assert factory._memory.get_setting(factory.LAST_SERIAL_KEY) == str(factory.SERIAL_BY_ID_DIR) + "/usb-BBB"


# ---------------------------------------------------------------- defaults
def test_new_serial_tests_are_38400_and_automatic():
    p = P.validate_profile({"name": "x"})
    assert p["serial"]["baud"] == 38400 and p["serial"]["port"] == "auto"


def test_built_in_serial_presets():
    pre = {p["name"]: p for p in P.builtin_presets()}
    for n in ("DER trip test", "SEL-351 / 751 / 651R class (300 series) — 240 msg/s @60 Hz"):
        assert pre[n]["serial"] == {**pre[n]["serial"], "baud": 38400, "port": "auto"}, n
    for p in (serial_soak(), BL.part_profiles()[0]):                               # what took over from "Overnight soak" / "Back-to-back baseline"
        assert p["serial"] == {**p["serial"], "baud": 38400, "port": "auto"}, p["name"]
    orbit = pre["DER transfer trip — Orbit radio (2 s budget)"]
    assert orbit["serial"]["baud"] == 19200                                        # tied to the radio's port: not changed behind anyone's back
    assert "match the radio's serial port" in orbit["info"]["need"] and "38400 recommended" in orbit["info"]["need"]
    for p in P.builtin_presets():
        if p["kind"] == "sniffer":
            assert all(ch["baud"] == 9600 for ch in p["sniff"]["serial"]["channels"]), p["name"]


def test_saved_tests_keep_their_own_speed_and_port(tmp_path):
    st = Store(str(tmp_path))
    a = st.create_profile({"name": "mine", "serial": {"port": "/dev/ttyUSB1", "baud": 19200}})
    st2 = Store(str(tmp_path))                       # the next start of the app
    st2.seed_builtins()
    got = st2.get_profile(a["id"])
    assert got["serial"]["baud"] == 19200 and got["serial"]["port"] == "/dev/ttyUSB1"


# ---------------------------------------------------------------- the baseline set
def test_the_set_is_three_valid_tests():
    a, b, c = BL.part_profiles()
    assert a["transport"] == "serial" and a["serial"]["port"] == "auto" and a["serial"]["baud"] == 38400
    assert b["transport"] == "udp" and b["kind"] == "trip"
    assert c["kind"] == "generator" and c["gen"]["steps"]["enabled"]
    for p in (a, b, c):
        assert P.validate_profile(p) == p
    assert P.validate_profile({"name": "info", "info": BL.INFO})["info"] == BL.INFO      # fits the same limits as every test's info panel


def test_the_direct_cable_is_the_wired_port_on_the_far_pis_network():
    ports = [{"id": "wlan0", "kind": "wifi", "link": True, "ip": "192.168.1.5"}, {"id": "eth1", "kind": "usb_eth", "link": False, "ip": "10.9.0.1"},
             {"id": "eth0", "kind": "eth", "link": True, "ip": "10.5.0.1"}]
    peer = {"host": "192.168.1.6", "ips": ["192.168.1.6", "10.5.0.2"]}
    assert BL.direct_address(peer, ports) == ("eth0", "10.5.0.2")                    # never the Wi-Fi, even though it is how the Pis found each other
    assert BL.direct_address(peer, ports, "eth1") == ("", "")
    assert BL.direct_address({"host": "192.168.1.6", "ips": []}, ports) == ("", "")


def test_an_exact_address_of_a_known_pi_is_used_as_typed():
    peer = {"id": "b", "name": "pi2", "host": "10.0.0.2", "ips": ["10.0.0.2", "10.5.0.2"]}
    ctx = PL.Context({"id": "a", "name": "pi1", "ips": ["10.0.0.1"]}, lambda ref: peer)
    for host in ("10.5.0.2", "10.0.0.2"):
        leg, = PL.plan_trip(P.validate_profile({"name": "x", "transport": "udp", "dest": {"pi": "b", "host": host, "exact": True}}), ctx)
        assert leg.profile["net"]["peer_host"] == host and leg.reflector.id == "b"


# ---------------------------------------------------------------- end to end: two real apps, a socat pair as the null-modem cable
@pytest.fixture
def cable():
    p = subprocess.Popen(["socat", "-d", "-d", "pty,raw,echo=0", "pty,raw,echo=0"], stderr=subprocess.PIPE, text=True)
    paths = []
    while len(paths) < 2:
        line = p.stderr.readline()
        if "PTY is" in line:
            paths.append(line.split("PTY is")[1].strip())
    yield paths
    p.terminate()


@pytest.mark.skipif(shutil.which("socat") is None, reason="needs socat for a serial pair")
def test_auto_ports_resolve_on_each_side_and_are_recorded(monkeypatch, cable):
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        # both apps live in this process: the sender asks first (cable end 0), then the far Pi's reflector (end 1)
        order = iter(cable)
        monkeypatch.setattr(factory, "resolve_serial_port", lambda p: p if not factory.is_auto(p) else next(order))
        monkeypatch.setattr(factory, "remember_serial_port", lambda p: None)
        a.st.runs.start(P.validate_profile({"name": "auto", "transport": "serial", "dest": {"pi": "pi2"}, "interval_ms": 50, "duration_s": 2}))
        a.wait_done()
        r = a.st.store.get_run(a.runs()[0]["id"])
        assert r["verdict"] == "PASS"
        want = {"port": cable[0], "auto": True, "far_port": cable[1]}
        assert r["summary"]["serial_ports"] == want and r["leg"]["serial"] == want
        assert r["profile"]["serial"] == {**r["profile"]["serial"], "port": "auto", "baud": 38400}    # stored as asked: running it again picks again
        assert r["port"] == cable[0] and cable[0] in r["summary"]["transport_desc"]
    finally:
        a.stop()
        b.stop()


def test_no_adapter_refuses_the_start_and_records_nothing(monkeypatch):
    monkeypatch.setattr(system, "list_ports", lambda: list(UARTS))
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        with pytest.raises(factory.ConfigError, match="No USB-serial adapter found"):
            a.st.runs.start(P.validate_profile({"name": "x", "transport": "serial", "dest": {"pi": "pi2"}}))
        with pytest.raises(factory.ConfigError, match="No USB-serial adapter found"):
            a.st.baseline.start("pi2")
        assert a.runs() == [] and a.st.baseline.state()["set"] is None and a.st.claims.held == {}
    finally:
        a.stop()
        b.stop()


def short_parts(cable):
    parts = BL.part_profiles()
    parts[0].update(serial={**parts[0]["serial"], "port": cable[0]}, duration_s=2)
    parts[1].update(duration_s=2, net={**parts[1]["net"], "port": free_udp_port()})
    parts[2]["gen"].update(duration_s=6, steps={**parts[2]["gen"]["steps"], "top_mbps": 5, "fractions": [0.5, 1.0], "step_s": 2})
    return parts


@pytest.fixture
def no_cable_port(monkeypatch):
    """Both apps run on this PC: whatever wired ports the PC has are not the cable between them (loopback is)."""
    monkeypatch.setattr(BL, "direct_address", lambda *a, **k: ("", ""))


@pytest.mark.skipif(shutil.which("socat") is None, reason="needs socat for a serial pair")
def test_the_set_runs_all_three_saves_the_baseline_and_a_second_run_is_compared(monkeypatch, cable, no_cable_port):
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")
    monkeypatch.setattr(BL, "SETTLE_S", 0.3)
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        real = factory.resolve_serial_port
        monkeypatch.setattr(factory, "resolve_serial_port", lambda p: cable[1] if factory.is_auto(p) else real(p))      # the far Pi's "automatic"
        monkeypatch.setattr(factory, "remember_serial_port", lambda p: None)
        a.st.baseline.profiles = short_parts(cable)
        for n in range(2):
            a.st.baseline.start("pi2")
            with pytest.raises(BL.Busy):
                a.st.baseline.start("pi2")
            a.st.baseline.wait(90)
            s = a.st.baseline.state()
            assert not s["running"]
            parts = s["set"]["parts"]
            assert [x["status"] for x in parts] == ["finished"] * 3, parts
            if n == 0:
                assert s["set"]["can_save"] and not s["set"]["saved"] and all(not x["vs"] for x in parts)
                got = a.st.baseline.save()
                assert len(got["saved"]) == 3 and got["missing"] == []
                assert a.st.baseline.state()["set"]["saved"]
                assert sorted(CMP.baselines(a.st.store).values()) == sorted(got["saved"])
            else:
                assert all(x["vs"].startswith("vs baseline:") for x in parts), parts
                assert s["set"]["replaces"] and not s["set"]["saved"]            # saving now would drop the first run's baseline: the page asks
    finally:
        a.st.baseline.stop()
        a.stop()
        b.stop()


@pytest.mark.skipif(shutil.which("socat") is None, reason="needs socat for a serial pair")
def test_serial_only_runs_just_the_serial_part_and_saves_its_baseline(monkeypatch, cable):
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")
    monkeypatch.setattr(BL, "direct_address", lambda *a, **k: pytest.fail("serial only never looks for an Ethernet cable"))
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        real = factory.resolve_serial_port
        monkeypatch.setattr(factory, "resolve_serial_port", lambda p: cable[1] if factory.is_auto(p) else real(p))
        monkeypatch.setattr(factory, "remember_serial_port", lambda p: None)
        a.st.baseline.profiles = short_parts(cable)
        a.st.baseline.start("pi2", "eth9", serial_only=True)                        # a chosen Ethernet port does not matter either
        a.st.baseline.wait(60)
        s = a.st.baseline.state()["set"]
        assert s["serial_only"] and s["note"] == "" and [(x["name"], x["status"]) for x in s["parts"]] == [(P.BASELINE_SERIAL, "finished")], s
        assert len(a.st.baseline.save()["saved"]) == 1 and len(a.runs()) == 1
    finally:
        a.st.baseline.stop()
        a.stop()
        b.stop()


@pytest.mark.skipif(shutil.which("socat") is None, reason="needs socat for a serial pair")
def test_stop_ends_the_whole_set(monkeypatch, cable, no_cable_port):
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        real = factory.resolve_serial_port
        monkeypatch.setattr(factory, "resolve_serial_port", lambda p: cable[1] if factory.is_auto(p) else real(p))
        parts = short_parts(cable)
        parts[0]["duration_s"] = 60
        a.st.baseline.profiles = parts
        a.st.baseline.start("pi2")
        time.sleep(1.5)
        a.st.baseline.stop()
        a.st.baseline.wait(30)
        got = [x["status"] for x in a.st.baseline.state()["set"]["parts"]]
        assert got == ["stopped", "skipped", "skipped"], got
    finally:
        a.stop()
        b.stop()


def loopback_bind_works():
    """WSL's mirrored networking routes 127.0.0.1 through another device, so a socket bound to `lo` gets no answer there. Bound as bind_to_iface does it."""
    r, s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        r.bind(("0.0.0.0", 0))
        r.settimeout(0.5)
        s.settimeout(0.5)
        s.setsockopt(socket.SOL_SOCKET, 25, b"lo\0")
        s.bind(("127.0.0.1", 0))
        s.sendto(b"x", ("127.0.0.1", r.getsockname()[1]))
        data, back = r.recvfrom(1)
        r.sendto(data, back)
        return s.recv(1) == b"x"
    except OSError:
        return False
    finally:
        r.close()
        s.close()


@pytest.mark.skipif(shutil.which("socat") is None, reason="needs socat for a serial pair")
@pytest.mark.skipif(not loopback_bind_works(), reason="this host cannot send over a socket bound to lo: run under 'unshare -Urn' with lo up")
def test_the_network_parts_go_out_of_the_wired_port_to_the_far_address_on_it(monkeypatch, cable, tmp_path):
    """The direct-cable path for real: loopback stands in for the Ethernet cable (the only "wired port" reported), nothing else is patched on the way."""
    monkeypatch.setenv("TT_ASSUME_SYNCED", "1")
    monkeypatch.setattr(BL, "SETTLE_S", 0.3)
    monkeypatch.setattr(system, "test_ports", lambda *a: [{"id": "lo", "kind": "eth", "link": True, "ip": "127.0.0.1"}])
    a, b = Pi("pi1"), Pi("pi2")
    try:
        a.st.peers.add_manual(b.addr, "")
        a.st.baseline.profiles = short_parts(cable)[1:]
        a.st.baseline.start("pi2")
        a.st.baseline.wait(60)
        st = a.st.baseline.state()["set"]
        assert (st["iface"], st["address"], st["note"]) == ("lo", "127.0.0.1", "")
        assert [x["status"] for x in st["parts"]] == ["finished"] * 2, st["parts"]
        udp = a.st.store.get_run(st["parts"][0]["run_id"])
        assert udp["profile"]["net"]["peer_host"] == "127.0.0.1" and udp["profile"]["net"]["iface"] == "lo" and udp["summary"]["received"] > 0
    finally:
        a.st.baseline.stop()
        a.stop()
        b.stop()
