"""Arrival bands, the At-my-stop answer and its API on the toy network (101UP runs Alpha..Echo, 5 min a stretch)."""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.live.arrivals import ArrivalEngine, band
from src.live.crowd import CrowdTable
from src.live.feed import LiveCache, LiveFeedError
from src.live.service import IST, StopService
from src.live.stopindex import StopIndex, route_base
from src.routing.planner import Planner
from tests.pbfixture import message
from tests.test_planner import build_export, crowd

NOW = datetime(2026, 12, 9, 8, 30, tzinfo=IST).timestamp()          # a Wednesday, 08:30 IST
EXAMPLE = json.loads((Path(__file__).parent / "fixtures" / "stop_next_example.json").read_text())
LAT = {i: 28.6 + 0.01349 * (i - 1) for i in range(1, 6)}             # toy stops 1..5 on lon 77.2


def at(seq: int, f: float) -> tuple[float, float]:
    """A point a fraction f along the stretch ending at stop `seq` of 101UP."""
    return LAT[seq - 1] + f * (LAT[seq] - LAT[seq - 1]), 77.2


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


class Feed:
    """A scripted fetcher: each call returns the next frame (a list of (route, lat, lon, ts, plate))."""

    def __init__(self, frames, clk):
        self.frames, self.clk, self.n = frames, clk, 0

    def __call__(self):
        frame = self.frames[min(self.n, len(self.frames) - 1)]
        self.n += 1
        return message([(r, la, lo, int(ts), p) for r, la, lo, ts, p in frame], header_ts=int(self.clk.t))


@pytest.fixture(scope="module")
def paths(tmp_path_factory):
    from src.pipeline.db import connect
    toy_gtfs_dir = Path(__file__).parent / "fixtures" / "toy_gtfs"
    tmp = tmp_path_factory.mktemp("stops")
    con = connect()
    rows = [r for s in (1, 2, 3, 4) for r in crowd(101, s, 40, 45, 50, tickets=20)]
    rows += crowd(301, 2, 20, 25, 30, tickets=0)                      # no ticket seen: masked
    rows += crowd(501, 1, 20, 25, 30, tickets=3)                      # a few tickets: rough at best
    p = build_export(tmp, toy_gtfs_dir, con, rows)
    con.close()
    sc = pd.read_parquet(p.processed / "stretch_crowding.parquet")
    sc["level"], sc["evidence"] = "standing", "many_tickets"
    sc.to_parquet(p.processed / "stretch_crowding.parquet", index=False)
    return p


@pytest.fixture(scope="module")
def planner(paths):
    return Planner.load(paths)


def make_service(paths, planner, frames, clk=None):
    clk = clk or Clock()
    cache = LiveCache(Feed(frames, clk), now=clk)
    return StopService(planner, paths.planner_dir, paths.processed, cache), cache, clk


def bus(seq, f, age=0, plate="DL1PC0001", route=101):
    la, lo = at(seq, f)
    return (route, la, lo, NOW - age, plate)


def arrivals(svc, route_id, stop_id):
    p = svc.p
    ri, s = p.route_ri[route_id], p.stop_idx[stop_id]
    pos = next(pos for r, pos in p.stop_routes["weekday"][s] if r == ri)
    return svc.engine.arrivals(svc.cache, ri, pos, svc.cache.now(), 8 * 60 + 30)


# ---------------------------------------------------------------- bands

@pytest.mark.parametrize("eta,expected", [(0.0, (1, 2)), (0.4, (1, 3)), (5.0, (3, 7)), (10.0, (6, 15)),
                                          (25.0, (19, 32)), (45.0, (29, 62))])
def test_band(eta, expected):
    assert band(eta) == expected


# ---------------------------------------------------------------- engine

def test_eta_from_position_and_run_times(paths, planner):
    svc, cache, _ = make_service(paths, planner, [[bus(3, 0.5)]])
    cache.refresh()
    got, skip = arrivals(svc, 101, "4")                      # half a stretch + one stretch = 7.5 min
    assert len(got) == 1 and got[0].eta_min == pytest.approx(7.5, abs=0.2)
    assert (got[0].lo, got[0].hi) == (5, 10)


def test_age_of_the_report_is_taken_off(paths, planner):
    svc, cache, _ = make_service(paths, planner, [[bus(3, 0.5, age=60)]])
    cache.refresh()
    (a,), _ = arrivals(svc, 101, "4")
    assert a.eta_min == pytest.approx(6.5, abs=0.2) and a.age_s == pytest.approx(60)


def test_old_reports_are_not_used(paths, planner):
    svc, cache, _ = make_service(paths, planner, [[bus(3, 0.5, age=400)]])
    cache.refresh()
    assert arrivals(svc, 101, "4")[0] == []


def test_a_bus_that_has_passed_the_stop_is_not_listed(paths, planner):
    svc, cache, _ = make_service(paths, planner, [[bus(5, 0.5)]])
    cache.refresh()
    got, skip = arrivals(svc, 101, "4")
    assert got == [] and skip.passed == 1


def test_a_bus_off_its_route_line_is_not_placed(paths, planner):
    la, lo = at(3, 0.5)
    svc, cache, _ = make_service(paths, planner, [[(101, la, lo + 0.003, NOW, "P")]])      # about 300 m east
    cache.refresh()
    got, skip = arrivals(svc, 101, "4")
    assert got == [] and skip.off_route == 1


def moving_frames(clk, steps, per_step):
    """The same bus every 30 s, advancing `per_step` of a stretch each time; ts follows the clock."""
    out = []
    for i in range(steps):
        la, lo = at(3, 0.2 + per_step * i)
        out.append([(101, la, lo, NOW + 30 * i, "DL1PC0009")])
    return out


def run(svc, cache, clk, steps):
    for i in range(steps):
        clk.t = NOW + 30 * i
        cache.refresh(force=True)


def test_a_moving_bus_passes_the_forward_check(paths, planner):
    clk = Clock()
    svc, cache, _ = make_service(paths, planner, moving_frames(clk, 3, 0.1), clk)
    run(svc, cache, clk, 3)
    got, skip = arrivals(svc, 101, "4")
    assert len(got) == 1 and skip.stationary == 0


def test_a_parked_bus_is_left_out(paths, planner):
    clk = Clock()
    svc, cache, _ = make_service(paths, planner, moving_frames(clk, 3, 0.0), clk)
    run(svc, cache, clk, 3)
    got, skip = arrivals(svc, 101, "4")
    assert got == [] and skip.stationary == 1


def test_a_bus_going_backwards_is_left_out(paths, planner):
    clk = Clock()
    svc, cache, _ = make_service(paths, planner, moving_frames(clk, 3, -0.05), clk)
    run(svc, cache, clk, 3)
    assert arrivals(svc, 101, "4")[0] == []


def test_short_history_gives_the_bus_the_benefit_of_the_doubt(paths, planner):
    svc, cache, _ = make_service(paths, planner, [[bus(3, 0.5)]])
    cache.refresh()
    cache.refresh(force=True)                                  # two snapshots, same instant: no span to judge
    assert len(arrivals(svc, 101, "4")[0]) == 1


def test_bus_waiting_at_the_first_stop_has_no_minutes_unless_it_has_moved(paths, planner):
    la = LAT[1] + 0.0004                                       # about 45 m from Alpha Terminal
    svc, cache, _ = make_service(paths, planner, [[(101, la, 77.2, NOW, "P")]])
    cache.refresh()
    got, skip = arrivals(svc, 101, "4")
    assert got == [] and skip.at_start == 1
    clk = Clock()
    frames = [[(101, LAT[1] + 0.0004 + 0.0004 * i, 77.2, NOW + 30 * i, "P2")] for i in range(3)]
    svc2, cache2, _ = make_service(paths, planner, frames, clk)
    run(svc2, cache2, clk, 3)
    assert len(arrivals(svc2, 101, "4")[0]) == 1               # left the stand: 90 m in a minute


def test_ring_route_run_time_wraps_the_lap(planner):
    eng = ArrivalEngine(planner)
    ri = planner.route_ri[401]
    n, segs = len(planner.r_stops[ri]), planner.r_segs[ri]
    assert planner.r_ring[ri] and len(segs) == 2 * n - 1
    ahead = eng.run_minutes(ri, 2, 0.0, 3, 8 * 60)              # bus on the stretch ending at position 1; stop at 3
    assert ahead == pytest.approx((segs[1] + segs[2] + segs[3]) / 60.0)
    wrapped = eng.run_minutes(ri, 4, 0.0, 1, 8 * 60)            # stop at 1 is behind the bus: next time round
    assert wrapped == pytest.approx(sum(segs[3:n + 1]) / 60.0)


# ---------------------------------------------------------------- stop groups and search

def test_route_base():
    assert route_base("543ADOWN") == "543" and route_base("101UP") == "101" and route_base("D-005UP") == "D-005"


def test_groups_sides_near_and_search(planner):
    ix = StopIndex(planner)
    got = ix.near(28.62698, 77.2002, limit=2)
    assert got[0]["name"].startswith("Charlie Chowk") and got[0]["distance_m"] <= 25
    sides = got[0]["sides"]
    assert {s["stop_id"] for s in sides} >= {"3"} and all(s["towards"] and s["routes"] for s in sides)
    assert len(sides[0]["towards"]) <= 2
    assert ix.near(10.0, 10.0) == []                           # nothing within 2 km
    found = ix.search("bravo")
    assert found[0]["name"] == "Bravo Market" and found[0]["distance_m"] is None
    assert ix.search("charli chowk")[0]["name"].startswith("Charlie Chowk")       # one letter off
    assert ix.search("zzzzqq") == [] and ix.search("") == []
    assert len({g["group_id"] for g in ix.search("a", limit=20)}) == len(ix.search("a", limit=20))


# ---------------------------------------------------------------- honesty mask

def test_masked_cells_show_no_data_and_firm_needs_tickets(paths, planner):
    ct = CrowdTable(planner, paths.processed / "stretch_crowding.parquet")
    p = planner
    h = ct.headline(p.route_ri[101], 0, 8 * 60 + 30, "weekday")
    assert (h["level"], h["evidence"]) == ("standing", "firm")
    h = ct.headline(p.route_ri[301], 0, 8 * 60 + 30, "weekday")             # 0 tickets
    assert (h["level"], h["evidence"]) == ("no_data", "none")
    h = ct.headline(p.route_ri[501], 0, 8 * 60 + 30, "weekday")             # 3 tickets: rough, not firm
    assert h["evidence"] in ("rough", "none") and h["evidence"] != "firm"


# ---------------------------------------------------------------- the API

def client_with(paths, frames, clk=None):
    clk = clk or Clock()
    app = create_app(paths)
    app.state.live = LiveCache(Feed(frames, clk), now=clk)
    app.state.replay = None
    return TestClient(app), app, clk


def keys(d):
    return set(d)


def test_api_near_search_shapes(paths):
    c, _, _ = client_with(paths, [[]])
    with c:
        j = c.get("/v1/stops/near", params={"lat": 28.6135, "lon": 77.2}).json()
        assert keys(j) == {"data_version", "stops"} and j["stops"][0]["name"] == "Bravo Market"
        st = j["stops"][0]
        assert keys(st) == {"group_id", "name", "lat", "lon", "distance_m", "sides"}
        assert keys(st["sides"][0]) == {"stop_id", "towards", "routes"}
        s = c.get("/v1/stops/search", params={"q": "echo"}).json()
        assert s["stops"][0]["name"] == "Echo Depot" and s["stops"][0]["distance_m"] is None
        assert c.get("/v1/stops/near", params={"lat": 95, "lon": 77}).status_code == 422
        assert c.get("/v1/stops/near", params={"lat": 28.6, "lon": 77.2, "junk": 1}).status_code == 422
        assert c.get("/v1/stops/search", params={"q": ""}).status_code == 422


def test_api_next_matches_the_example_contract(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/4/next").json()
    assert keys(j) == keys(EXAMPLE)
    assert keys(j["stop"]) == keys(EXAMPLE["stop"]) and keys(j["live"]) == keys(EXAMPLE["live"])
    live = [r for r in j["rows"] if r["source"] == "live"]
    tt = [r for r in j["rows"] if r["source"] == "timetable"]
    assert live and tt or live
    for r in j["rows"]:
        assert keys(r) == keys(EXAMPLE["rows"][0])
        assert r["level"] in ("seats", "standing", "crowded", "no_data") and r["evidence"] in ("firm", "rough", "none")
        assert (r["eta"] is None) == (r["source"] == "timetable") and (r["time"] is None) == (r["source"] == "live")
    assert keys(live[0]["eta"]) == {"lo_min", "hi_min"}


def test_api_live_row_and_timetable_rows(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"]["status"] == "live" and j["live"]["feed_age_s"] == 0
    r = next(r for r in j["rows"] if r["route"] == "101UP")
    assert r["source"] == "live" and (r["eta"]["lo_min"], r["eta"]["hi_min"]) == (5, 10)
    assert r["level"] == "standing" and r["evidence"] == "firm" and r["towards"] == "Echo Depot"
    assert r["route_id"] == 101 and r["next_stops"] == ["Echo Depot"]
    assert j["data_version"] and j["stop"]["name"] == "Delta Metro" and j["stop"]["stop_id"] == "4"
    assert set(j["stop"]["towards"]) == {"Echo Depot", "Alpha Terminal"}
    assert any("Delhi Open Transit Data" in n for n in j["notes"])
    assert any("not how full" in n for n in j["notes"])
    assert j["generated_at"].startswith("2026-12-09T08:30:00") and j["generated_at"].endswith("+05:30")


def test_api_timetable_when_the_feed_is_off(paths):
    def boom():
        raise LiveFeedError("HTTPError", 401)

    app = create_app(paths)
    clk = Clock()
    app.state.live = LiveCache(boom, now=clk)
    app.state.replay = None
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"] == {"status": "offline", "feed_age_s": None}
    assert j["rows"] and all(r["source"] == "timetable" and r["time"] and r["eta"] is None for r in j["rows"])
    assert [r["time"] for r in j["rows"]] == sorted(r["time"] for r in j["rows"])
    assert any("timetable times only" in n for n in j["notes"])
    assert any("in 10 scheduled weekday trips" in n or "not seen running" in n for n in j["notes"])


def test_api_typed_time_far_from_now_is_timetable_only(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/4/next", params={"at": "17:30", "day": "weekday"}).json()
        k = c.get("/v1/stops/4/next", params={"at": "08:32", "day": "weekday"}).json()
    assert all(r["source"] == "timetable" for r in j["rows"]) and j["rows"][0]["time"] >= "17:30"
    assert any("live buses are shown only" in n for n in j["notes"])
    assert any(r["source"] == "live" for r in k["rows"])                      # within 5 minutes of now: still live
    assert j["live"]["status"] == "live"                                      # the feed's own state is reported


def test_api_weekend_day_is_accepted_and_live_is_off_for_it(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/4/next", params={"day": "weekend"}).json()
    assert all(r["source"] == "timetable" for r in j["rows"])


def test_api_route_filter_is_a_prefix_on_the_route_name(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/3/next", params={"route": "101"}).json()
        none = c.get("/v1/stops/3/next", params={"route": "999"}).json()
    assert j["rows"] and {r["route"] for r in j["rows"]} == {"101UP", "101DOWN"}
    assert none["rows"] == [] and any("No bus route matches" in n for n in none["notes"])


def test_api_night_note_and_late_timetable(paths):
    c, _, _ = client_with(paths, [[]])
    with c:
        j = c.get("/v1/stops/4/next", params={"at": "21:30", "day": "weekday"}).json()
    assert any("at night" in n for n in j["notes"])


def test_api_errors(paths):
    c, _, _ = client_with(paths, [[]])
    with c:
        assert c.get("/v1/stops/no-such-stop/next").status_code == 404
        assert c.get("/v1/stops/4/next", params={"at": "25:99"}).status_code == 422
        assert c.get("/v1/stops/4/next", params={"day": "friday"}).status_code == 422
        assert c.get("/v1/stops/4/next", params={"extra": "x"}).status_code == 422
        assert c.get("/v1/stops/bad%20id/next").status_code in (404, 422)


def test_api_never_returns_plates_keys_or_coordinates_of_buses(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5, plate="DL1PC4242"), bus(2, 0.5, plate="DL51GC9999")]])
    with c:
        blobs = [c.get("/v1/stops/4/next").text, c.get("/v1/stops/3/next").text,
                 c.get("/v1/stops/near", params={"lat": 28.6135, "lon": 77.2}).text]
    text = " ".join(blobs)
    assert "DL1PC4242" not in text and "DL51GC9999" not in text
    import re
    assert not re.search(r"\bDL\d{1,2}[A-Z]{1,3}\d{3,4}\b", text)
    assert '"age_s"' not in text and '"plate"' not in text and '"vehicle"' not in text


def test_api_sends_one_upstream_fetch_for_many_visitors(paths):
    c, app, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        for _ in range(6):
            c.get("/v1/stops/4/next")
            c.get("/v1/stops/3/next")
    assert app.state.live._fetch.n == 1


# ---------------------------------------------------------------- honesty of the words and the bands

def test_rough_guess_text_does_not_claim_a_reason_it_cannot_know():
    from src.live.service import _how_sure
    for level in ("seats", "standing", "crowded"):
        text = _how_sure(level, "rough", None, live=False)
        assert text.startswith("Rough guess") and "only a few tickets" not in text
    assert _how_sure("standing", "firm", None, live=False).startswith("Seen often in tickets")


def test_bands_are_at_least_as_wide_as_the_backtest_and_far_buses_are_not_timed():
    from src.live.arrivals import MAX_ETA_MIN
    for eta, err in ((5.0, 2.2), (11.0, 4.5), (20.0, 6.5)):
        lo, hi = band(eta)
        assert eta - lo >= err - 1 and hi - eta >= err - 1, (eta, lo, hi)
    assert MAX_ETA_MIN <= 30.0


# ---------------------------------------------------------------- Hindi twins of the server strings

def _all_have_hindi(j):
    import re
    from src.routing.hindi import has_template
    dev = re.compile(r"[ऀ-ॿ]")
    assert len(j["notes_hi"]) == len(j["notes"]) and all(has_template(n) for n in j["notes"]), j["notes"]
    assert all(dev.search(n) for n in j["notes_hi"])
    for r in j["rows"]:
        assert dev.search(r["how_sure_hi"]) and r["how_sure_hi"] != r["how_sure"]


def test_api_next_has_hindi_how_sure_and_notes_for_live_and_timetable(paths):
    c, _, _ = client_with(paths, [[bus(3, 0.5)]])
    with c:
        j = c.get("/v1/stops/4/next").json()
        k = c.get("/v1/stops/4/next", params={"at": "17:30", "day": "weekday"}).json()
        n = c.get("/v1/stops/4/next", params={"at": "21:30", "day": "weekday"}).json()
        none = c.get("/v1/stops/3/next", params={"route": "999"}).json()
    for x in (j, k, n, none):
        _all_have_hindi(x)
    assert any("इसी बस की नहीं" in r["how_sure_hi"] for r in j["rows"] if r["source"] == "live")


def test_api_next_hindi_notes_when_the_feed_is_off(paths):
    def boom():
        raise LiveFeedError("HTTPError", 401)

    app = create_app(paths)
    app.state.live = LiveCache(boom, now=Clock())
    app.state.replay = None
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    _all_have_hindi(j)
    assert any("लाइव फ़ीड अभी उपलब्ध नहीं" in n for n in j["notes_hi"])
