"""The built-ins 1.14.0 shipped that were later merged / renamed, written into a database the way that version stored them (for migration tests)."""
import json

from traffic_tester import profiles as P

DER_MB = "DER trip — Mirrored Bits mode"
OLD_GEN = "Mirrored-Bits-like small frames"


def old_der_default() -> dict:
    return P.validate_profile({"name": DER_MB, "description": "old", "builtin": True, "transport": "serial", "serial": {"baud": 38400}, "mode": "mirrored",
                               "frame": "compact", "interval_ms": 50, "duration_s": 600, "length_choices": [60, 600, 3600, 86400], "threshold_ms": 60,
                               "rule": {"percentile": 99}, "mirrored": {"codec": "trip", "limit_basis": "one_way_est", "settings": P.SEL300_RATE}})


def old_gen_default() -> dict:
    return P.validate_profile({"name": OLD_GEN, "description": "old", "builtin": True, "kind": "generator", "duration_s": 3600,
                               "gen": {"duration_s": 60, "rule": {"max_loss_pct": 0.1},
                                       "streams": [{"name": "Trip-like UDP", "type": "udp", "rate": {"pps": 200}, "size": {"mode": "fixed", "size": 80}}]}})


def _add(st, default, override, hidden=0, position=2.5) -> int:
    eff = P.validate_profile({**P.merge_profile(default, override), "builtin": True}) if override else default
    cur = st.db.execute("INSERT INTO profiles(name,builtin,json,preset_key,position,hidden,override_json) VALUES(?,1,?,?,?,?,?)",
                        (eff["name"], json.dumps(eff), P.preset_key(default["name"]), position, hidden, json.dumps(override) if override else None))
    return cur.lastrowid


def add_old_der_row(st, override=None, **kw) -> int:
    return _add(st, old_der_default(), override, **kw)


def add_old_gen_row(st, **kw) -> int:
    return _add(st, old_gen_default(), None, **kw)


_IDLE = [5, 30, 120]
OLD_TRIPS = {   # the three trip presets merged in part 2, as 1.14.0 defined them
    "DER trip test (IP)": dict(transport="udp", frame="extended", interval_ms=50, duration_s=600, threshold_ms=60, length_choices=[60, 600, 3600, 86400],
                               idle_gaps_s=_IDLE, idle_repeats=3),
    "Overnight soak": dict(transport="serial", serial={"baud": 38400}, interval_ms=100, duration_s=12 * 3600, threshold_ms=60, idle_gaps_s=[5, 30, 120, 600],
                           idle_repeats=3, idle_mode="interleaved", summary_interval_s=10),
    "Back-to-back baseline": dict(transport="serial", serial={"baud": 38400}, interval_ms=20, duration_s=60, threshold_ms=10, length_choices=[60, 600, 3600],
                                  timeout_ms=200, rule={"percentile": 99, "max_loss_pct": 0}),
}


def old_trip_default(name: str) -> dict:
    return P.validate_profile({"name": name, "description": "old", "builtin": True, **OLD_TRIPS[name]})


def add_old_trip_row(st, name: str, override=None, **kw) -> int:
    return _add(st, old_trip_default(name), override, **kw)
