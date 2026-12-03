"""SEL relay-model presets and the DER Mirrored Bits default rate (docs/dev/SEL-MB-PRESETS-checks.md, docs/research/SEL-MIRRORED-BITS.md).
Emulator runs use the simulated clock (tests/mbsim.py), like the other Mirrored Bits timing tests: no wall-clock flakiness."""
import json
import re
from pathlib import Path

import pytest

from mbfix import Chan, run_pair
from _oldpresets import add_old_der_row
from traffic_tester import profiles as P
from traffic_tester.mbemu import Settings
from traffic_tester.mbemu.relays import RELAY_MODELS, STRESS_LABEL, rate_sentence
from traffic_tester.store import Store

SEL300 = "SEL-351 / 751 / 651R class (300 series) — 240 msg/s @60 Hz"
SEL400N = "SEL-400 series — normal (1 ms)"
SEL400P = "SEL-400 series — paced TXMODE=P (3 ms)"
DER_MB = "DER trip — Mirrored Bits mode"          # merged into SEL300
ORBIT = "DER transfer trip — Orbit radio (2 s budget)"
ROOT = Path(__file__).resolve().parent.parent

# name -> (relay key, msg/s at 38400 60 Hz, line %, RBADPU s, CBADPU %)
EXPECT = {SEL300: ("sel300", 240.0, 25.0, 60.0, 0.1), SEL400N: ("sel400n", 960.0, 100.0, 10.0, 2.0), SEL400P: ("sel400p", 333.33, 34.7, 10.0, 2.0)}


def presets():
    return {p["name"]: p for p in P.builtin_presets()}


def settings_of(p, **over):
    m = p["mirrored"]
    return Settings.from_dict({**m["settings"], "codec": m["codec"], "baud": p["serial"]["baud"], **over})


# ------------------------------------------------------------------ each relay preset
@pytest.mark.parametrize("name", list(EXPECT))
def test_relay_preset_rate_line_share_and_sel_defaults(name):
    key, rate, util, rbad, cbad = EXPECT[name]
    p = P.validate_profile(presets()[name])
    assert p["transport"] == "serial" and p["mode"] == "mirrored" and p["serial"]["baud"] == 38400
    assert p["mirrored"]["codec"] == ("trip" if name == SEL300 else "sim")    # the SEL-300 test replaced the Timed DER test
    s = settings_of(p, codec="sim")                                          # Real Mirrored Bits load: what a relay sends
    assert s.sel and s.relay_model == key and s.relay_desc() == RELAY_MODELS[key]["label"]
    d = s.to_dict()
    assert d["msg_rate"] == pytest.approx(rate, rel=0.001) and d["line_util_pct"] == pytest.approx(util, abs=0.1)
    assert s.rbad_pu_s == rbad and s.cbad_pct() == cbad and s.rmb_fl == "PPPPPPPP" and s.rmb_pu == [1] * 8 and s.rmb_do == [1] * 8


@pytest.mark.parametrize("name", list(EXPECT))
def test_relay_preset_info_panel_cites_the_manual_and_says_not_wire_compatible(name):
    p = presets()[name]
    info = p["info"]
    assert set(info) >= {"what", "how", "need", "pass_means", "typical"}
    text = " ".join(info.values())
    assert re.search(r"SEL-(311C|487B) instruction manual.*Table (H\.2|4\.18)", text)
    assert "NOT wire-compatible with SEL relays" in text and "Not wire-compatible with SEL relays" in p["description"]
    assert "[RMBnFL]" in text and "[RMBnPU / RMBnDO]" in text and "[TXID/RXID]" in text


@pytest.mark.parametrize("name", list(EXPECT))
def test_timed_format_runs_at_the_same_line_load(name):
    p = presets()[name]
    sim, timed = settings_of(p, codec="sim"), settings_of(p, codec="trip")
    assert timed.timed_match == "line"
    assert timed.line_util_pct() == pytest.approx(sim.line_util_pct(), abs=0.2)    # same share of the line, longer frame sent less often


def test_sel300_at_50_hz_is_200_messages_a_second():
    s = settings_of(presets()[SEL300], line_hz=50, codec="sim")
    assert s.to_dict()["msg_rate"] == 200.0 and s.line_util_pct() == pytest.approx(20.8, abs=0.1)
    assert s.relay_desc() == RELAY_MODELS["sel300"]["label"]


def test_sel400_rates_do_not_depend_on_frequency_and_follow_table_4_18():
    for hz in (50, 60):
        assert settings_of(presets()[SEL400P], line_hz=hz).nominal_ns() == 3_000_000
    assert settings_of(presets()[SEL400P], baud=19200).nominal_ns() == 3_000_000
    # 4 ms / 8 ms in SEL's table at 9600 / 4800: our 40-bit message takes 4.17 / 8.33 ms there, so it is sent back to back (never faster than the wire)
    assert settings_of(presets()[SEL400P], baud=9600).nominal_ns() == 4_166_667
    assert settings_of(presets()[SEL400P], baud=4800).nominal_ns() == 8_333_333


def test_changing_the_rate_says_custom():
    s = settings_of(presets()[SEL300], rate_mode="max")
    assert s.relay_desc().startswith("custom rate (started from SEL-351")


# ------------------------------------------------------------------ DER presets: 300-series rate instead of back to back
def test_the_merged_preset_is_timed_at_the_sel300_rate_and_the_der_named_one_is_gone():
    assert DER_MB not in presets()
    p = P.validate_profile(presets()[SEL300])
    assert p["mirrored"]["codec"] == "trip" and p["mirrored"]["limit_basis"] == "one_way_est"
    t, sim = settings_of(p), settings_of(p, codec="sim")
    assert t.rate_mode == "per_cycle" and t.per_cycle == 4 and t.line_hz == 60 and t.relay_model == "sel300"
    assert sim.to_dict()["msg_rate"] == 240.0 and sim.line_util_pct() == 25.0 and sim.sel and sim.rbad_pu_s == 60.0
    assert t.line_util_pct() == 25.0 and t.to_dict()["msg_rate"] == pytest.approx(50.5, abs=0.1)
    assert p["threshold_ms"] == 60 and p["rule"]["percentile"] == 99 and p["mirrored"]["max_down_pct"] == 0.1
    assert "Timed" in p["description"] and "Real Mirrored Bits load" in p["description"]


def test_orbit_preset_defaults_to_the_sel300_line_load():
    p = P.validate_profile(presets()[ORBIT])
    t = settings_of(p)
    assert p["serial"]["baud"] == 19200 and t.relay_model == "sel300" and t.line_util_pct() == 50.0
    assert t.nominal_ns() == pytest.approx(19_791_667, abs=10)                # a 19-byte frame every 19.8 ms
    assert t.rmb_pu == [2] * 8 and t.rtt_max_ms == 200.0
    assert "19.8 ms" in p["description"]


def test_back_to_back_stays_selectable_and_is_labelled_stress():
    js = (ROOT / "traffic_tester/static/mbsettings.js").read_text()
    assert "Normal: back to back (stress: 100 % line, matches SEL-400 normal only)" in js
    assert STRESS_LABEL == "stress: 100 % line, matches SEL-400 normal only"
    s = settings_of(presets()[SEL300], codec="sim", rate_mode="max")
    assert s.line_util_pct() == 100.0


# ------------------------------------------------------------------ saved tests keep their old rate
def test_edited_der_presets_are_pinned_to_back_to_back_once(tmp_path):
    st = Store(str(tmp_path))
    rows = {r["preset_key"]: r for r in st.list_profiles() if r.get("builtin")}
    orb, s300 = rows["der-transfer-trip-orbit-radio-2-s-budget"], rows[P.preset_key(SEL300)]
    der_id = add_old_der_row(st, {"duration_s": 60})                         # a 1.13 edit that does not touch the rate
    st.update_profile(s300["id"], {**st.get_profile(s300["id"]), "duration_s": 60})
    own = st.create_profile({"name": "my MB test", "transport": "serial", "mode": "mirrored", "mirrored": {"codec": "sim"}})
    st.db.execute("DELETE FROM settings WHERE key='mb_rate_pinned'")         # as on a Pi updated from 1.13
    st2 = Store(str(tmp_path))

    def eff(store, pid):
        m = store.get_profile(pid)["mirrored"]
        return Settings.from_dict({**(m.get("settings") or {}), "codec": m["codec"]})
    assert eff(st2, der_id).rate_mode == "max" and eff(st2, der_id).relay_model == ""          # edited DER test keeps back to back
    assert st2.get_profile(der_id)["duration_s"] == 60                                        # ... and the user's edit
    assert eff(st2, orb["id"]).rate_mode == "per_cycle"                                       # not edited: gets the new default
    assert eff(st2, s300["id"]).rate_mode == "per_cycle"                                      # never pinned
    assert eff(st2, own["id"]).rate_mode == "max"                                             # own tests: channel default unchanged
    st2.update_profile(orb["id"], {**st2.get_profile(orb["id"]), "duration_s": 120})          # edited AFTER the pin: keeps the new rate
    st3 = Store(str(tmp_path))
    assert eff(st3, orb["id"]).rate_mode == "per_cycle" and st3.get_profile(orb["id"])["duration_s"] == 120
    assert eff(st3, der_id).rate_mode == "max"


# ------------------------------------------------------------------ emulator pair on the simulated clock: the rate and line share actually sent
@pytest.mark.parametrize("name,codec", [(SEL300, "sim"), (SEL300, "trip"), (SEL400P, "sim"), (SEL400N, "sim")])
def test_emulator_sends_the_preset_rate_and_reports_it(name, codec):
    p = presets()[name]
    st = {k: v for k, v in p["mirrored"]["settings"].items() if k != "role_names"}
    a = {**st, "codec": codec, "trip_every_s": 0}
    b = {**st, "codec": codec}
    ea, eb = run_pair(Chan("internal", 38400), 2.0, a=a, b=b)
    m = ea.summary()["mirrored"]
    planned = Settings.from_dict({**a, "baud": 38400}).line_util_pct()
    assert m["line_util_pct"] == planned
    assert abs(m["line_util_measured_pct"] - planned) <= 3.0, m["line_util_measured_pct"]
    assert m["relay_label"] == RELAY_MODELS[st["relay_model"]]["label"]
    assert m["rok_drops"] == 0 and m["availability_pct"] >= 99.0
    line = rate_sentence(m)
    assert "Acting like: SEL-" in line and f"{planned} % of the 38400-baud line" in line
