"""Comfort options (/v1/plan?profile=seat|night|elderly|ac) and Hindi notes, on the toy network."""
import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.routing.hindi import has_template, how_sure_hi, note_hi, notes_hi
from src.routing.planner import PROFILES, Planner
from tests.test_planner import (FORBIDDEN, STANDING_101, bravo_charlie_rows, build_export, bus_legs, by_role, crowd,
                                make)  # noqa: F401  (make is a fixture)

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
BC = ("Bravo Market", "Charlie Chowk", "08:00", "weekday")      # 101UP (fastest) or D-005UP (a smaller bus)


def plan(p, profile, args=BC):
    return p.plan(*args, profile=profile)


# ---------------------------------------------------------------- the default is untouched

def test_no_profile_is_the_usual_answer_and_echoes_none(make):
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    a, b = p.plan(*BC), p.plan(*BC, profile=None)
    assert a == b and a["profile"] is None
    assert [o["roles"] for o in a["options"]] == [["fastest"], ["less_crowded"]]
    assert all("profile_note" not in o for o in a["options"])
    assert len(a["notes_hi"]) == len(a["notes"])


def test_unknown_profile_is_a_value_error(make):
    with pytest.raises(ValueError):
        make(STANDING_101).plan(*BC, profile="vip")


# ---------------------------------------------------------------- seat

def test_seat_picks_the_ride_with_the_least_crowded_and_standing_time(make):
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    res = plan(p, "seat")
    fastest, alt = by_role(res, "fastest"), by_role(res, "less_crowded")
    assert res["profile"] == "seat"
    assert bus_legs(fastest)[0]["route"] == "101UP" and bus_legs(alt)[0]["route"] == "D-005UP"
    assert alt["roles"] == ["less_crowded"] and re.match(r"^\+\d+ min, no crowded stretch$", alt["tradeoff"])
    assert alt["profile_note"].startswith("We cannot promise a seat")          # never promise a seat
    assert DEVANAGARI.search(alt["profile_note_hi"]) and "profile_note" not in fastest


def test_seat_range_uses_the_upper_end_of_the_people_range(make):
    # 101 is 'standing' on average but its upper end is crowded; 301 is steadily standing: 301 has less crowded time
    p = make(bravo_charlie_rows((30, 45, 80), (30, 32, 36)))
    res = plan(p, "seat")
    alt = by_role(res, "less_crowded")
    assert alt is not None and bus_legs(alt)[0]["route"] == "D-005UP"


def test_seat_merges_when_the_fastest_is_already_the_best(make, monkeypatch):
    p = make(bravo_charlie_rows((5, 6, 8), (20, 25, 30)))
    legs = {rid: [("bus", p.route_ri[rid], 1, 2, p.stop_idx["2"], p.stop_idx["3"])] for rid in (101, 301)}
    monkeypatch.setattr(Planner, "_raptor", lambda self, o, d, dep, day, beta: [legs[101]] if beta == 0 else [legs[301]])
    res = plan(p, "seat")
    assert [o["roles"] for o in res["options"]] == [["fastest", "less_crowded"]]
    assert res["options"][0]["profile_note"].startswith("We cannot promise a seat. The fastest option is also")


def test_seat_is_not_offered_when_the_alternative_is_mostly_unknown(make):
    p = make(crowd(101, 2, 80, 90, 100))               # the other bus has no rows: its ride is all 'no data'
    res = plan(p, "seat")
    assert [o["roles"] for o in res["options"]] == [["fastest"]]


def test_seat_alternative_beyond_the_time_budget_is_not_offered(make):
    fac = pd.DataFrame([dict(scope="route", key="301", hour=8, factor=5.0, n_pairs=100)])
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)), factors=fac)
    res = plan(p, "seat")
    assert by_role(res, "less_crowded") is None


# ---------------------------------------------------------------- night (women travelling at night)

def test_night_wording_makes_no_safety_claim(make):
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    res = plan(p, "night", BC)
    notes = [o["profile_note"] for o in res["options"] if "profile_note" in o]
    assert notes
    for n in notes:
        text = n.replace("This is not a safety rating.", "")
        assert "safe" not in text.lower() and "secure" not in text.lower()
        assert "fewer crowded stretches, shorter walks" in n and "busier stops" in n
    assert not FORBIDDEN.search(str(res))


def _trip(walk_min=0.0, ran=10.0, tally=(0.0, 0.0), changes=0, ac=1.0, arrive=500.0):
    return {"walk_min": walk_min, "ran": ran, "tally": tally, "changes": changes, "ac_share": ac, "arrive": arrive}


def test_night_key_prefers_fewer_crowded_shorter_walk_busier_stop():
    k = lambda **kw: Planner._profile_key("night", _trip(**kw))
    assert k(tally=(0, 0)) < k(tally=(10, 0))
    assert k(walk_min=2) < k(walk_min=12)
    assert k(ran=20) < k(ran=1)
    assert k(ran=0) > k(ran=20)                         # a stop where no bus ran is the least attractive


def test_ran_is_buses_that_ran_at_the_first_boarding_stop(make):
    p = make(STANDING_101)
    res = p.plan("Alpha Terminal", "Echo Depot", "08:00", "weekday")
    assert res["options"]
    trip = p._run([("bus", p.route_ri[101], 0, 3, p.stop_idx["1"], p.stop_idx["4"])], 480.0, "weekday")
    assert trip["ran"] > 0 and trip["walk_m"] == 0 and trip["ac_share"] == 1.0


# ---------------------------------------------------------------- elderly

def test_elderly_key_minimises_walking_and_changes_then_crowding():
    k = lambda **kw: Planner._profile_key("elderly", _trip(**kw))
    assert k(walk_min=3) < k(walk_min=12)
    assert k(changes=0) < k(changes=1)
    assert k(walk_min=5, changes=0, tally=(30, 0)) < k(walk_min=5, changes=1, tally=(0, 0))   # crowding comes last
    assert k(walk_min=5, tally=(0, 0)) < k(walk_min=5, tally=(20, 0))


def test_elderly_gain_threshold_keeps_the_fastest_when_the_gain_is_small():
    key = lambda t: Planner._profile_key("elderly", t)
    fast, alt = _trip(walk_min=10), _trip(walk_min=9)
    assert not Planner._profile_gain("elderly", alt, fast, key)
    assert Planner._profile_gain("elderly", _trip(walk_min=5), fast, key)


def test_elderly_plan_runs_and_labels_the_comfort_option(make):
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    res = plan(p, "elderly")
    assert res["profile"] == "elderly" and by_role(res, "fastest") is not None
    got = [o for o in res["options"] if "comfort" in o["roles"] or "profile_note" in o]
    assert got and all(DEVANAGARI.search(o["profile_note_hi"]) for o in got)


# ---------------------------------------------------------------- ac

def _with_mix(tmp_path, toy_gtfs_dir, con, nonac_routes, rows):
    paths = build_export(tmp_path, toy_gtfs_dir, con, rows)
    f = paths.planner_dir / "bus_mix.parquet" if hasattr(paths, "planner_dir") else paths.processed / "planner" / "bus_mix.parquet"
    mix = pd.read_parquet(f)
    for rid in nonac_routes:
        mix.loc[mix.route_id == rid, ["share_9m", "share_12m_ac", "share_12m_nonac"]] = [0.0, 0.0, 1.0]
    mix.to_parquet(f, index=False)
    return Planner.load(paths)


def test_ac_prefers_the_route_with_more_ac_buses_and_says_fares_are_higher(tmp_path, toy_gtfs_dir, con):
    p = _with_mix(tmp_path, toy_gtfs_dir, con, [101], bravo_charlie_rows((20, 25, 30), (20, 25, 30)))
    res = plan(p, "ac")
    fastest, alt = by_role(res, "fastest"), [o for o in res["options"] if "comfort" in o["roles"]][0]
    assert bus_legs(fastest)[0]["route"] == "101UP" and bus_legs(alt)[0]["route"] == "D-005UP"
    assert "AC fares are usually higher" in alt["profile_note"] and "100%" in alt["profile_note"]
    assert not re.search(r"₹|\bRs\b|\d+ rupee", alt["profile_note"])               # no invented fare numbers
    assert alt["tradeoff"].endswith("more AC buses") and "AC" in alt["profile_note_hi"]


def test_ac_keeps_the_fastest_when_it_is_already_as_ac_as_the_rest(make):
    p = make(bravo_charlie_rows((20, 25, 30), (20, 25, 30)))        # every toy route is AC
    res = plan(p, "ac")
    assert [o["roles"] for o in res["options"]] == [["fastest", "comfort"]]
    assert "AC fares are usually higher" in res["options"][0]["profile_note"]


def test_ac_with_no_ac_route_says_so(tmp_path, toy_gtfs_dir, con):
    p = _with_mix(tmp_path, toy_gtfs_dir, con, [101, 102, 201, 202, 301, 401, 501, 601, 701], bravo_charlie_rows((20, 25, 30), (20, 25, 30)))
    res = plan(p, "ac")
    assert res["options"][0]["profile_note"] == ("No route with AC buses was found for this journey. "
                                                 "AC fares are usually higher.")


# ---------------------------------------------------------------- walking-only and no-service answers keep the shape

def test_walk_only_and_no_service_answers_carry_the_profile(make):
    p = make(STANDING_101)
    res = p.plan("Charlie Chowk", "stop:7", "08:00", "weekday", profile="seat")
    assert res["profile"] == "seat" and len(res["notes_hi"]) == len(res["notes"]) and res["options"][0]["roles"] == ["fastest"]
    late = p.plan("Alpha Terminal", "Echo Depot", "03:00", "weekday", profile="night")
    assert late["profile"] == "night" and len(late["notes_hi"]) == len(late["notes"])


@pytest.mark.parametrize("profile", PROFILES)
def test_every_profile_returns_the_same_option_shape(make, profile):
    p = make(bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    base = p.plan(*BC)
    res = plan(p, profile)
    assert set(res) == set(base) and res["data_version"] == base["data_version"]
    assert len(res["options"]) <= 3 and by_role(res, "fastest") == by_role(base, "fastest") | {
        k: v for k, v in by_role(res, "fastest").items() if k in ("profile_note", "profile_note_hi", "roles", "tradeoff")}


# ---------------------------------------------------------------- API

def test_api_profile_query(tmp_path, toy_gtfs_dir, con):
    paths = build_export(tmp_path, toy_gtfs_dir, con, bravo_charlie_rows((80, 90, 100), (20, 25, 30)))
    params = {"from": "Bravo Market", "to": "Charlie Chowk", "depart": "08:00", "day": "weekday"}
    with TestClient(create_app(paths)) as c:
        j = c.get("/v1/plan", params={**params, "profile": "seat"}).json()
        assert j["profile"] == "seat" and any("profile_note" in o for o in j["options"])
        assert c.get("/v1/plan", params=params).json()["profile"] is None
        assert c.get("/v1/plan", params={**params, "profile": "vip"}).status_code == 422
        assert c.get("/v1/plan", params={**params, "profile": ""}).status_code == 422


# ---------------------------------------------------------------- Hindi server strings

PLAN_NOTES = [
    "Several places are called 'Alpha Terminal'; using the one with most bus routes.",
    "Using 'Alpha Terminal' for 'alpha'.",
    "These places are within walking distance; no bus needed.",
    "No scheduled service at 03:00 near Alpha Terminal. Buses near Alpha Terminal run about 05:10 to 23:40.",
    "No scheduled service at 03:00 near Alpha Terminal.",
    "No bus journey with up to 3 buses was found at 08:00; try another time.",
    "No live frequency data for route 101UP at 08:00; the wait is estimated from the timetable.",
    "Waits are estimated from the timetable; live frequency data is not loaded.",
]


@pytest.mark.parametrize("note", PLAN_NOTES)
def test_every_plan_note_has_a_hindi_twin_that_keeps_names_and_times(note):
    hi = note_hi(note)
    assert has_template(note) and DEVANAGARI.search(hi) and hi != note
    for token in re.findall(r"'([^']+)'|(\d\d:\d\d)|\b(\d+[A-Z]+)\b", note):
        for t in token:
            if t:
                assert t in hi, (t, hi)


def test_plan_notes_hi_is_parallel_and_translated(make):
    p = make(STANDING_101)
    res = p.plan("alpha", "Echo Depot", "08:00", "weekday")
    assert len(res["notes_hi"]) == len(res["notes"]) and res["notes"]
    assert all(has_template(n) for n in res["notes"]) and all(DEVANAGARI.search(n) for n in res["notes_hi"])


def test_unknown_sentence_falls_back_to_english_not_to_nothing():
    assert note_hi("A brand new sentence.") == "A brand new sentence." and not has_template("A brand new sentence.")
    assert notes_hi(["a", "b"]) == ["a", "b"]


@pytest.mark.parametrize("level,ev", [("no_data", "none"), ("seats", "firm"), ("seats", "rough"),
                                      ("standing", "rough"), ("crowded", "firm")])
@pytest.mark.parametrize("live", [True, False])
def test_how_sure_hi_has_every_branch(level, ev, live):
    from src.live.service import _how_sure
    stretch = {"from": "Okhla", "to": "Badarpur", "minutes": 7}
    en, hi = _how_sure(level, ev, stretch, live), how_sure_hi(level, ev, stretch, live)
    assert DEVANAGARI.search(hi) and not re.search(r"[A-Za-z]{4,}", hi.replace("Okhla", "").replace("Badarpur", ""))
    assert ("Okhla" in en) == ("Okhla" in hi)                          # the strongest-stretch sentence appears in both
    assert ("not this bus" in en) == ("इसी बस की नहीं" in hi)
