"""SEL relay models the Mirrored Bits emulator can act like: message rate (transmit mode) and the channel defaults each one ships with.
One source for the presets (profiles.py), the settings form, the results and the AI guide.  Facts and their sources: docs/research/SEL-MIRRORED-BITS.md.

Only what SEL documents is set here.  Our message format is still our own: emulator-to-emulator only, NOT wire-compatible with SEL relays."""
from __future__ import annotations

from typing import Dict, Optional

# key -> what the emulator does when it acts like that relay.  "settings" go into profile.mirrored.settings.
RELAY_MODELS: Dict[str, dict] = {
    "sel300": {
        "label": "SEL-351 / 751 / 651R class (300 series)",
        "short": "SEL-300 class",
        "rate": "1 message per 1/4 power-system cycle: 240 a second at 60 Hz, 200 at 50 Hz (SPEED 9600-57600; 1/2 cycle at 4800)",
        "source": ("SEL-311C instruction manual, Appendix H, Table H.2; SEL-351S Table H.2; SEL-751 / 751A and SEL-700G (700GT / 700GT+) Table J.1 "
                   "(same 4 messages per cycle). SEL-651R assumed to be the same class: its manual was not available"),
        "settings": {"rate_mode": "per_cycle", "per_cycle": 4, "line_hz": 60, "rbad_pu_s": 60.0, "cbad_pu_pct": 0.1, "rmb_fl": "PPPPPPPP",
                     "rmb_pu": [1] * 8, "rmb_do": [1] * 8},
        "defaults_note": "RBADPU 60 s, CBADPU 1000 ppm (0.1 %), RXDFLT XXXXXXXX (hold the last value = P), RMBnPU / RMBnDO 1 (SEL-311C Table H.1; same in the SEL-351S and SEL-751 manuals)",
    },
    "sel400n": {
        "label": "SEL-400 series, normal (TXMODE=N)",
        "short": "SEL-400 TXMODE=N",
        "rate": "1 message every 1.0 ms at 38400 (2 ms at 19200, 4 ms at 9600, 8 ms at 4800): the line is full",
        "source": "SEL-487B instruction manual, Table 4.18 (TXMODE = N); SEL-411L Table 2.12",
        "settings": {"rate_mode": "max", "rbad_pu_s": 10.0, "cbad_pu_pct": 2.0, "rmb_fl": "PPPPPPPP", "rmb_pu": [1] * 8, "rmb_do": [1] * 8},
        "defaults_note": "RBADPU 10 s, CBADPU 20000 ppm (2 %), RMBnFL P (hold), RMBnPU / RMBnDO 1 (SEL-487B Table 4.17)",
    },
    "sel400p": {
        "label": "SEL-400 series, paced (TXMODE=P)",
        "short": "SEL-400 TXMODE=P",
        "rate": "no faster than every 3 ms at 38400 and 19200 (4 ms at 9600, 8 ms at 4800); needed when the other end is not an SEL-400 relay",
        "source": "SEL-487B instruction manual, Table 4.18 and p. R.4.19 (TXMODE = P); SEL-411L Table 2.12",
        "settings": {"rate_mode": "paced", "rbad_pu_s": 10.0, "cbad_pu_pct": 2.0, "rmb_fl": "PPPPPPPP", "rmb_pu": [1] * 8, "rmb_do": [1] * 8},
        "defaults_note": "RBADPU 10 s, CBADPU 20000 ppm (2 %), RMBnFL P (hold), RMBnPU / RMBnDO 1 (SEL-487B Table 4.17)",
    },
}

STRESS_LABEL = "stress: 100 % line, matches SEL-400 normal only"


def relay(key: Optional[str]) -> Optional[dict]:
    return RELAY_MODELS.get(key or "")


def relay_label(key: Optional[str]) -> str:
    r = relay(key)
    return r["label"] if r else ""


def rate_sentence(mb: dict) -> str:
    """One plain line for results / reports: relay model, message rate and the share of the serial line used (planned and measured)."""
    if mb.get("msg_rate_planned") is None:
        return ""
    who = mb.get("relay_label") or ("back to back (" + STRESS_LABEL + ")" if mb.get("rate_mode") == "max" else "custom rate")
    s = (f"Acting like: {who}. Message rate {mb.get('msg_rate_planned')} a second (sent {mb.get('tx_rate')} a second), "
         f"{mb.get('line_util_pct')} % of the {mb.get('baud')}-baud line in each direction (measured {mb.get('line_util_measured_pct')} %).")
    if mb.get("timed_match") == "line":
        s += " Timed frames are longer than a relay message, so they were sent less often to put the SAME load on the line as the relay."
    return s
