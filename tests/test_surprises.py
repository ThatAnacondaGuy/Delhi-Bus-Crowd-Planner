"""Surprising findings: the verdict rules, and the rain / festival / nearby-place comparisons on made-up data."""
import json
import re
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.pipeline import findings, surprises as sp
from src.pipeline.paths import Paths

FORBIDDEN = re.compile(r"κ|kappa|mcraptor|pareto|sigmoid|\bscore\b|\bcaused?\b|because of|due to", re.I)


# ---------------------------------------------------------------- the rules

@pytest.mark.parametrize("est,lo,hi,days,want", [
    (-0.10, -0.15, -0.05, 6, "clear"),
    (-0.10, -0.15, -0.05, 4, "weak"),              # too few rainy days to call it clear
    (-0.03, -0.05, -0.01, 8, "weak"),              # reliable but small
    (-0.08, -0.20, 0.05, 8, "weak"),               # big but uncertain
    (0.01, -0.03, 0.04, 8, "no effect")])
def test_hour_verdict(est, lo, hi, days, want):
    assert sp.hour_verdict(est, lo, hi, days) == want


def test_day_verdict_needs_every_day_outside_the_range_and_a_big_gap():
    base = [100, 102, 98, 101, 99]
    assert sp.day_verdict([50, 55], base)[0] == "clear"
    assert sp.day_verdict([50, 99], base)[0] == "weak"               # one festival day sits inside the range
    v, d = sp.day_verdict([101, 100], base)
    assert v == "no effect" and abs(d) < 0.05
    v, d = sp.day_verdict([200, 210], base)
    assert v == "clear" and d > 1.0                                  # a rise is reported as a rise


@pytest.mark.parametrize("gap,lo,hi,want", [(3.0, 2.0, 4.0, "clear"), (1.0, 0.4, 1.6, "weak"), (3.0, -1.0, 7.0, "weak"),
                                            (-2.5, -3.0, -2.0, "clear"), (0.2, -0.4, 0.8, "no effect")])
def test_gap_verdict(gap, lo, hi, want):
    assert sp.gap_verdict(gap, lo, hi) == want


# ---------------------------------------------------------------- rain and festival days

def toy_hours(rain_factor=0.8, rainy_days=(6, 7, 8, 9, 10), festival=(2,), festival_factor=0.5, holes=()):
    """Every day of Oct 2026, hours 0-23. Weekday riders 100 per hour, weekend 60; rain on `rainy_days` at hours
    10-12 (5 mm) scales riders by `rain_factor`; festival days scale all hours."""
    rows, wx = [], []
    for d in range(1, 32):
        day = date(2026, 10, d)
        for h in range(24):
            r = 100.0 if day.weekday() < 5 else 60.0
            rain = d in rainy_days and 10 <= h <= 12
            if rain:
                r *= rain_factor
            if d in festival:
                r *= festival_factor
            rows.append({"date": day, "hour": h, "riders": int(r * 10), "buses": 50})
            wx.append({"date": day, "hour": h, "precip": 5.0 if rain else 0.0})
    return sp.hour_table(pd.DataFrame(rows), pd.DataFrame(wx))


def test_rain_hours_clear_when_riders_drop_on_enough_days():
    got = {r["id"]: r for r in sp.rain_hours(toy_hours(rain_factor=0.7, rainy_days=(7, 8, 9, 12, 13)))}
    r = got["rain_riders"]
    assert r["sample"]["rainy_days"] == 5 and r["sample"]["rainy_hours"] == 15
    assert r["estimate_pct"] == pytest.approx(-30.0, abs=0.5) and r["result"] == "clear"
    assert got["rain_rpb"]["estimate_pct"] == pytest.approx(-30.0, abs=0.5)        # buses unchanged in the toy
    assert not FORBIDDEN.search(r["text"]) and "5 days" in r["text"]


def test_rain_hours_few_days_is_at_most_weak_and_no_change_is_no_effect():
    assert sp.rain_hours(toy_hours(rain_factor=0.7, rainy_days=(6, 7)))[0]["result"] == "weak"
    assert sp.rain_hours(toy_hours(rain_factor=1.0, rainy_days=(7, 8, 9, 12, 13)))[0]["result"] == "no effect"
    assert sp.rain_hours(toy_hours(rainy_days=())) == []                           # no rain, nothing to say


def test_festival_days_use_the_calendar_dates_and_ordinary_dry_weekdays():
    got = {r["id"]: r for r in sp.whole_days(toy_hours(festival=(2, 20), festival_factor=0.5))}
    f = got["festival_riders"]
    assert f["sample"]["days_listed"] == ["2026-10-02", "2026-10-20"]
    assert f["estimate_pct"] == pytest.approx(-50.0, abs=0.5) and f["result"] == "clear"
    assert "Gandhi Jayanti" in f["text"] and "Dussehra" in f["text"]
    assert got["festival_rpb"]["estimate_pct"] == pytest.approx(-50.0, abs=0.5)


def test_a_hole_in_the_data_keeps_a_day_out_of_the_comparison():
    hh = toy_hours(festival=(2, 20))
    # 6 Oct 09:15-11:00 is a data hole in config.EXCLUDED_WINDOWS: that day is not an ordinary day
    g = sp._day_table(hh, sp.DAY_HOURS)
    assert bool(g.loc[date(2026, 10, 6), "hole"]) and not bool(g.loc[date(2026, 10, 7), "hole"])
    f = {r["id"]: r for r in sp.whole_days(hh)}["festival_riders"]
    assert f["sample"]["ordinary_days"] <= 15


# ---------------------------------------------------------------- nearby places

def toy_crowd(n_pairs=60, near_share=0.30, far_share=0.10, seed=0):
    rng = np.random.default_rng(seed)
    rows, stretches = [], {}
    cats = list(("metro", "rail", "college", "hospital", "market", "office", "school"))
    for i in range(n_pairs):
        key = f"S{i}>S{i + 1}"
        near = i % 2 == 0
        if near:
            stretches[key] = [0, 0, 0, 2, 0, 0, 0]
        for w in (480, 510, 540, 1020, 1050, 1080, 720):                           # 720 is midday: not a peak window
            share = near_share if near else far_share
            for _ in range(10):
                rows.append({"from_stop_id": f"S{i}", "to_stop_id": f"S{i + 1}", "window_start_min": w,
                             "level": "crowded" if rng.random() < share else "standing"})
    return pd.DataFrame(rows), {"categories": cats, "stretches": stretches}, {f"S{i}" for i in range(n_pairs + 2)}


def test_nearby_places_finds_a_real_gap_and_ignores_midday_and_outside_stops():
    crowd, ctx, inside = toy_crowd()
    got = {r["id"]: r for r in sp.nearby_places(crowd, ctx, inside)}
    h = got["near_hospital"]
    assert h["estimate_pp"] > 10 and h["result"] == "clear" and h["sample"]["stretches_with"] == 30
    assert h["sample"]["stretch_windows_with"] == 30 * 6 * 10                       # six peak windows, midday dropped
    assert "near_metro" not in got                                                   # no stretch has one: not compared
    assert not FORBIDDEN.search(h["text"]) and "not a cause" in h["caveat"]
    only_some = {s for s in inside if int(s[1:]) < 30}
    small = sp.nearby_places(crowd, ctx, only_some)
    assert small[0]["sample"]["stretches_with"] + small[0]["sample"]["stretches_without"] == 29                   # a stop outside the boundary drops its stretch


def test_nearby_places_equal_shares_is_no_effect_and_a_negative_gap_says_so():
    crowd, ctx, inside = toy_crowd(near_share=0.2, far_share=0.2, seed=3)
    assert {r["id"]: r for r in sp.nearby_places(crowd, ctx, inside)}["near_hospital"]["result"] == "no effect"
    crowd, ctx, inside = toy_crowd(near_share=0.05, far_share=0.35, seed=4)
    r = {x["id"]: x for x in sp.nearby_places(crowd, ctx, inside)}["near_hospital"]
    assert r["estimate_pp"] < 0 and "fewer crowded, not more" in r["text"]


# ---------------------------------------------------------------- stage

def test_weather_loader_and_a_missing_input_is_a_note_not_a_crash(tmp_path):
    f = tmp_path / "w.json"
    f.write_text(json.dumps({"hourly": {"time": ["2026-10-01T00:00", "2026-10-01T01:00"], "precipitation": [0.0, 2.5]}}))
    w = sp.load_weather(f)
    assert list(w["hour"]) == [0, 1] and list(w["precip"]) == [0.0, 2.5] and w["date"].iloc[0] == date(2026, 10, 1)
    paths = Paths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path)
    out = sp.compute(paths, weather_path=tmp_path / "nope.json")
    assert out["results"] == [] and len(out["notes"]) == 2 and out["counts"] == {"clear": 0, "weak": 0, "no effect": 0}


def test_numbers_for_the_templates_and_merge_keeps_the_rest_of_findings(tmp_path):
    block = {"counts": {"clear": 1, "weak": 1, "no effect": 0}, "results": [
        {"id": "rain_riders", "result": "weak", "estimate_pct": -5.3, "ci_low_pct": -8.0, "ci_high_pct": 4.0,
         "sample": {"rainy_hours": 21, "rainy_days": 4, "dry_hours": 300}},
        {"id": "festival_riders", "result": "clear", "estimate_pct": -50.9, "ci_low_pct": None,
         "sample": {"days": 2, "ordinary_days": 11}},
        {"id": "near_hospital", "result": "no effect", "estimate_pp": 0.2, "ci_low_pp": -0.4, "ci_high_pp": 0.8,
         "sample": {"stretches_with": 50, "stretches_without": 60}}]}
    n = findings.surprise_numbers(block)
    assert n["sp_rain_riders"] == -5.3 and n["sp_rain_riders_lo"] == -8.0 and n["sp_rain_riders_hi"] == 4.0
    assert n["sp_rain_riders_n_a"] == 21 and n["sp_rain_riders_days"] == 4 and n["sp_rain_riders_result"] == "weak"
    assert n["sp_festival_riders"] == -50.9 and "sp_festival_riders_lo" not in n and n["sp_festival_riders_n_b"] == 11
    assert n["sp_near_hospital"] == 0.2 and n["sp_near_hospital_n_a"] == 50 and n["sp_near_hospital_result"] == "no effect"
    assert n["sp_total"] == 3 and findings.surprise_numbers(None) == {}
    paths = Paths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path)
    (tmp_path / "findings.json").write_text(json.dumps({"title": "keep me", "grid": {"a": 1}}))
    sp.merge_into_findings(paths, block)
    doc = json.loads((tmp_path / "findings.json").read_text())
    assert doc["title"] == "keep me" and doc["grid"] == {"a": 1} and doc["surprises"] == block
    assert findings.surprises_block(paths, tmp_path) == block                        # nothing to recompute: keep what is saved


def test_context_numbers():
    c = {"pois_in_delhi": {"metro": 2, "school": 3}, "stretches_with_any": 5, "stretches_checked": 9, "radius_m": 400}
    assert findings.context_numbers(c) == {"osm_stretches_any": 5, "osm_stretches_checked": 9, "osm_radius_m": 400,
                                           "osm_pois_total": 5, "osm_metro": 2, "osm_school": 3}
    assert findings.context_numbers(None) == {}


# ---------------------------------------------------------------- the findings view

from pathlib import Path as _Path

_FRONT = _Path(__file__).resolve().parents[1] / "frontend"


def test_findings_card_is_hidden_until_data_and_shows_words_as_text():
    html = (_FRONT / "operator.html").read_text(encoding="utf-8")
    js = (_FRONT / "operator.js").read_text(encoding="utf-8")
    css = (_FRONT / "operator.css").read_text(encoding="utf-8")
    assert re.search(r'id="sp-card"[^>]*\bhidden\b', html) and 'id="sp-list"' in html
    assert "/v1/findings" in js and "loadSurprises" in js and "innerHTML" not in js
    for word in ("Clear difference", "Weak hint", "No effect found"):
        assert word in js
    assert "sp-item--clear" in css and "sp-item--weak" in css and "sp-item--no-effect" in css
    # the verdict never borrows a crowding colour: no teal / amber / crimson class names in the card's rules
    assert not re.search(r"\.sp-[a-z-]+\s*\{[^}]*(crowded|standing|seats)", css)
    assert not FORBIDDEN.search(html + js + css)
