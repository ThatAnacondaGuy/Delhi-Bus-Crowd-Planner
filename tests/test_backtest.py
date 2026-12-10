"""Arrival accuracy check on a synthetic recorded day (toy network: 101UP, stops 1..5, 5 minutes a stretch)."""
import hashlib
import json

import numpy as np
import pytest

from src.live import backtest as bt
from src.live.replay import day_file, midnight_ist
from tests.test_live_replay import WEEKDAY, make_db
from tests.test_live_stops import LAT, paths, planner  # noqa: F401  (module fixtures)

T = 8 * 3600 + 30 * 60            # 08:30 prediction time, seconds after midnight
T_MIN = 510


def track(plate, u_at_t, until, since=-150, route=101.0, speed=1 / 300, skip=()):
    """Reports every 30 s from T+since to T+until, moving `speed` stretches a second; u = stretches from stop 1."""
    out = []
    for k in range(since, until + 1, 30):
        if k in skip:
            continue
        u = u_at_t + k * speed
        out.append((plate, 28.6 + 0.01349 * u, 77.2, route, T + k))
    return out


def pair(planner):  # noqa: F811
    ri, s = planner.route_ri[101], planner.stop_idx["4"]
    return [(ri, next(pos for r, pos in planner.stop_routes["weekday"][s] if r == ri))]


def day(tmp_path, rows):
    make_db(day_file(tmp_path, WEEKDAY), WEEKDAY, rows)
    return tmp_path


# ---------------------------------------------------------------- crossing

TS = np.arange(0, 600, 30.0)
AL = np.arange(0, 600, 30.0) * 2.0              # 2 m a second


def test_crossing_interpolates_between_two_reports():
    st, secs = bt.crossing(TS, AL, 60.0, 701.0)            # 701 m is reached 350.5 s in: 290.5 s after t0
    assert st == "arrived" and secs == pytest.approx(290.5)


def test_crossing_gap_and_no_show_and_a_new_trip():
    ts, al = np.array([0, 30, 60, 500, 530.0]), np.array([0, 60, 120, 1000, 1060.0])
    assert bt.crossing(ts, al, 30.0, 500.0)[0] == "not_timed"             # 440 s between the two reports around it
    assert bt.crossing(TS, AL, 60.0, 5000.0)[0] == "no_show"              # never got there
    assert bt.crossing(TS, AL, 60.0, 701.0, wait_s=100.0)[0] == "no_show"  # not within the wait
    restart = np.array([0, 30, 60, 90, 120.0]), np.array([0, 600, 1200, 50, 100.0])
    assert bt.crossing(*restart, 60.0, 1500.0)[0] == "no_show"            # a new trip began first
    assert bt.crossing(TS, AL, 0.0, -5.0)[0] == "no_show"                 # already past at t0


# ---------------------------------------------------------------- rows

def test_rows_are_time_ordered_without_duplicate_polls():
    r = bt.make_rows([20, 10, 10, 30], [1, 1, 1, 2], [101] * 4, [28.6] * 4, [77.2] * 4)
    assert list(r.ts) == [10, 20, 30] and list(r.veh) == [1, 1, 2]
    assert not hasattr(r, "plate")


def test_load_rows_reads_the_day_read_only_and_keeps_no_plate(tmp_path):
    rows = track("DL1PCSECRET", 1.5, 600) + [("DL1PCOTHER", 28.6, 77.2, 999.0, T), ("DL1PCBAD", 0.0, 0.0, 101.0, T)]
    d = day(tmp_path, rows)
    f = day_file(d, WEEKDAY)
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    r = bt.load_rows(f, [101], midnight_ist(WEEKDAY))
    assert len(r) == len(track("x", 1.5, 600)) and set(r.route) == {101}      # other routes and bad positions out
    assert len(set(r.veh)) == 1
    assert hashlib.sha256(f.read_bytes()).hexdigest() == before
    assert not list(d.glob("*-wal")) and not list(d.glob("*-shm")) and not list(d.glob("*-journal"))


def test_snapshots_use_the_replays_newest_report_rule(tmp_path):
    d = day(tmp_path, track("A", 1.5, 0) + track("B", 1.0, -100, since=-150))
    r = bt.load_rows(day_file(d, WEEKDAY), [101], midnight_ist(WEEKDAY))
    snaps = bt.snapshots(r, midnight_ist(WEEKDAY) + T)
    assert len(snaps) == 5 and [s.fetched_at for s in snaps] == sorted(s.fetched_at for s in snaps)
    assert len(snaps[-1].buses) == 1                                   # B's newest report is older than 60 s
    assert len(snaps[0].buses) == 2


# ---------------------------------------------------------------- the whole check on the toy day

def test_predicted_and_actual_arrival_agree_and_a_vanished_bus_is_a_no_show(tmp_path, planner):  # noqa: F811
    rows = track("A", 1.5, 900)                         # reaches stop 4 (u = 3) 450 s after T: 7.5 minutes
    rows += track("B", 1.0, 0)                          # 10 minutes out, then no more reports
    d = day(tmp_path, rows)
    r = bt.load_rows(day_file(d, WEEKDAY), [101], midnight_ist(WEEKDAY))
    out, n = bt.run_day(planner, r, WEEKDAY, "weekday", pair(planner), [T_MIN])
    assert sorted(o.status for o in out) == ["arrived", "no_show"] and n["unmatched"] == 0
    a = next(o for o in out if o.status == "arrived")
    assert a.eta_min == pytest.approx(7.5, abs=0.2) and a.actual_min == pytest.approx(7.5, abs=0.2)
    assert (a.lo, a.hi) == (5, 10) and bt.inside(a)
    s = bt.summarize(out)
    assert s["overall"]["shown"] == 2 and s["overall"]["no_show_rate"] == 0.5
    assert s["overall"]["inside_shown_range_share"] == 1.0 and s["overall"]["median_abs_error_min"] < 0.3
    assert [g["timed"] for g in s["by_horizon"]] == [1, 0, 0]


def test_a_late_bus_is_outside_a_narrow_range_and_a_gap_is_not_timed(tmp_path, planner):  # noqa: F811
    rows = track("A", 1.5, 1500, speed=1 / 450)         # slower than the clock: arrives 11.25 min after T, not 7.5
    d = day(tmp_path, rows)
    r = bt.load_rows(day_file(d, WEEKDAY), [101], midnight_ist(WEEKDAY))
    (o,), _ = bt.run_day(planner, r, WEEKDAY, "weekday", pair(planner), [T_MIN])
    assert o.status == "arrived" and o.actual_min == pytest.approx(11.25, abs=0.2) and not bt.inside(o)
    g = bt.summarize_group([o])
    assert g["share_later_than_range"] == 1.0 and g["median_error_min"] == pytest.approx(3.75, abs=0.3)
    skip = tuple(range(300, 700, 30))                   # silent while it crosses the stop
    rows = track("A", 1.5, 900, skip=skip)
    d2 = tmp_path / "two"
    d2.mkdir()
    r2 = bt.load_rows(day_file(day(d2, rows), WEEKDAY), [101], midnight_ist(WEEKDAY))
    (o2,), _ = bt.run_day(planner, r2, WEEKDAY, "weekday", pair(planner), [T_MIN])
    assert o2.status == "not_timed" and bt.summarize_group([o2])["timed"] == 0


# ---------------------------------------------------------------- summary and output

def test_horizons_inside_rule_and_suggested_widths():
    assert [bt.horizon_of(x) for x in (0.0, 7.9, 8.0, 14.9, 15.0, 29.9)] == [
        "under 8 min", "under 8 min", "8 to 15 min", "8 to 15 min", "15 to 30 min", "15 to 30 min"]
    o = bt.Outcome("weekday", 6.0, 4, 8, "arrived", 8.4)
    assert bt.inside(o)                                              # 8.4 rounds to 8, a shown minute
    assert not bt.inside(bt.Outcome("weekday", 6.0, 4, 8, "arrived", 8.6))
    outs = [bt.Outcome("weekday", 5.0, 3, 7, "arrived", 5.0 + e) for e in (0.5, 1.0, 1.5, 2.0, 2.4, 3.0, -1.0, -2.0)]
    g = bt.summarize(outs)["by_horizon"]
    assert g[0]["timed"] == 8 and g[1]["timed"] == 0 and g[1]["inside_shown_range_share"] is None
    w = bt.suggested_half_widths(g)
    assert w[0] == pytest.approx(np.ceil(g[0]["p80_abs_error_min"] * 2) / 2) and w[1] is None


def test_run_writes_an_aggregate_only_report_and_leaves_the_day_alone(tmp_path, planner, monkeypatch):  # noqa: F811
    rows = track("DL1PCSECRET1", 1.5, 900) + track("DL1PCSECRET2", 1.0, 0)
    d = day(tmp_path, rows)
    f = day_file(d, WEEKDAY)
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setattr(bt, "sample_pairs", lambda *a, **k: pair(planner))
    monkeypatch.setattr(bt, "FROM_MIN", T_MIN)
    monkeypatch.setattr(bt, "TO_MIN", T_MIN)
    out = tmp_path / "arrival_accuracy.json"
    doc = bt.run(planner, [WEEKDAY], d, 1, 15, 7, out)
    text = out.read_text()
    assert json.loads(text) == doc and "SECRET" not in text and "DL1" not in text
    assert hashlib.sha256(f.read_bytes()).hexdigest() == before
    assert doc["recorded_days"] == [{"date": WEEKDAY, "day_type": "weekday"}]
    assert doc["overall"]["shown"] == 2 and len(doc["by_horizon"]) == 3
    assert set(doc["shown_half_widths_min"]) == {"under 8 min", "8 to 15 min", "15 to 30 min"}
    assert any("same October days" in c for c in doc["caveats"])
    with pytest.raises(FileNotFoundError):
        bt.run(planner, ["2026-01-01"], d, 1, 15, 7, None)


def test_sample_is_seeded_and_leaves_out_ring_and_last_stop_calls(planner):  # noqa: F811
    a = bt.sample_pairs(planner, "weekday", 2, 7, min_routes=1)
    assert a == bt.sample_pairs(planner, "weekday", 2, 7, min_routes=1) and a
    assert all(not planner.r_ring[ri] and pos < len(planner.r_stops[ri]) - 1 for ri, pos in a)


def test_day_type_of_a_date():
    assert bt.day_type_of("2026-10-22") == "weekday" and bt.day_type_of("2026-10-11") == "weekend"
    assert bt.day_type_of("2026-10-04") == "weekend"


# ---------------------------------------------------------------- the committed result and the shown ranges

REAL = bt.DEFAULT_OUT


@pytest.mark.skipif(not REAL.is_file(), reason="arrival_accuracy.json not produced")
def test_the_committed_result_matches_the_ranges_the_app_shows():
    from src.live.arrivals import BAND_HALF_WIDTH
    doc = json.loads(REAL.read_text())
    shown = {"under 8 min": BAND_HALF_WIDTH[0][1], "8 to 15 min": BAND_HALF_WIDTH[1][1],
             "15 to 30 min": BAND_HALF_WIDTH[2][1]}
    assert doc["shown_half_widths_min"] == shown                                  # the check was run on these ranges
    for g in doc["by_horizon"]:
        assert g["timed"] > 1000
        assert shown[g["band"]] >= g["p80_abs_error_min"], g["band"]              # ranges cover the measured 80th percentile
        assert g["inside_shown_range_share"] >= 0.75
    assert doc["overall"]["inside_shown_range_share"] >= 0.78
    assert "DL1" not in REAL.read_text() and "vehicle" not in REAL.read_text().lower()


@pytest.mark.skipif(not REAL.is_file(), reason="arrival_accuracy.json not produced")
def test_the_technical_note_quotes_the_measured_numbers():
    from src.pipeline import render
    from tests.test_docs import NOTE
    doc = json.loads(REAL.read_text())
    n = render.arrival_numbers(doc)
    text = NOTE.read_text(encoding="utf-8")
    assert "### 6.8 Live arrival ranges against recorded buses" in text
    assert f"{n['arr_timed']:,} arrivals were timed" in text
    assert f"{n['arr_inside']:.0%} came inside the range" in text
    assert f"{n['arr_hw_lt8']:.1f} minutes either side under 8 minutes out" in text
