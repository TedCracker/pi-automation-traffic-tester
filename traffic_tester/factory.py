"""Build a transport from a profile."""
from __future__ import annotations

import copy
import os
from typing import Dict, List, Optional

from . import system
from .transports import SerialTransport, TcpTransport, Transport, UdpTransport


class ConfigError(Exception):
    pass


SERIAL_BY_ID_DIR = "/dev/serial/by-id"
LAST_SERIAL_KEY = "serial_auto_last"          # setting: the adapter used successfully last on this Pi (its by-id name when it has one)
NO_ADAPTER = "No USB-serial adapter found \u2014 plug one in or pick the port"
_memory = None                                # the app's store (get_setting / set_setting); None = nothing is remembered


def use_store(store) -> None:
    global _memory
    _memory = store


def _by_id() -> Dict[str, str]:
    """{real device path: its stable /dev/serial/by-id link}"""
    out: Dict[str, str] = {}
    try:
        names = sorted(os.listdir(SERIAL_BY_ID_DIR))
    except OSError:
        return out
    for n in names:
        link = os.path.join(SERIAL_BY_ID_DIR, n)
        out.setdefault(os.path.realpath(link), link)
    return out


def usb_adapters() -> List[dict]:
    """The USB-serial adapters of this Pi, [{"path", "id"}], those with a /dev/serial/by-id name first (in name order). The Pi's own UARTs
    (console, Bluetooth, GPIO, debug connector) are never in this list. `test` ports (virtual pairs of the tests) count as adapters."""
    ids = _by_id()
    out = []
    for p in system.list_ports():
        usb = p.get("usb") or p.get("kind") in ("usb", "acm") or os.path.basename(p["path"]).startswith(("ttyUSB", "ttyACM")) or p.get("test")
        if usb and p["openable"]:
            link = ids.get(os.path.realpath(p["path"]))
            out.append({"path": p["path"], "id": link or p["path"], "by_id": bool(link)})
    out.sort(key=lambda x: (not x["by_id"], x["id"] if x["by_id"] else ""))      # without a by-id name: the order of list_ports (USB first)
    return out


def is_auto(port: Optional[str]) -> bool:
    return not port or port == "auto"


def resolve_serial_port(port: str) -> str:
    """A picked port as it is; "auto" = the one USB-serial adapter, or of several the one used successfully last, else the first by-id name."""
    if not is_auto(port):
        return port
    found = usb_adapters()
    if not found:
        raise ConfigError(NO_ADAPTER)
    last = _memory.get_setting(LAST_SERIAL_KEY) if _memory is not None else None
    return next((a["path"] for a in found if a["id"] == last), found[0]["path"])


def remember_serial_port(path: str) -> None:
    """A test exchanged data over this port: "auto" prefers it from now on (when several adapters are plugged in)."""
    if _memory is None:
        return
    real = os.path.realpath(path)
    for a in usb_adapters():
        if os.path.realpath(a["path"]) == real:
            if _memory.get_setting(LAST_SERIAL_KEY) != a["id"]:
                _memory.set_setting(LAST_SERIAL_KEY, a["id"])
            return


def pin_serial(profile: dict) -> dict:
    """The profile a run really uses: "auto" replaced by the port picked now, so every part of the run uses the same one."""
    if profile.get("transport") != "serial":
        return profile
    out = copy.deepcopy(profile)
    out["serial"]["port"] = resolve_serial_port(out["serial"]["port"])
    return out


def make_transport(p: dict, role: str) -> Transport:
    t = p["transport"]
    if t == "serial":
        s = p["serial"]
        return SerialTransport(resolve_serial_port(s["port"]), s["baud"], s["bytesize"], s["parity"], s["stopbits"])
    n = p["net"]
    if t == "udp":
        if role == "tester" and not n["peer_host"]:
            raise ConfigError("Pick the Pi to send to, or type its IP address.")
        return UdpTransport(role, n["peer_host"], n["port"], n["dscp"], iface=(n.get("iface") or "") if role == "tester" else "")
    if t == "tcp":
        if role == "tester" and not n["peer_host"]:
            raise ConfigError("Pick the Pi to send to, or type its IP address.")
        # connect timeout follows the test's own "give up after" time (0.3-3 s): a fixed 300 ms could never connect over a slow link
        return TcpTransport(role, n["peer_host"], n["port"], n["dscp"], n["keepalive"], n["keepalive_idle_s"],
                            connect_timeout_s=min(3.0, max(0.3, p.get("timeout_ms", 300) / 1000.0)), iface=(n.get("iface") or "") if role == "tester" else "")
    if t in ("goose_l2", "goose_l3"):
        from .goose import GooseTransport
        return GooseTransport(role, t, p["goose"])
    raise ConfigError(f"Unknown transport {t}")


def port_label(p: dict) -> str:
    t = p["transport"]
    if t == "serial":
        return p["serial"]["port"]
    if t in ("udp", "tcp"):
        return f"{p['net']['peer_host'] or '*'}:{p['net']['port']}"
    return p["goose"]["interface"]
