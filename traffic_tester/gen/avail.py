"""Availability and outage figures of a generator stream (docs/SPEC.md 17, items 3 and 4). Pure helpers, no sockets.

Per-second counts are keyed by the SENDER's clock second carried in every packet (sent by the sender, arrived by the receiver), so the loss of each
second is exact and needs no clock agreement between the two Pis. Counts are held as one small array per hour: a 7-day run costs a few megabytes.

Unavailable time follows the ITU-T G.826 idea: it begins at the first of 10 consecutive severely errored seconds and ends at the first of 10
consecutive seconds that are not severely errored. Errored and severely errored seconds are counted in available time only."""
from __future__ import annotations

import base64
import zlib
from array import array
from typing import Dict, Iterable, List, Optional, Tuple

CHUNK = 3600
UNAVAIL_N = 10                                   # consecutive SES that begin (and non-SES that end) unavailable time
MAX_OUTAGES = 500                                # outages listed one by one; count, total and longest stay exact beyond this
HIST_EDGES_MS = (100, 1000, 10_000, 60_000)
HIST_LABELS = ("under 100 ms", "100 ms to 1 s", "1 to 10 s", "10 to 60 s", "over 60 s")
DEFAULTS = {"ses_loss_pct": 30.0, "outage_intervals": 3.0, "min_gap_ms": 20.0}


class SecCounter:
    """Packets per whole second (any epoch). add() is cheap: it only touches the table when the second changes."""

    def __init__(self) -> None:
        self.chunks: Dict[int, array] = {}
        self._sec: Optional[int] = None
        self._n = 0

    def add(self, sec: int, n: int = 1) -> None:
        if sec == self._sec:
            self._n += n
            return
        self.flush()
        self._sec, self._n = sec, n

    def flush(self) -> None:
        if self._sec is None or not self._n:
            return
        c, i = divmod(self._sec, CHUNK)
        a = self.chunks.get(c)
        if a is None:
            a = self.chunks[c] = array("I", bytes(4 * CHUNK))
        a[i] += self._n
        self._n = 0

    def to_wire(self) -> Dict[str, str]:
        self.flush()
        return {str(c): base64.b64encode(zlib.compress(a.tobytes(), 6)).decode() for c, a in self.chunks.items()}


def from_wire(w: Optional[Dict[str, str]]) -> Dict[int, int]:
    """{second: count} of the seconds that have a count."""
    out: Dict[int, int] = {}
    for c, text in (w or {}).items():
        a = array("I")
        a.frombytes(zlib.decompress(base64.b64decode(text)))
        base = int(c) * CHUNK
        for i, v in enumerate(a):
            if v:
                out[base + i] = v
    return out


def classify(sent: Dict[int, int], got: Dict[int, int], ses_loss_pct: float = 30.0) -> List[str]:
    """One letter per second in which something was sent, in time order: 'g' good, 'e' errored (some loss), 's' severely errored."""
    out = []
    for sec in sorted(sent):
        tx = sent[sec]
        if tx <= 0:
            continue
        lost = tx - min(tx, got.get(sec, 0))
        out.append("g" if not lost else ("s" if 100.0 * lost / tx >= ses_loss_pct - 1e-9 else "e"))
    return out


def unavailable_mask(kinds: List[str], n: int = UNAVAIL_N) -> List[bool]:
    """Which seconds are unavailable time. The n seconds that cause a change belong to the NEW state."""
    mask = [False] * len(kinds)
    down = False
    run = 0                                       # consecutive seconds that argue for the other state
    for i, k in enumerate(kinds):
        other = (k != "s") if down else (k == "s")
        run = run + 1 if other else 0
        mask[i] = down
        if run >= n:
            down = not down
            for j in range(i - n + 1, i + 1):
                mask[j] = down
            run = 0
    return mask


def g826(kinds: List[str], n: int = UNAVAIL_N) -> dict:
    mask = unavailable_mask(kinds, n)
    es = sum(1 for k, u in zip(kinds, mask) if not u and k != "g")
    ses = sum(1 for k, u in zip(kinds, mask) if not u and k == "s")
    uas = sum(mask)
    total = len(kinds)
    periods = sum(1 for i, u in enumerate(mask) if u and (i == 0 or not mask[i - 1]))
    return {"measured_s": total, "es": es, "ses": ses, "uas": uas, "unavailable_periods": periods,
            "availability_pct": round(100.0 * (total - uas) / total, 5) if total else None}


def longest_run(missing: Iterable[int], extra: int = 0) -> int:
    """Longest run of consecutive sequence numbers in `missing` (`extra`: a run already known, e.g. a gap too large to remember)."""
    best, run, prev = extra, 0, None
    for s in sorted(missing):
        run = run + 1 if prev is not None and s == prev + 1 else 1
        prev = s
        if run > best:
            best = run
    return best


def hist_bucket(ms: float) -> int:
    for i, edge in enumerate(HIST_EDGES_MS):
        if ms < edge:
            return i
    return len(HIST_EDGES_MS)


def send_interval_s(pps: float, burst: int = 1, gap_s: float = 0.0) -> float:
    """Time between two sends of a stream as the sender really paces it: one packet (or small batch) at a steady rate, or one burst per gap."""
    if gap_s > 0:
        return gap_s + (burst / pps if pps > 1e5 else 0.0)
    round_n = burst if burst > 1 else min(64, max(1, int(pps / 1000.0)))
    return round_n / pps


def threshold_s(interval_s: float, intervals: float = 3.0, min_gap_ms: float = 20.0) -> float:
    """Silence longer than this is an outage: N send intervals, and never less than the floor that ordinary scheduling jitter would trip."""
    return max(intervals * interval_s, min_gap_ms / 1000.0)


class OutageLog:
    """Outages of one stream. Every entry: start_ns / end_ns (sender clock of the last packet before and the first after, None at an edge),
    at (receiver wall clock when the silence began, seconds), ms (how long nothing arrived), lost (packets missing in it)."""

    def __init__(self) -> None:
        self.items: List[dict] = []
        self.count = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self.hist = [0] * len(HIST_LABELS)

    def add(self, o: dict) -> None:
        self.count += 1
        self.total_ms += o["ms"]
        self.max_ms = max(self.max_ms, o["ms"])
        self.hist[hist_bucket(o["ms"])] += 1
        if len(self.items) < MAX_OUTAGES:
            self.items.append(o)

    def remove(self, o: dict) -> None:
        self.items.remove(o)
        self.count -= 1
        self.total_ms -= o["ms"]
        self.hist[hist_bucket(o["ms"])] -= 1
        self.max_ms = max([x["ms"] for x in self.items], default=0.0)

    def to_dict(self) -> dict:
        return {"items": [dict(x) for x in self.items], "count": self.count, "total_ms": round(self.total_ms, 1), "max_ms": round(self.max_ms, 1), "hist": list(self.hist)}

    @classmethod
    def from_dict(cls, d: dict) -> "OutageLog":
        x = cls()
        x.items = [dict(i) for i in d["items"]]
        x.count, x.total_ms, x.max_ms, x.hist = d["count"], d["total_ms"], d["max_ms"], list(d["hist"])
        return x


def _overlaps(a0: int, a1: int, spans: List[Tuple[int, int]]) -> bool:
    return any(s0 < a1 and s1 > a0 for s0, s1 in spans)


def stream_outages(tx: dict, rx: dict, thr_s: float) -> OutageLog:
    """The receiver's outages, plus the ones only the sender can show (nothing at the start or at the end of the stream), minus the silences the
    sender made itself (stream switched off)."""
    log = OutageLog.from_dict(rx["outages"])
    pauses = [tuple(p) for p in tx.get("pauses") or []]
    first, last = tx.get("first_ns"), tx.get("last_ns")
    for o in list(log.items):
        a, b = o.get("start_ns"), o.get("end_ns")
        if a is not None and b is not None and _overlaps(a, b, pauses):
            log.remove(o)
    if first is None or last is None:
        return log
    thr_ns = int(thr_s * 1e9)

    def edge(a: int, b: int, **extra) -> None:
        a2, b2 = a, b
        for s0, s1 in pauses:                                  # time the sender was switched off is not an outage
            if s0 <= a2 < s1:
                a2 = s1
            if s0 < b2 <= s1:
                b2 = s0
        if b2 - a2 > thr_ns:
            log.add({"start_ns": a2, "end_ns": b2, "at": round(a2 / 1e9, 3), "ms": round((b2 - a2) / 1e6, 1), "lost": None, **extra})

    r0, r1 = rx.get("first_ttx_ns"), rx.get("last_ttx_ns")
    if r0 is None:                                              # nothing ever arrived
        edge(first, last, from_start=True, open=True)
    else:
        edge(first, r0, from_start=True)
        edge(r1, last, open=True)
    log.items.sort(key=lambda o: o["at"])
    return log


def stream_report(tx: dict, rx: dict, thr_s: float, ses_loss_pct: float) -> Optional[dict]:
    """The `avail` and `outages` block of one stream, from what the sender and the receiver node returned. None = a Pi runs a version without it."""
    if "per_s" not in tx or "per_s" not in rx:
        return None
    sent = from_wire(tx["per_s"])
    kinds = classify(sent, from_wire(rx["per_s"]), ses_loss_pct)
    av = g826(kinds)
    seq_end = int(tx.get("seq_end") or 0)
    tail = max(0, seq_end - 1 - int(rx.get("top_seq", -1)))
    av.update(ses_loss_pct=ses_loss_pct, longest_loss_pkts=max(int(rx.get("longest_loss") or 0), tail), unsent=int(tx.get("unsent") or 0))
    log = stream_outages(tx, rx, thr_s)
    t0 = tx.get("first_ns")
    items = [{"start_s": None if t0 is None or o.get("start_ns") is None else round(max(0.0, (o["start_ns"] - t0) / 1e9), 3), "ms": o["ms"], "at": o["at"],
              "lost": o.get("lost"), "open": bool(o.get("open")), "from_start": bool(o.get("from_start"))} for o in log.items]
    for it in items:
        it["end_s"] = None if it["start_s"] is None else round(it["start_s"] + it["ms"] / 1000.0, 3)
    return {"avail": av, "outages": {"threshold_ms": round(thr_s * 1000.0, 1), "count": log.count, "total_ms": round(log.total_ms, 1), "max_ms": round(log.max_ms, 1),
                                     "hist": log.hist, "hist_labels": list(HIST_LABELS), "list": items, "truncated": log.count > len(items)}}


def row_seconds(duration_s: Optional[float]) -> int:
    """Seconds per stored chart row: 1 as before, 10 for runs longer than a day (a 7-day run would otherwise keep millions of rows in memory)."""
    return 10 if duration_s and duration_s > 86400 else 1
