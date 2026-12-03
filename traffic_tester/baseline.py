"""The "Ethernet + serial baseline" test set: one click for two Pis joined directly (an Ethernet cable and a null-modem serial cable), run BEFORE
they are added to the network under test. Three ordinary tests one after another: serial back-to-back, a UDP trip-like stream, a throughput step
test (or the serial one alone, "serial only", when there is no Ethernet cable). "Save as baseline" makes each of the three results the baseline of its test (compare.py), so a later run of the same set through the network
shows the change against the direct cables under every result.

Each part is a normal test through the run manager (its own row in Results). Pure sequencing here: no sockets, no ports."""
from __future__ import annotations

import logging
import threading
import time
from typing import List, Optional

from . import compare as CMP, peers as PE, system
from .plan import PlanError
from .profiles import validate_profile

NAME = "Ethernet + serial baseline"
SETTLE_S = 1.5                    # between two parts: the far Pi releases its port and generator

INFO = {
    "what": "The performance of the two Pis and their cables by themselves: serial round-trip time (RTT), small-message RTT over Ethernet and the throughput the pair can carry cleanly. "
            "Run it BEFORE adding the Pis to the network under test, so a later result can be read as what the network added.",
    "how": "Three tests run one after another, about 3 minutes in all: (1) serial back-to-back, a message every 20 ms for 1 minute at 38400 baud; (2) a trip-like UDP stream, "
           "a small message every 10 ms for 1 minute; (3) throughput in steps: a short flood finds the top rate in Mbit/s, then the same traffic in rising steps (offered load against received). Each is a normal result in "
           "Results. No Ethernet cable? Tick Serial only to run part 1 alone. Then press Save as baseline. Later, run the same set with the Pis on the two sides of the network: each result shows its change against the baseline.",
    "need": "Two Pis joined directly: an Ethernet cable between their Ethernet ports, with addresses in the same network (Setup, Network), and a null-modem serial cable "
            "between their USB-serial adapters (each Pi finds its own adapter). The other Pi must be in this Pi's list of Pis. Serial only needs no Ethernet cable "
            "(the Pis must still reach each other, for example over Wi-Fi, to set up the far end).",
    "pass_means": "The limits are for the direct cables: p99 RTT within 10 ms on serial and on UDP, with no message lost; throughput "
                  "steps clean with no more than 0.1 % packet loss. A failure here points at a Pi, an adapter or a cable. Over the network under test, expect these limits to fail on "
                  "RTT: read the change against the baseline instead.",
    "typical": "A network engineer takes the pair out of the box, runs this on the bench or at the site with the Pis side by side, saves it, then installs them at the two ends.",
}


def _trip(name: str, **kw) -> dict:
    base = {"name": name, "kind": "trip", "duration_s": 60, "threshold_ms": 10, "timeout_ms": 200, "rule": {"percentile": 99, "max_loss_pct": 0}}
    return {**base, **kw}


def part_profiles() -> List[dict]:
    """The three tests, as saved. Their names are what a baseline is keyed on: do not rename them."""
    return [validate_profile(p) for p in (
        _trip(f"{NAME} · 1 serial", transport="serial", serial={"port": "auto", "baud": 38400}, frame="compact", interval_ms=20),
        _trip(f"{NAME} · 2 UDP trip-like", transport="udp", frame="extended", interval_ms=10),
        {"name": f"{NAME} · 3 throughput", "kind": "generator", "duration_s": 3600,
         "gen": {"streams": [{"name": "Throughput", "type": "udp", "rate": {"mbps": 10}, "size": {"mode": "fixed", "size": 1400}, "rtt_probe_pps": 10}],
                 "duration_s": 55, "steps": {"enabled": True}, "rule": {"max_loss_pct": 0.1}}},
    )]


LABELS = ["Serial back-to-back (38400 baud)", "UDP trip-like stream (small messages)", "Throughput in steps"]


def direct_address(peer: dict, ports: List[dict], iface: str = "auto"):
    """(this Pi's wired port, the far Pi's address on it) for the cable between the two Pis; ("", "") when no wired port shares a network with it."""
    for p in ports:
        if p.get("kind") not in ("eth", "usb_eth") or not p.get("link") or not p.get("ip"):
            continue
        if iface not in ("", "auto") and p["id"] != iface:
            continue
        for ip in [peer.get("host")] + list(peer.get("ips") or []):
            if ip and PE.same_subnet24(p["ip"], ip):
                return p["id"], ip
    return "", ""


class Busy(Exception):
    pass


class BaselineRunner:
    def __init__(self, runs, store, profiles: Optional[List[dict]] = None):
        self.runs, self.store = runs, store
        self.profiles = profiles                       # tests give short ones
        self.lock = threading.Lock()
        self.stop_evt = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.st: Optional[dict] = None                 # the last set: kept in memory until the next one (the results themselves are stored)

    # ------------------------------------------------------------ state
    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def state(self) -> dict:
        out = {"name": NAME, "info": INFO, "labels": LABELS, "running": self.running(), "set": None}
        st = self.st
        if st is None:
            return out
        parts = []
        saved = CMP.baselines(self.store)
        for x in st["parts"]:
            y = dict(x)
            r = self.store.get_run(x["run_id"]) if x["run_id"] and x["status"] != "running" else None
            if r:
                y["numbers"] = " · ".join(f"{label.split(' (')[0]} {CMP.fmt(v, unit)}" for key, label, unit, v, _ in CMP.headline(r)
                                          if v is not None and key in ("p50", "p99", "loss", "rx_mbps"))
                y["serial"] = (r.get("summary") or {}).get("serial_ports")
                vs = CMP.vs_baseline(self.store, r)
                y["vs"] = vs["text"] if vs and not vs["is_baseline"] else ""
                held = saved.get(CMP.baseline_key(r))
                y["is_baseline"] = held == r["id"]
                y["replaces"] = held is not None and held != r["id"] and bool(self.store.get_run(held))      # saving would drop an older baseline
                y["can_save"] = x["status"] == "finished" and CMP.has_numbers(r)
            parts.append(y)
        out["set"] = {**st, "parts": parts, "can_save": not self.running() and any(p.get("can_save") for p in parts), "replaces": any(p.get("replaces") for p in parts),
                      "saved": any(p.get("is_baseline") for p in parts) and all(p.get("is_baseline") for p in parts if p.get("can_save"))}
        return out

    # ------------------------------------------------------------ run
    def start(self, pi: str, iface: str = "auto", controller: str = "", serial_only: bool = False) -> dict:
        with self.lock:
            if self.running() or self.runs.busy():
                raise Busy("A test is already running.")
            peer = self.runs.services.context().resolve((pi or "").strip())
            if not peer or peer.get("id") == self.runs.services.me().get("id"):
                raise PlanError("Choose the other Pi: the one joined to this Pi by the Ethernet and serial cables.")
            port, addr = ("", "") if serial_only else direct_address(peer, system.test_ports(), iface)
            if not serial_only and iface not in ("", "auto") and not addr:
                raise PlanError(f"{iface} has no address in the same network as {peer['name']}. Give both Ethernet ports addresses in one network (Setup, Network).")
            note = "" if addr or serial_only else (f"No wired port of this Pi is in the same network as {peer['name']}: the two network tests take whatever route there is (it may be Wi-Fi). "
                                    "That is not a direct-cable baseline.")
            profiles = []
            parts = self.profiles or part_profiles()
            for base in ([p for p in parts if p.get("transport") == "serial"] if serial_only else parts):
                p = dict(base)
                if p["kind"] == "trip" and p["transport"] == "serial":
                    p["dest"], p["source"] = {"pi": peer["id"], "name": peer["name"]}, {}
                else:                                      # exact: the traffic goes to the far Pi's address on the cable, not over whatever else joins them
                    p["dest"] = {"pi": peer["id"], "name": peer["name"], **({"host": addr, "exact": True} if addr else {})}
                    p["source"] = {"pi": "self", "iface": port} if port else {}
                profiles.append(validate_profile(p))
            self.stop_evt.clear()
            self.st = {"pi": peer["name"], "serial_only": serial_only, "iface": port, "address": addr, "note": note, "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "parts": [{"n": i + 1, "label": LABELS[i], "name": p["name"], "status": "waiting", "run_id": None, "pass": None, "error": ""}
                                 for i, p in enumerate(profiles)]}
            try:
                self._begin(0, profiles[0], controller)      # the first part starts here, so "no adapter" / "Pi not answering" is the answer to the click
            except Exception:
                self.st = None
                raise
            self.thread = threading.Thread(target=self._run, args=(profiles, controller), name="baseline-set", daemon=True)
            self.thread.start()
        return self.state()

    def _begin(self, i: int, profile: dict, controller: str) -> None:
        rid = self.runs.start(profile, controller=controller)
        self.st["parts"][i].update(status="running", run_id=rid)

    def _run(self, profiles: List[dict], controller: str) -> None:
        parts = self.st["parts"]
        for i, prof in enumerate(profiles):
            x = parts[i]
            if x["status"] == "waiting":
                if self.stop_evt.wait(SETTLE_S):
                    break
                try:
                    self._begin(i, prof, controller)
                except Exception as e:  # noqa - one part that cannot start must not cost the others
                    x.update(status="failed", error=str(e))
                    continue
                if self.stop_evt.is_set():
                    self.runs.stop(by="baseline set")
            try:
                self._follow(x)
            except Exception as e:  # noqa
                logging.getLogger("tt").exception("baseline set")
                x.update(status="failed", error=f"{type(e).__name__}: {e}")
            if x["status"] == "stopped":                     # STOP ends the whole set, not just this part
                break
        for x in parts:
            if x["status"] == "waiting":
                x["status"] = "skipped"

    def _follow(self, x: dict) -> None:
        while self.runs.run_id == x["run_id"] and self.runs.busy():
            time.sleep(0.2)
        r = self.store.get_run(x["run_id"]) or {}
        s = r.get("summary") or {}
        status = r.get("status") or "failed"
        x.update(status=status if status in ("finished", "stopped") else "failed", error=s.get("error") or "",
                 **{"pass": (s.get("verdict") or {}).get("pass")})

    def stop(self, by: str = "") -> None:
        if not self.running():
            return
        self.stop_evt.set()
        self.runs.stop(by=by or "baseline set")

    def wait(self, timeout: Optional[float] = None) -> None:
        if self.thread:
            self.thread.join(timeout)

    # ------------------------------------------------------------ save
    def save(self) -> dict:
        if self.running():
            raise Busy("Wait for the set to finish.")
        if self.st is None:
            raise ValueError("Run the set first.")
        saved, missing = [], []
        for x in self.st["parts"]:
            try:
                if x["status"] != "finished":
                    raise ValueError("not finished")
                CMP.set_baseline(self.store, x["run_id"])
                saved.append(x["run_id"])
            except (KeyError, ValueError):
                missing.append(x["label"])
        if not saved:
            raise ValueError("No part of the set finished with numbers, so there is nothing to save.")
        return {"saved": saved, "missing": missing}
