"""Replay of recorded GPS: tiny SQLite fixture, no raw data. The replay is always labelled and never leaks plates."""
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.live.feed import LiveCache, LiveFeedError
from src.live.replay import Replay, day_file, midnight_ist
from tests.test_live_stops import NOW, Clock, at, paths  # noqa: F401  (paths is a module fixture)

WEEKDAY, WEEKEND = "2026-10-22", "2026-10-11"
SCHEMA = ("CREATE TABLE vehicle_feed (vehicle_id text, lat text, lng text, speed real, route_id real, trip_id text, "
          "timestamp text, date date, time text)")
T0 = 8 * 3600 + 30 * 60            # 08:30:00 requested time of day


def make_db(path: Path, date: str, rows):
    con = sqlite3.connect(path)
    con.execute(SCHEMA)
    base = int(midnight_ist(date))
    con.executemany("INSERT INTO vehicle_feed VALUES (?,?,?,?,?,?,?,?,?)",
                    [(pl, str(la), str(lo), 99.0, rid, "t", str(base + t), date, "08:00:00")
                     for pl, la, lo, rid, t in rows])
    con.commit()
    con.close()


def moving_bus(plate, seq0, route=101):
    """Reports every 30 s over 3 minutes, moving a quarter stretch each time, newest at T0."""
    out = []
    for k in range(7):
        u = seq0 - 0.25 * (6 - k)                      # newest report exactly at stop seq0
        out.append((plate, 28.6 + 0.01349 * (u - 1), 77.2, float(route), T0 - 30 * (6 - k)))
    return out


@pytest.fixture
def day_dir(tmp_path):
    rows = moving_bus("DL1PCSECRET1", 3)
    rows += [("DL1PCSECRET1",) + r[1:] for r in rows[-2:]]            # duplicate polls
    rows += [("DL1PCOLD", *at(2, 0.5), 101.0, T0 - 200)]              # last seen 200 s ago: not live
    rows += [("DL1PCNULL", *at(2, 0.5), None, T0 - 5)]                # no route
    rows += [("DL1PCBAD", "0.0", "0.0", 101.0, T0 - 5)]               # nonsense position
    rows += [("DL1PCLATER", *at(2, 0.5), 101.0, T0 + 60)]             # after the requested time
    make_db(day_file(tmp_path, WEEKDAY), WEEKDAY, rows)
    make_db(day_file(tmp_path, WEEKEND), WEEKEND, moving_bus("DL1PCWKND", 2))
    return tmp_path


def test_newest_report_per_vehicle_within_a_minute_and_quirks(day_dir):
    r = Replay(day_dir)
    v = r.view("weekday", T0, midnight_ist(WEEKDAY) + T0)
    assert v.date == WEEKDAY
    last = v.latest().buses
    assert len(last) == 1                                              # old, route-less, bad, future: all out
    (b,) = last.values()
    assert b.route_id == 101 and b.ts == midnight_ist(WEEKDAY) + T0     # duplicates collapsed to the newest report
    assert (b.lat, b.lon) == pytest.approx(at(3, 1.0))
    h = v.history()
    assert len(h) == 5 and [s.fetched_at for s in h] == sorted(s.fetched_at for s in h)
    assert list(h[0].buses.values())[0].ts < b.ts


def test_weekend_uses_the_weekend_file_and_dates_are_configurable(day_dir, tmp_path):
    r = Replay(day_dir)
    assert r.date_for("weekend") == WEEKEND and r.available("weekend")
    wk = r.view("weekend", T0, midnight_ist(WEEKEND) + T0)
    assert wk.date == WEEKEND and len(wk.latest().buses) == 1
    other = Replay(day_dir, {"weekday": WEEKEND})
    assert other.view("weekday", T0, 0.0).date == WEEKEND
    assert Replay(tmp_path / "nowhere").view("weekday", T0, 0.0) is None


def test_timestamps_are_moved_onto_the_callers_clock(day_dir):
    r = Replay(day_dir)
    v = r.view("weekday", T0, NOW)
    (b,) = v.latest().buses.values()
    assert b.ts == NOW and v.latest().fetched_at == NOW


def test_plates_never_appear_and_hash_is_salted_per_process(day_dir):
    a, b = Replay(day_dir), Replay(day_dir)
    va, vb = a.view("weekday", T0, 0.0), b.view("weekday", T0, 0.0)
    ka, kb = next(iter(va.latest().buses)), next(iter(vb.latest().buses))
    assert ka != kb and "SECRET" not in ka + repr(va) + repr(a) + repr(va.latest().buses)


def test_database_is_opened_read_only_and_not_modified(day_dir):
    path = day_file(day_dir, WEEKDAY)
    before = (path.read_bytes(), sorted(p.name for p in day_dir.iterdir()))
    Replay(day_dir).view("weekday", T0, 0.0)
    assert (path.read_bytes(), sorted(p.name for p in day_dir.iterdir())) == before


def test_lookup_is_cached_and_fast(day_dir):
    import time
    r = Replay(day_dir)
    r.view("weekday", T0, 0.0)
    t = time.perf_counter()
    for k in range(50):
        r.view("weekday", T0 + k % 3, 0.0)
    assert time.perf_counter() - t < 1.0


def test_speed_column_is_not_selected():
    src = Path(__file__).parent.parent / "src" / "live" / "replay.py"
    sql = [ln for ln in src.read_text().splitlines() if "SELECT" in ln]
    assert sql and all("speed" not in ln for ln in sql)


# ---------------------------------------------------------------- API

def api(paths, replay, source, feed_error=True, tmp=None):
    clk = Clock()
    app = create_app(paths)

    def boom():
        raise LiveFeedError("HTTPError", 401)
    app.state.live = LiveCache(boom, now=clk)
    app.state.replay = replay
    return app, clk


@pytest.fixture
def toy_replay(day_dir):
    return Replay(day_dir)


def test_api_auto_falls_back_to_replay_when_live_is_401(paths, toy_replay, monkeypatch):
    monkeypatch.setenv("LIVE_SOURCE", "auto")
    app, _ = api(paths, toy_replay, "auto")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"] == {"status": "replay", "feed_age_s": None} and j["replay_date"] == WEEKDAY
    live = [r for r in j["rows"] if r["source"] == "live"]
    assert live and all(r["eta"]["lo_min"] >= 1 for r in live)
    assert any(n.startswith("Replay:") and WEEKDAY in n for n in j["notes"])
    assert not any("Live positions" in n for n in j["notes"])
    assert "SECRET" not in json.dumps(j)


def test_api_replay_honours_a_typed_time_and_day(paths, toy_replay, monkeypatch):
    monkeypatch.setenv("LIVE_SOURCE", "replay")
    app, _ = api(paths, toy_replay, "replay")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next", params={"at": "08:30", "day": "weekday"}).json()
        assert j["live"]["status"] == "replay" and any(r["source"] == "live" for r in j["rows"])
        e = c.get("/v1/stops/4/next", params={"at": "03:00", "day": "weekday"}).json()   # no recorded buses then
    assert e["live"]["status"] == "offline" and "replay_date" not in e
    assert all(r["source"] == "timetable" for r in e["rows"])


def test_api_otd_mode_never_replays(paths, toy_replay, monkeypatch):
    monkeypatch.setenv("LIVE_SOURCE", "otd")
    app, _ = api(paths, toy_replay, "otd")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"]["status"] == "offline" and "replay_date" not in j


def test_api_auto_prefers_a_working_live_feed(paths, toy_replay, monkeypatch):
    from tests.test_live_stops import Feed, bus
    monkeypatch.setenv("LIVE_SOURCE", "auto")
    clk = Clock()
    app = create_app(paths)
    app.state.live = LiveCache(Feed([[bus(3, 0.5)]], clk), now=clk)
    app.state.replay = toy_replay
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"]["status"] == "live" and "replay_date" not in j


def test_api_replay_without_files_degrades_to_timetable(paths, tmp_path, monkeypatch):
    monkeypatch.setenv("LIVE_SOURCE", "auto")
    app, _ = api(paths, Replay(tmp_path / "missing"), "auto")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert j["live"]["status"] == "offline" and all(r["source"] == "timetable" for r in j["rows"])


# ---------------------------------------------------------------- nothing leaves the laptop

def test_replay_data_never_enters_bundles_or_the_static_build():
    from deploy.package_bundle import ALLOWED, audit
    root = Path(__file__).parent.parent
    assert not [a for a in ALLOWED if "gps/days" in a or a.endswith(".db") or "bus_movements" in a]
    for f in ("deploy/package_bundle.py", "deploy/build_static.py", "deploy/Dockerfile"):
        text = (root / f).read_text()
        assert "bus_movements" not in text and "src.live.replay" not in text and "data/raw" not in text, f
    gi = (root / ".gitignore").read_text()
    assert "data/raw" in gi


def test_bundle_audit_rejects_a_recorded_day_file(tmp_path):
    from deploy.package_bundle import audit
    (tmp_path / "bus_movements_2026_10_22.db").write_bytes(b"x")
    assert audit(tmp_path)


def test_replay_example_fixture_matches_the_live_shape_plus_the_date(paths, toy_replay, monkeypatch):
    from tests.test_live_stops import EXAMPLE
    ex = json.loads((Path(__file__).parent / "fixtures" / "stop_next_replay_example.json").read_text())
    assert set(ex) == set(EXAMPLE) | {"replay_date"} and ex["live"]["status"] == "replay"
    monkeypatch.setenv("LIVE_SOURCE", "replay")
    app, _ = api(paths, toy_replay, "replay")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert set(j) == set(ex) and set(j["live"]) == set(ex["live"]) and set(j["rows"][0]) == set(ex["rows"][0])


def test_stop_screen_labels_replay_and_never_calls_it_live():
    js = (Path(__file__).parent.parent / "frontend" / "stop.js").read_text()
    assert 'status === "replay"' in js and "Replay: real buses recorded on" in js
    assert "रीप्ले: ${dt} को रिकॉर्ड की गई असली बसें" in js
    assert 'isReplay(S.data) ? tx("replayGroup") : tx("liveNow")' in js


def test_replay_notes_have_hindi_twins(paths, toy_replay, monkeypatch):
    from src.routing.hindi import has_template
    monkeypatch.setenv("LIVE_SOURCE", "replay")
    app, _ = api(paths, toy_replay, "replay")
    with TestClient(app) as c:
        j = c.get("/v1/stops/4/next").json()
    assert any(n.startswith("Replay:") for n in j["notes"])
    assert all(has_template(n) for n in j["notes"]) and len(j["notes_hi"]) == len(j["notes"])
    assert any(n.startswith("रीप्ले:") for n in j["notes_hi"])
