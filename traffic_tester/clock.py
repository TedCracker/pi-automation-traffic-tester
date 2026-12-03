"""Which Pi is the time source (docs/SPEC.md section 2, "Clock"). One-way delay numbers are only meaningful when the Pis taking part follow the
same clock, so exactly one Pi serves time and the others follow it.

Setting `clock_source` (per Pi, Settings -> Time source):
  auto      the Pi that was set up first (earliest `setup_at`; ties by id) among the Pis this one can see serves time; the others follow it
  self      this Pi serves time
  <pi id>   follow that Pi
  keep      leave the time setup alone (installs from before there were no roles: Pi A serves, Pi B follows it, as the installer set up)
"""
from __future__ import annotations

import logging
import re
import time
from typing import Callable, Dict, List, Optional

from . import system

log = logging.getLogger("tt")


_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
CONF_REV = 2              # bumped when the text written for chrony changes (2: "makestep 1 -1" for followers), so an update rewrites it once
GROSS_MS = 50.0           # the two clocks read this far apart beyond what the measurement can be wrong by: plainly not in step
STEP_LIMIT_MS = 2.0       # the default limit a one-way test puts on each clock (profiles: max_clock_offset_ms)
HOLD_S = 600.0            # a Pi that follows another keeps following it this long after that Pi stopped answering (auto mode)


def _key(setup_at: Optional[str], pid: str):
    return (setup_at or "9999", pid)


def decide(me: dict, peers: List[dict], setting: str) -> dict:
    """What this Pi should do about time. `me` = {id, name, setup_at}; `peers` = registry entries (reachable ones count).
    -> {"mode": "serve" | "client" | "keep", "server": ip|None, "source_id", "source_name", "why"}"""
    setting = setting or "auto"
    if setting == "keep":
        return {"mode": "keep", "server": None, "source_id": None, "source_name": None, "why": "Left as the installer set it up."}
    if setting == "self":
        return {"mode": "serve", "server": None, "source_id": me["id"], "source_name": me["name"], "why": "You made this Pi the time source."}
    if setting != "auto":
        p = next((p for p in peers if p["id"] == setting), None)
        if p is None:
            return {"mode": "keep", "server": None, "source_id": setting, "source_name": None, "why": "The Pi you chose as time source is not in your list."}
        return {"mode": "client", "server": _addr(p), "source_id": p["id"], "source_name": p["name"], "why": f"You chose {p['name']} as the time source."}
    cands = [{"id": me["id"], "name": me["name"], "setup_at": me.get("setup_at"), "me": True}] + \
            [{"id": p["id"], "name": p["name"], "setup_at": p.get("setup_at"), "me": False, "peer": p} for p in peers
             if p.get("reachable") and isinstance(p.get("setup_at"), str) and _STAMP.match(p["setup_at"])]      # a set-up time that is not a timestamp (another device's say-so) never wins
    win = min(cands, key=lambda c: _key(c["setup_at"], c["id"]))
    if win["me"]:
        return {"mode": "serve", "server": None, "source_id": me["id"], "source_name": me["name"], "why": "This Pi was set up first, so it is the time source."}
    return {"mode": "client", "server": _addr(win["peer"]), "source_id": win["id"], "source_name": win["name"], "why": f"{win['name']} was set up first, so it is the time source."}


def _span(ms: float) -> str:
    a = abs(ms)
    if a >= 3600e3:
        return f"{a / 3600e3:.1f} hours"
    if a >= 60e3:
        return f"{a / 60e3:.1f} minutes"
    if a >= 1000:
        return f"{a / 1000:.1f} seconds"
    return f"{a:.0f} ms"


def compare(me_clock: Optional[dict], me_ips: List[str], peer: dict, me_name: str = "this Pi") -> dict:
    """Can one-way delay between this Pi and `peer` (a registry entry) be trusted? -> {"level": "ok"|"warn"|"bad"|"unknown", "text"}.
    Loss, jitter and round trip never need this."""
    name, pc, mc = peer.get("name") or "the other Pi", peer.get("clock"), me_clock
    skew, unc = peer.get("skew_ms"), peer.get("skew_unc_ms")
    tail = " One-way delay readings between them are wrong; round trip, jitter and loss are still right."
    if not peer.get("reachable") or system.assume_synced():
        return {"level": "unknown", "text": ""}
    if skew is not None and abs(skew) - (unc or 0) > GROSS_MS:
        return {"level": "bad", "text": f"The clocks of {me_name} and {name} differ by about {_span(skew)}." + tail}
    if not pc or not mc:
        return {"level": "unknown", "text": ""}
    for who, c in ((me_name, mc), (name, pc)):
        if not c.get("synced"):
            return {"level": "bad", "text": f"The clock of {who} is not synced." + tail}
        off = c.get("offset_ms")
        if off is not None and abs(off) > 1000:
            return {"level": "bad", "text": f"The clock of {who} is still {_span(off)} off its time source." + tail}
    pips = list(peer.get("ips") or []) + [peer.get("host")]
    follower = pc if pc.get("ref_ip") and pc.get("ref_ip") in me_ips else mc if mc.get("ref_ip") and mc.get("ref_ip") in pips else None
    if follower is None:
        same = mc.get("ref_ip") and mc.get("ref_ip") == pc.get("ref_ip") and not mc.get("ref_local")
        if "ref_ip" in mc and "ref_ip" in pc and not same:
            return {"level": "bad", "text": f"{me_name} and {name} do not follow the same time source (Setup → Time source)." + tail}
        return {"level": "ok", "text": ""}
    source = mc if follower is pc else pc                    # what the source itself carries (its own internet time source) is shared by both: not a difference
    bound = max(0.0, (follower.get("root_delay_ms") or 0) - (source.get("root_delay_ms") or 0)) / 2.0 + abs(follower.get("offset_ms") or 0)
    if bound > STEP_LIMIT_MS:
        return {"level": "warn", "text": f"{me_name} and {name} set their clocks over a slow path: one-way delay between them can be off by up to about ±{bound:.0f} ms. "
                                         "Use round trip when that matters."}
    return {"level": "ok", "text": ""}


def _addr(p: dict) -> str:
    return p.get("host") or (p.get("ips") or [""])[0]


class ClockManager:
    """Applies the decision through the privileged helper (a function `apply(mode, server) -> {"ok", "message"}`)."""

    def __init__(self, store, identity, peers, apply: Optional[Callable[[str, Optional[str]], dict]] = None):
        self.store, self.me, self.peers = store, identity, peers
        self.apply_fn = apply
        self.last: dict = {}

    def setting(self) -> str:
        return self.store.get_setting("clock_source", "auto") or "auto"

    def set_setting(self, value: str) -> None:
        if value not in ("auto", "self", "keep") and not self.peers.get(value):
            raise ValueError("That Pi is not in your list.")
        self.store.set_setting("clock_source", value)

    def decision(self) -> dict:
        return decide({"id": self.me.id, "name": self.me.name, "setup_at": self.me.setup_at}, self.peers.list(), self.setting())

    def _hold(self, applied: dict, d: dict) -> bool:
        """Auto mode, this Pi follows another one, and the fresh decision is something else only because that Pi does not answer right now
        (one missed probe on Wi-Fi is enough). Changing the time source rewrites chrony's setup and restarts it, which makes every one-way
        number jump, so: keep following until the Pi has been away for HOLD_S."""
        if self.setting() != "auto" or applied.get("mode") != "client" or not applied.get("server"):
            return False
        src = next((p for p in self.peers.list() if applied["server"] == p.get("host") or applied["server"] in (p.get("ips") or [])), None)
        if src is None or src.get("reachable"):
            return False                                     # gone from the list for good, or it answers: the fresh decision stands
        seen = src.get("last_seen")
        return bool(seen) and time.time() - float(seen) < HOLD_S

    def _still_good(self, applied: dict, d: dict) -> bool:
        """The same source Pi is now listed under another of its addresses, while chrony is happily synced to the one it already uses: leave it."""
        if d.get("mode") != "client" or applied.get("mode") != "client" or applied.get("server") == d.get("server"):
            return False
        src = self.peers.get(d.get("source_id"))
        if not src or applied.get("server") not in (src.get("ips") or []):
            return False
        st = system.clock_state()
        return bool(st.get("synced")) and st.get("ref_ip") == applied.get("server") and self.store.get_setting("clock_conf_rev") == CONF_REV

    def reconcile(self, busy: bool = False) -> dict:
        """`busy` = a test is running on this Pi: the decision is worked out and shown, but nothing is changed until the test is over."""
        d = self.decision()
        applied = self.store.get_setting("clock_applied") or {}
        want = {"mode": d["mode"], "server": d["server"]}
        if self._still_good(applied, d):
            want = dict(applied)
        elif applied == want and d["mode"] == "client" and self.store.get_setting("clock_conf_rev") != CONF_REV:
            applied = {}                                     # written by an older version: write it again
        res = {"changed": False}
        if applied != want and d["mode"] != "keep" and (busy or self._hold(applied, d)):
            res = {"changed": False, "held": True, "message": "A test is running: the time source is left alone until it ends." if busy else
                   "The Pi this one follows does not answer right now: it keeps following it for a while before choosing another time source."}
        elif d["mode"] != "keep" and applied != want and self.apply_fn is not None:
            try:
                r = self.apply_fn(d["mode"], d["server"])
            except Exception as e:  # noqa
                r = {"ok": False, "message": f"{type(e).__name__}: {e}"}
            res = {"changed": bool(r.get("ok")), **r}
            if r.get("ok"):
                self.store.set_setting("clock_applied", want)
                self.store.set_setting("clock_conf_rev", CONF_REV)
            else:
                log.info("clock: could not apply %s: %s", want, r.get("message"))
        self.last = {**d, "applied": self.store.get_setting("clock_applied"), "result": res}
        return self.last
