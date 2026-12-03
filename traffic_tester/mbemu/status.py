"""Settings, receive-side channel status (ROK / RBAD / CBAD / LBOK) and per-bit security counts.  Pure logic: every time is passed in
(monotonic ns), nothing reads a clock, so the unit tests drive it exactly."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, asdict
from typing import Callable, Deque, Dict, List, Optional, Tuple

NS = 1_000_000_000
REASONS = ("parity", "framing", "overrun", "consistency", "crc", "address", "timing")   # spec 3 / 8; "loopback" and "resync" are counted next to them

# Documented SEL behaviour (docs/research/SEL-MIRRORED-BITS.md).  Message period of an SEL-400 series relay with TXMODE = P (paced), by SPEED:
# SEL-487B instruction manual 20090519, Table 4.18.  Other speeds: never faster than 3 ms ("no faster than every 3 ms", p. R.4.19).
PACED_MS = {38400: 3.0, 19200: 3.0, 9600: 4.0, 4800: 8.0}
PACED_MIN_MS = 3.0
CBAD_PU_PCT_SEL = 2.0          # SEL-487B CBADPU default 20000 ppm = 2 % (Table 4.17)
CBAD_PU_PCT_OLD = 10.0         # what this emulator used before the SEL alignment (kept for saved tests and the Timed codec)

# Setting names are LABELS: SEL models call them differently, so the screen lets you rename them.  Keys never change.
DEFAULT_LABELS = {
    "proto": "PROTO", "baud": "BAUD", "tx_id": "TX_ID", "rx_id": "RX_ID", "rbad_pu_s": "RBAD_PU", "cbad_pu_pct": "CBAD_PU",
    "cbad_window_s": "CBAD window", "rok_n": "ROK after N good", "k_timing": "K (timing)", "rtt_max_ms": "RTT_MAX",
    "rtscts": "Hardware handshake", "stopbits": "Stop bits", "echo_bit": "Echo bit", "rmb_fl": "RMBnFL", "rate_mode": "TXMODE", "relay_model": "Relay model",
}


@dataclass
class Settings:
    proto: str = "A"                    # PROTO A / B: the two ends must be opposite
    codec: str = "sim"
    baud: int = 38400
    bytesize: int = 8
    parity: str = "N"
    stopbits: int = 1                   # 2 = the extra stop bit some equipment needs (10-bit characters)
    rtscts: bool = False
    tx_id: int = 1
    rx_id: int = 2
    rate_mode: str = "max"              # "max" = back to back at the baud rate (~ SEL-400 TXMODE=N), "paced" = SEL-400 TXMODE=P (>= 3 ms, Table 4.18),
                                        # "per_cycle" = capped: messages per power-system cycle (4 = SEL-300 series, 1/4 cycle)
    line_hz: int = 60
    per_cycle: int = 4
    relay_model: str = ""               # "" or a key of relays.RELAY_MODELS: which SEL relay this end acts like (shown in the results; the preset sets the rate)
    timed_match: str = "rate"           # Timed codec only: "rate" = the same message period as rate_mode (older tests), "line" = the same LINE LOAD as the
                                        # relay's message stream (a 19-byte timed frame cannot be sent 240 times a second at 38400, so it is sent less often)
    k_timing: float = 1.5               # a message later than K x the nominal interval is rejected (timing)
    late_floor_ms: float = 5.0          # ... but never tighter than this: a non-real-time Linux host cannot honour 1 ms
    rok_n: int = 2                      # ROK re-asserts after N consecutive good messages: SEL documents 2 (SEL-311C H.2, SEL-487B R.4.17)
    rbad_pu_s: float = 10.0             # SEL-487B RBADPU default 10 s (SEL-311C: 60 s)
    cbad_pu_pct: Optional[float] = None  # None = default: 2 % (SEL-487B CBADPU 20000 ppm) with SEL behaviour, 10 % for older tests / the Timed codec
    cbad_window_s: float = 60.0
    rmb_pu: List[int] = field(default_factory=lambda: [1] * 8)
    rmb_do: List[int] = field(default_factory=lambda: [1] * 8)
    rmb_default: List[int] = field(default_factory=lambda: [0] * 8)
    loopback_test: bool = False         # loopback test mode: our own TX comes back to our RX and is expected (LBOK)
    # "sel" = documented SEL relay behaviour (Real Mirrored Bits load only): fail state fed through the PU/DO counts (RMBnFL, hold = P), ROK drops only when
    # no message came in 3 message times (no single-late-message reject), attention / re-sync after 2 consecutive errors, IDs 1-4, CBAD 2 %.
    # "legacy" = the rules before 2026-12 (saved tests are pinned to it, see store._pin_old_mb_realism).  The Timed codec always uses "legacy".
    realism: str = "sel"
    rmb_fl: str = "PPPPPPPP"            # SEL RMBnFL per bit, RMB1 first: 0, 1 or P (hold the last valid value).  SEL-487B default P (SEL-311C RXDFLT X = same)
    resync: bool = True                 # SEL attention / re-sync handshake (SEL-311C H.3); only with realism "sel"
    echo: str = "auto"                  # "auto" (PROTO A = near, B = far) | "near" | "far" | "off"
    echo_bit: int = 8                   # 1..8, reserved for the round-trip echo
    rtt_max_ms: float = 40.0
    trip_bit: int = 1                   # the bit the test flips on a schedule (the "bit transfer time" probe)
    trip_every_s: float = 2.0           # 0 = no scheduled flips
    labels: Dict[str, str] = field(default_factory=dict)
    role_names: Dict[str, str] = field(default_factory=dict)      # optional display name of each end, by PROTO ("A": "Substation relay ...", "B": "DER relay ...")

    # ---- derived
    @property
    def sel(self) -> bool:
        """Documented SEL behaviour on: realism 'sel' AND the Real Mirrored Bits load codec (the Timed codec is our measurement frame: unchanged)."""
        return self.realism == "sel" and self.codec == "sim"

    def cbad_pct(self) -> float:
        if self.cbad_pu_pct is not None:
            return float(self.cbad_pu_pct)
        return CBAD_PU_PCT_SEL if self.sel else CBAD_PU_PCT_OLD

    def fail_states(self) -> List[Optional[int]]:
        """Per bit, what goes into the security counts while ROK=0: 0, 1, or None = hold (SEL 'P' / 'X').  Legacy: rmb_default, applied at once."""
        if not self.sel:
            return [1 if x else 0 for x in self.rmb_default]
        return [None if c in "PpXx" else int(c) for c in self.rmb_fl]

    @property
    def echo_role(self) -> str:
        from .codec import get_codec
        if get_codec(self.codec).trip_frame:
            return "off"                # frame codec: the echo travels in the frame (sequence + timestamp), so no bit is reserved
        if self.echo == "auto":
            return "near" if self.proto == "A" else "far"
        return self.echo if self.echo in ("near", "far") else "off"

    @property
    def char_bits(self) -> int:
        return 1 + self.bytesize + (0 if self.parity == "N" else 1) + self.stopbits

    def label(self, key: str) -> str:
        return self.labels.get(key) or DEFAULT_LABELS.get(key, key)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["echo_role"] = self.echo_role
        d["sel"] = self.sel
        d["cbad_pct_effective"] = self.cbad_pct()
        d["msg_rate"] = round(NS / max(1, self.nominal_ns()), 2)
        d["line_util_pct"] = self.line_util_pct()
        d["relay_label"] = self.relay_desc()
        return d

    def relay_desc(self) -> str:
        """The relay model this end acts like; says 'custom rate' when the rate was changed away from that model's rate."""
        from .relays import relay
        r = relay(self.relay_model)
        if not r:
            return ""
        rs = r["settings"]
        same = self.rate_mode == rs["rate_mode"] and (self.rate_mode != "per_cycle" or self.per_cycle == rs.get("per_cycle", 4))
        return r["label"] if same else f"custom rate (started from {r['label']})"

    @classmethod
    def from_dict(cls, d: Optional[dict]) -> "Settings":
        base = cls()
        for k, v in (d or {}).items():
            if hasattr(base, k) and k not in ("echo_role", "char_bits", "sel", "cbad_pct_effective", "msg_rate", "line_util_pct", "relay_label"):
                setattr(base, k, v)
        base.validate()
        return base

    def validate(self) -> None:
        if self.proto not in ("A", "B"):
            raise ValueError("PROTO must be A or B")
        if not (self.baud > 0):
            raise ValueError("baud must be positive")
        if self.parity not in ("N", "E", "O"):
            raise ValueError("parity must be N, E or O")
        if self.stopbits not in (1, 2):
            raise ValueError("stop bits must be 1 or 2")
        if self.bytesize not in (7, 8):
            raise ValueError("data bits must be 7 or 8")
        if isinstance(self.resync, str):                         # the form sends "true" / "false"
            self.resync = self.resync.strip().lower() in ("1", "true", "yes", "on")
        if self.realism not in ("sel", "legacy"):
            raise ValueError("realism must be sel or legacy")
        lo, hi = (1, 4) if self.sel else (0, 31)                 # SEL TXID / RXID range 1-4 (SEL-311C Table H.1, SEL-487B Table 4.17)
        for k in ("tx_id", "rx_id"):
            if not lo <= getattr(self, k) <= hi:
                raise ValueError(f"{k.upper()} must be {lo}..{hi}" + (" (SEL range)" if self.sel else ""))
        if not isinstance(self.rmb_fl, str) or len(self.rmb_fl) != 8 or any(c not in "01PpXx" for c in self.rmb_fl):
            raise ValueError("RMBnFL needs 8 characters, each 0, 1 or P (hold the last value), RMB1 first")
        if self.cbad_pu_pct is not None and not 0 <= float(self.cbad_pu_pct) <= 100:
            raise ValueError("CBAD_PU must be 0..100 %")
        if self.tx_id == self.rx_id and not self.loopback_test:
            raise ValueError("TX_ID and RX_ID must be different: a message that carries our own TX_ID is how a loop-back is recognised (spec 3.3)")
        if not (1 <= self.rok_n <= 1000):
            raise ValueError("ROK after N must be 1..1000")
        if self.k_timing < 1.0:
            raise ValueError("K must be at least 1")
        if not 1 <= self.echo_bit <= 8 or not 1 <= self.trip_bit <= 8:
            raise ValueError("bit numbers are 1..8")
        for k in ("rmb_pu", "rmb_do", "rmb_default"):
            v = getattr(self, k)
            if len(v) != 8:
                raise ValueError(f"{k} needs 8 values")
        if any(int(x) < 1 for x in self.rmb_pu + self.rmb_do):
            raise ValueError("PU / DO counts must be at least 1")
        if self.sel and any(int(x) > 8 for x in self.rmb_pu + self.rmb_do):
            raise ValueError("RMBnPU / RMBnDO are 1..8 messages (SEL range)")
        if self.rate_mode not in ("max", "paced", "per_cycle"):
            raise ValueError("rate mode must be max, paced or per_cycle")
        self.line_hz, self.per_cycle = int(self.line_hz), int(self.per_cycle)
        if self.line_hz not in (50, 60) or self.per_cycle < 1:
            raise ValueError("power-system frequency 50 or 60 Hz, at least 1 message per cycle")
        from .relays import RELAY_MODELS
        if self.relay_model and self.relay_model not in RELAY_MODELS:
            raise ValueError("relay model must be one of " + ", ".join(RELAY_MODELS))
        if self.timed_match not in ("rate", "line"):
            raise ValueError("Timed rate must be 'rate' (same message period) or 'line' (same line load)")

    def wire_ns(self) -> int:
        """Time one message takes on the wire at this baud: the shortest possible interval (back to back = 100 % of the line)."""
        from .codec import get_codec
        return int(round(get_codec(self.codec).chars_per_msg * self.char_bits * NS / float(self.baud)))

    def relay_period_ns(self) -> int:
        """Message period of the relay the rate setting describes, for a relay-sized message (SimCodec, 4 characters)."""
        from .codec import SimCodec
        wire = int(round(SimCodec.chars_per_msg * self.char_bits * NS / float(self.baud)))
        if self.rate_mode == "per_cycle":
            return max(wire, int(NS / (self.line_hz * self.per_cycle)))
        if self.rate_mode == "paced":
            return max(wire, int(PACED_MS.get(int(self.baud), PACED_MIN_MS) * 1e6))
        return wire

    def nominal_ns(self) -> int:
        """Interval between messages we send (and expect to receive: both ends are assumed to use the same rate)."""
        from .codec import get_codec, SimCodec
        wire = self.wire_ns()
        if self.rate_mode == "max":
            return wire
        codec = get_codec(self.codec)
        if codec.trip_frame and self.timed_match == "line":
            # same bits per second as the relay's stream: the longer timed frame is sent proportionally less often
            return max(wire, int(round(self.relay_period_ns() * codec.chars_per_msg / SimCodec.chars_per_msg)))
        if self.rate_mode == "per_cycle":
            return max(wire, int(NS / (self.line_hz * self.per_cycle)))
        return max(wire, int(PACED_MS.get(int(self.baud), PACED_MIN_MS) * 1e6))

    def line_util_pct(self) -> float:
        """Share of the line (this baud, one direction) the planned message stream uses: wire time per message / message period."""
        return round(100.0 * self.wire_ns() / max(1, self.nominal_ns()), 1)

    def late_limit_ns(self) -> int:
        """A message gap longer than this drops ROK.  SEL: 'no message received in the time three messages have been sent' (SEL-311C H.2), never tighter
        than the host floor.  Legacy: K x the nominal interval (and a single late message is rejected as 'timing')."""
        if self.sel:
            return max(3 * self.nominal_ns(), int(self.late_floor_ms * 1e6))
        return max(int(self.k_timing * self.nominal_ns()), int(self.late_floor_ms * 1e6))


def proto_warning(a_proto: str, b_proto: str) -> Optional[str]:
    if a_proto == b_proto:
        return f"Both ends are set to PROTO {a_proto}. The two ends of a Mirrored Bits channel must be opposite (one A, one B)."
    return None


class RxBits:
    """RMB1..8 with per-bit security counts (spec 5).  0->1 only after PU consecutive good messages showing 1, 1->0 only after DO showing 0.
    While ROK=0 every bit sits at its default and the counts restart; after recovery updates run through the counts again."""

    def __init__(self, pu: List[int], do: List[int], default: List[int], fail: Optional[List[Optional[int]]] = None):
        self.pu, self.do, self.default = list(pu), list(do), [1 if x else 0 for x in default]
        self.fail = fail                 # SEL: per-bit fail state fed THROUGH the counts while ROK=0 (None = hold).  None = legacy (jump to default)
        if fail is not None:
            self.default = [0 if f is None else f for f in fail]    # start-up value: no valid value received yet, so 'hold' starts at 0
        self.state = list(self.default)
        self._cnt = [0] * 8

    def feed_fail(self) -> List[int]:
        """SEL: one message slot with ROK=0: the fail state goes into the pickup / dropout counts like received data (SEL-311C H.3, SEL-487B R.4.17)."""
        if self.fail is None:
            return []
        bits = 0
        for i in range(8):
            v = self.state[i] if self.fail[i] is None else self.fail[i]
            bits |= v << i
        return self.update(bits)

    def reset_counts(self) -> None:
        self._cnt = [0] * 8

    def to_defaults(self) -> List[int]:
        """ROK went 0: every bit to its default.  Returns the indexes that changed."""
        ch = [i for i in range(8) if self.state[i] != self.default[i]]
        self.state = list(self.default)
        self._cnt = [0] * 8
        return ch

    def update(self, bits: int) -> List[int]:
        """A good message while ROK=1.  Returns indexes that changed."""
        ch = []
        for i in range(8):
            v = (bits >> i) & 1
            if v == self.state[i]:
                self._cnt[i] = 0
                continue
            self._cnt[i] += 1
            if self._cnt[i] >= (self.pu[i] if v else self.do[i]):
                self.state[i] = v
                self._cnt[i] = 0
                ch.append(i)
        return ch

    @property
    def value(self) -> int:
        return sum(1 << i for i in range(8) if self.state[i])


class Channel:
    """ROK / lost channel / RBAD / CBAD / LBOK for one receive direction.

    Events (name, t_ns, detail) go to `on_event`; names: rok, rbad, cbad, lost, loopback, lbok, echo_alarm (the engine adds the others)."""

    def __init__(self, s: Settings, t0_ns: int, on_event: Callable[[str, int, dict], None] = lambda *a: None):
        self.s, self.on_event = s, on_event
        self.nominal_ns = s.nominal_ns()
        self.late_ns = s.late_limit_ns()
        self.lost_ns = self.late_ns if s.sel else max(3 * self.nominal_ns, 2 * self.late_ns)   # spec 4: at least 1 valid message per 3 messages' worth of time
        self.t0 = t0_ns
        self.rok = 0
        self.rbad = 0
        self.cbad = 0
        self.lbok = 0
        self.lost = 0                    # no valid message for 3 messages' worth of time
        self.loopback_seen = 0           # latched: we heard our own TX_ID
        self.ok_run = 0
        self.last_arrival: Optional[int] = None      # last message of any kind (good or rejected)
        self.last_good: Optional[int] = None
        self.rok0_since: Optional[int] = t0_ns
        self.first_rok: Optional[int] = None
        self.rok_since: Optional[int] = None
        # counters
        self.rejects: Dict[str, int] = {r: 0 for r in REASONS}
        self.rejects["loopback"] = 0
        self.rejects["missing"] = 0      # time ran out with no message at all (not a received message) - SEL "Underrun"
        self.rejects["resync"] = 0       # an attention (re-sync) message took the channel down - SEL "Re-Sync"
        self.msgs_good = 0
        self.msgs_rejected = 0
        self.rok_drops = 0               # ROK 1 -> 0
        self.rbad_events = 0
        self.cbad_events = 0
        self.lost_events = 0
        self.rbad_total_ns = 0
        self.longest_outage_ns = 0
        self._outage_start: Optional[int] = None
        self.outages: List[Tuple[int, int]] = []     # closed ROK=0 periods after first ROK (kept: last 2000)
        self._down: Deque[Tuple[int, int]] = deque()  # closed ROK=0 intervals for the rolling window
        self._down_sum = 0
        self._rbad_since: Optional[int] = None

    # ------------------------------------------------------------ events in
    def good(self, t: int, loopback_ok: bool = False) -> bool:
        """A message that passed every check.  Returns True when ROK just went 1."""
        self.msgs_good += 1
        self.last_arrival = self.last_good = t
        if self.lost:
            self.lost = 0
        self.ok_run += 1
        if loopback_ok:
            if not self.lbok:
                self.lbok = 1
                self.on_event("lbok", t, {"value": 1})
        rose = False
        if not self.rok and self.ok_run >= self.s.rok_n:
            self._rok_up(t)
            rose = True
        return rose

    def bad(self, t: int, reason: str, arrived: bool = True) -> bool:
        """A rejected message.  Returns True when ROK just went 0."""
        self.rejects[reason] = self.rejects.get(reason, 0) + 1
        self.msgs_rejected += 1
        if arrived:
            self.last_arrival = t
        if reason == "loopback" and not self.loopback_seen:
            self.loopback_seen = 1
            self.on_event("loopback", t, {"value": 1})
        if reason != "loopback" and self.s.loopback_test and self.lbok:
            self.lbok = 0
            self.on_event("lbok", t, {"value": 0})
        self.ok_run = 0
        return self._rok_down(t, reason)

    def attention(self, t: int, drop: bool) -> bool:
        """An attention (re-sync) message arrived: it is not data, so the good-message run restarts; `drop` = it takes ROK down (SEL-311C H.3).
        Returns True when ROK just went 0."""
        self.last_arrival = t
        self.ok_run = 0
        if not drop:
            return False
        self.rejects["resync"] += 1
        return self._rok_down(t, "resync")

    def tick(self, t: int) -> None:
        """Time passing: missing messages, lost channel, RBAD, CBAD."""
        if self.last_arrival is None:
            ref = self.t0
        else:
            ref = self.last_arrival
        if self.rok and t - ref > self.late_ns:
            self.rejects["missing"] += 1
            self.ok_run = 0
            self._rok_down(ref + self.late_ns, "missing")
        elif not self.rok and self.ok_run and t - ref > self.late_ns:
            self.ok_run = 0                  # spec 4: N CONSECUTIVE good messages. A message went missing while ROK was 0: the count starts again
        lg = self.last_good if self.last_good is not None else self.t0
        if not self.lost and t - lg > self.lost_ns:
            self.lost = 1
            self.lost_events += 1
            self.on_event("lost", lg + self.lost_ns, {"value": 1})
        if not self.rok and self.rok0_since is not None and not self.rbad and (t - self.rok0_since) >= int(self.s.rbad_pu_s * NS):
            self.rbad = 1
            self.rbad_events += 1
            self._rbad_since = self.rok0_since + int(self.s.rbad_pu_s * NS)
            self.on_event("rbad", self._rbad_since, {"value": 1})
        self._cbad_eval(t)

    # ------------------------------------------------------------ transitions
    def _rok_up(self, t: int) -> None:
        self.rok = 1
        self.rok_since = t
        if self.first_rok is None:
            self.first_rok = t
        else:
            self._close_down(t)
        self.rok0_since = None
        if self.rbad:
            self.rbad = 0
            self.rbad_total_ns += max(0, t - (self._rbad_since or t))
            self.on_event("rbad", t, {"value": 0})
        self.on_event("rok", t, {"value": 1})
        self._cbad_eval(t)

    def _rok_down(self, t: int, reason: str) -> bool:
        if not self.rok:
            return False
        self.rok = 0
        self.rok0_since = t
        self.rok_drops += 1
        self._outage_start = t
        self.on_event("rok", t, {"value": 0, "reason": reason})
        self._cbad_eval(t)
        return True

    def _close_down(self, t: int) -> None:
        s = self._outage_start
        self._outage_start = None
        if s is None:
            return
        self.longest_outage_ns = max(self.longest_outage_ns, t - s)
        self.outages.append((s, t))
        if len(self.outages) > 2000:
            del self.outages[0]
        self._down.append((s, t))
        self._down_sum += t - s

    # ------------------------------------------------------------ CBAD: rolling unavailability
    def window_down_ns(self, t: int) -> int:
        w0 = t - int(self.s.cbad_window_s * NS)
        while self._down and self._down[0][1] <= w0:
            a, b = self._down.popleft()
            self._down_sum -= b - a
        tot = self._down_sum
        if self._down and self._down[0][0] < w0:
            tot -= w0 - self._down[0][0]
        if self._outage_start is not None and self.first_rok is not None:
            tot += t - max(self._outage_start, w0)
        return max(0, tot)

    def unavailability_pct(self, t: int) -> float:
        w = int(self.s.cbad_window_s * NS)
        if self.first_rok is None:           # never up. The start-up seconds do not count, but a whole window without ROK is 100 % unavailable (spec 4)
            return 100.0 if t - self.t0 >= w else 0.0
        span = max(min(w, t - self.first_rok), min(w, NS))
        return 100.0 * self.window_down_ns(t) / span if span > 0 else 0.0

    def _cbad_eval(self, t: int) -> None:
        pct = self.unavailability_pct(t)
        if not self.cbad and pct > self.s.cbad_pct():
            self.cbad = 1
            self.cbad_events += 1
            self.on_event("cbad", t, {"value": 1, "pct": round(pct, 2)})
        elif self.cbad and pct <= self.s.cbad_pct():
            self.cbad = 0
            self.on_event("cbad", t, {"value": 0, "pct": round(pct, 2)})

    # ------------------------------------------------------------ whole-run numbers
    def down_ns_total(self, t: int) -> int:
        """ROK=0 time since the first ROK."""
        if self.first_rok is None:
            return 0
        tot = sum(b - a for a, b in self.outages)
        if self._outage_start is not None:
            tot += t - self._outage_start
        return tot

    def stats(self, t: int) -> dict:
        up_since = self.first_rok
        span = (t - up_since) if up_since is not None else 0
        down = self.down_ns_total(t)
        longest = self.longest_outage_ns
        if self._outage_start is not None and up_since is not None:
            longest = max(longest, t - self._outage_start)
        return {
            "rok": self.rok, "rbad": self.rbad, "cbad": self.cbad, "lbok": self.lbok, "lost": self.lost, "loopback": self.loopback_seen,
            "msgs_good": self.msgs_good, "msgs_rejected": self.msgs_rejected, "rejects": dict(self.rejects),
            "rok_drops": self.rok_drops, "rbad_events": self.rbad_events, "cbad_events": self.cbad_events, "lost_events": self.lost_events,
            "unavail_pct": round(100.0 * down / span, 4) if span > 0 else 0.0,
            "availability_pct": round(100.0 - 100.0 * down / span, 4) if span > 0 else 0.0,
            "window_unavail_pct": round(self.unavailability_pct(t), 3),
            "longest_outage_ms": round(longest / 1e6, 3), "outage_count": len(self.outages) + (1 if self._outage_start is not None and up_since is not None else 0),
            "rbad_total_s": round((self.rbad_total_ns + ((t - self._rbad_since) if self.rbad and self._rbad_since else 0)) / NS, 3),
            "first_rok_s": None if up_since is None else round((up_since - self.t0) / NS, 3),
            "ok_time_s": round(max(0, span - down) / NS, 3), "down_time_s": round(down / NS, 3),
        }
