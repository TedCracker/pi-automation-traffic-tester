"""Preset clean-up: "DER trip — Mirrored Bits mode" merged into the SEL-300 class test; the IP "Mirrored-Bits-like" generator renamed and sent at 240/s.
Saved tests, edits, baselines, old results and old export files must keep working (docs/dev/PRESET-CLEANUP-checks.md)."""
import json

import pytest
from _cmpfix import trip_run
from _oldpresets import DER_MB, OLD_GEN, add_old_der_row, add_old_gen_row, add_old_trip_row, old_der_default, old_gen_default, old_trip_default
from traffic_tester import apps as A
from traffic_tester import compare as C
from traffic_tester import profiles as P
from traffic_tester.store import Store

SEL300 = P.SEL300_PRESET
NEW_GEN = "SEL-300-rate trip stream over IP (240/s)"


def names(st):
    return [p["name"] for p in st.list_profiles()]


def test_the_renamed_generator_sends_at_the_sel300_rate():
    ps = {p["name"]: p for p in P.builtin_presets()}
    assert OLD_GEN not in ps and DER_MB not in ps
    (s,) = ps[NEW_GEN]["gen"]["streams"]
    assert s["type"] == "udp" and s["rate"]["pps"] == 240 and s["size"] == {**s["size"], "mode": "fixed", "size": 66}
    text = ps[NEW_GEN]["description"]
    assert "4-byte" in text and "SEL relay tests" in text and "Not the Mirrored Bits protocol" in text
    assert all(a["stream"]["rate"].get("pps") != 200 for a in A._LIB)                # no test-set application carried the old stream


def test_listing_the_presets_again_never_grows_the_info_panel():
    a = [p["info"] for p in P.builtin_presets() if p["name"] == SEL300]
    assert a == [p["info"] for p in P.builtin_presets() if p["name"] == SEL300]


def test_an_untouched_der_preset_disappears_and_its_baseline_and_results_carry_over(tmp_path):
    st = Store(str(tmp_path))
    add_old_der_row(st)
    kw = dict(extra_prof={"mode": "mirrored", "builtin": True})
    base = trip_run(st, name=DER_MB, p99=30.0, **kw)
    kind = C.kind_of(st.get_run(base))
    st.set_setting("baselines", {f"{kind}|{DER_MB}": base})
    st2 = Store(str(tmp_path))
    assert DER_MB not in names(st2) and names(st2).count(SEL300) == 1
    assert st2.get_setting("baselines") == {f"{kind}|{SEL300}": base}
    assert st2.get_run(base)["profile"]["name"] == DER_MB                             # the old result still reads as it was made
    assert C.baseline_for(st2, st2.get_run(base))["id"] == base                       # an old run and a new run share the baseline
    later = trip_run(st2, name=SEL300, p99=40.0, **kw)
    assert C.baseline_for(st2, st2.get_run(later))["id"] == base
    Store(str(tmp_path))                                                              # a second start changes nothing
    assert st2.get_setting("baselines") == {f"{kind}|{SEL300}": base}


def test_an_edited_der_preset_becomes_the_users_test_exactly_as_saved(tmp_path):
    st = Store(str(tmp_path))
    pid = add_old_der_row(st, {"threshold_ms": 80, "mirrored": {"codec": "sim"}})
    before = st.get_profile(pid)
    st2 = Store(str(tmp_path))
    after = st2.get_profile(pid)
    assert after["name"] == DER_MB and not after["builtin"] and "preset_key" not in after
    same = lambda p: {k: v for k, v in p.items() if k not in ("builtin", "preset_key", "default_name", "edited", "position", "override_error")}
    assert same(after) == same(before)
    assert names(st2).count(DER_MB) == 1 and names(st2).count(SEL300) == 1
    st3 = Store(str(tmp_path))                                                        # still there, still the same, after another start
    assert same(st3.get_profile(pid)) == same(before) and st3.name_aliases() == {}


def test_an_edited_sel300_test_keeps_the_real_load_it_had(tmp_path):
    st = Store(str(tmp_path))
    row = next(p for p in st.list_profiles() if p["name"] == SEL300)
    assert row["mirrored"]["codec"] == "trip"
    st.db.execute("UPDATE profiles SET override_json=? WHERE id=?", (json.dumps({"duration_s": 60}), row["id"]))      # edited on 1.14.0 (Real load then)
    st.db.execute("DELETE FROM settings WHERE key='mb_sel300_codec_pinned'")
    st2 = Store(str(tmp_path))
    p = st2.get_profile(row["id"])
    assert p["mirrored"]["codec"] == "sim" and p["duration_s"] == 60
    st2.reset_profile(row["id"])
    assert Store(str(tmp_path)).get_profile(row["id"])["mirrored"]["codec"] == "trip"


def test_the_old_generator_row_is_renamed_in_place(tmp_path):
    st = Store(str(tmp_path))
    st.db.execute("DELETE FROM profiles WHERE name=?", (NEW_GEN,))
    pid = add_old_gen_row(st, hidden=1)
    dup = st.create_profile({**old_gen_default(), "name": "my 200 per second"})
    st.set_setting("baselines", {f"generator|{OLD_GEN}": 7})
    st2 = Store(str(tmp_path))
    p = st2.get_profile(pid)
    assert p["name"] == NEW_GEN and p["builtin"] and p["hidden"] and p["gen"]["streams"][0]["rate"]["pps"] == 240
    assert OLD_GEN not in names(st2) and names(st2).count(NEW_GEN) == 1
    assert st2.get_profile(dup["id"])["gen"]["streams"][0]["rate"]["pps"] == 200      # a copy keeps what was saved
    assert st2.get_setting("baselines") == {f"generator|{NEW_GEN}": 7} and st2.name_aliases() == {OLD_GEN: NEW_GEN}


def test_importing_a_file_from_before_the_merge(tmp_path):
    untouched = {**old_der_default(), "preset_key": P.preset_key(DER_MB), "edited": False}
    gen = {**old_gen_default(), "preset_key": P.preset_key(OLD_GEN), "edited": False}
    sel = next(p for p in P.builtin_presets() if p["name"] == SEL300)
    sel_old = {**sel, "mirrored": {**sel["mirrored"], "codec": "sim"}, "preset_key": P.preset_key(SEL300), "edited": False}
    st = Store(str(tmp_path / "a"))
    n = len(names(st))
    st.import_profiles({**P.export_profiles([untouched, gen, sel_old]),
                        "test_state": {"hidden": [P.preset_key(DER_MB), P.preset_key(OLD_GEN)], "order": []}})
    assert len(names(st)) == n
    ps = {p["name"]: p for p in st.list_profiles()}
    assert ps[SEL300]["mirrored"]["codec"] == "trip" and not ps[SEL300]["edited"] and not ps[SEL300]["hidden"] and ps[NEW_GEN]["hidden"]
    edited = {**untouched, "threshold_ms": 80, "edited": True}
    st.import_profiles({**P.export_profiles([edited]), "test_state": {"hidden": [], "order": [P.preset_key(DER_MB)]}})
    mine = next(p for p in st.list_profiles() if p["name"] == DER_MB)
    assert not mine["builtin"] and mine["threshold_ms"] == 80


IP_TRIP, OVERNIGHT, B2B = "DER trip test (IP)", "Overnight soak", "Back-to-back baseline"
MERGED2 = {IP_TRIP: P.IP_STREAM, OVERNIGHT: P.SOAK_24H, B2B: P.BASELINE_SERIAL}


def test_the_three_merged_presets_are_gone_and_their_replacements_exist():
    from traffic_tester import baseline as BL
    from traffic_tester.fitness import serial_soak
    ps = {p["name"]: p for p in P.builtin_presets()}
    assert not set(MERGED2) & set(ps) and "Quick link check" in ps and "DER transfer trip \u2014 Orbit radio (2 s budget)" in ps
    assert P.IP_STREAM == NEW_GEN and ps[P.IP_STREAM]["gen"]["duration_s"] == 600 and ps[P.IP_STREAM]["gen"]["rule"]["max_latency_ms"] == 60
    assert ps[P.SOAK_24H]["gen"]["duration_s"] == 86400
    assert BL.part_profiles()[0]["name"] == P.BASELINE_SERIAL
    s = serial_soak()                                    # everything the Overnight soak measured is in the serial form
    assert (s["transport"], s["interval_ms"], s["idle_gaps_s"], s["idle_repeats"], s["idle_mode"], s["summary_interval_s"]) == ("serial", 100, [5, 30, 120, 600], 3, "interleaved", 10)
    assert 12 * 3600 in s["length_choices"] and s["threshold_ms"] == 60


@pytest.mark.parametrize("old", list(MERGED2))
def test_an_untouched_merged_preset_disappears_and_old_results_still_read(tmp_path, old):
    st = Store(str(tmp_path))
    add_old_trip_row(st, old, hidden=1)
    rid = trip_run(st, name=old, p99=5.0, extra_prof={"builtin": True})
    st.set_setting("baselines", {f"trip|{old}": rid})
    n = len(names(st))
    st2 = Store(str(tmp_path))
    assert old not in names(st2) and len(names(st2)) == n - 1
    assert st2.get_run(rid)["profile"]["name"] == old and C.baseline_for(st2, st2.get_run(rid))["id"] == rid
    if old == B2B:                                       # same test under the set's name: the baseline moves, a new run of the set is compared with it
        assert st2.get_setting("baselines") == {f"trip|{P.BASELINE_SERIAL}": rid}
        later = trip_run(st2, name=P.BASELINE_SERIAL, p99=6.0)
        assert C.baseline_for(st2, st2.get_run(later))["id"] == rid
    else:                                                # a traffic test replaced a trip test: numbers are not comparable, the baseline stays with the old results
        assert st2.get_setting("baselines") == {f"trip|{old}": rid} and st2.name_aliases() == {}


@pytest.mark.parametrize("old", list(MERGED2))
def test_an_edited_merged_preset_becomes_the_users_test_exactly_as_saved(tmp_path, old):
    st = Store(str(tmp_path))
    pid = add_old_trip_row(st, old, {"threshold_ms": 80})
    before = st.get_profile(pid)
    st2 = Store(str(tmp_path))
    after = st2.get_profile(pid)
    same = lambda p: {k: v for k, v in p.items() if k not in ("builtin", "preset_key", "default_name", "edited", "position", "override_error")}
    assert after["name"] == old and not after["builtin"] and after["threshold_ms"] == 80 and same(after) == same(before)
    assert same(Store(str(tmp_path)).get_profile(pid)) == same(before)


@pytest.mark.parametrize("old", list(MERGED2))
def test_importing_a_merged_preset_from_an_old_file(tmp_path, old):
    st = Store(str(tmp_path))
    d = {**old_trip_default(old), "preset_key": P.preset_key(old), "edited": False}
    n = len(names(st))
    st.import_profiles({**P.export_profiles([d]), "test_state": {"hidden": [P.preset_key(old)], "order": []}})
    assert len(names(st)) == n
    st.import_profiles({**P.export_profiles([{**d, "threshold_ms": 80, "edited": True}]), "test_state": {"hidden": [], "order": []}})
    mine = next(p for p in st.list_profiles() if p["name"] == old)
    assert not mine["builtin"] and mine["threshold_ms"] == 80


def test_a_row_from_before_test_editing_is_retired_too(tmp_path):
    st = Store(str(tmp_path))
    st.db.execute("INSERT INTO profiles(name,builtin,json) VALUES(?,1,?)", (OVERNIGHT, json.dumps(old_trip_default(OVERNIGHT))))
    assert OVERNIGHT not in names(Store(str(tmp_path)))


def test_every_preset_builder_validates():
    """Every *_presets() function builds and validates, twice over (an info panel over its size limit fails here)."""
    from traffic_tester.fitness import fitness_presets, serial_soak
    for _ in range(2):
        for fn in (P._trip_presets, P.relay_presets, P.generator_presets, P.sniffer_presets, P.testset_presets, fitness_presets, P.builtin_presets):
            for p in fn():
                P.validate_profile(p)
        P.validate_profile(serial_soak())
