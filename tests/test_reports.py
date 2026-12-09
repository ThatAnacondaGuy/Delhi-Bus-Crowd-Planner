"""One-tap rider crowd reports: validation, rate limits, privacy, summary, and that the model never sees them."""
import sqlite3
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from src.api import reports
from src.api.main import create_app
from src.api.reports import IST, ReportStore
from tests.test_api import toy  # noqa: F401  (session fixture: a toy pipeline run)

T0 = datetime(2026, 12, 9, 18, 0, tzinfo=IST).timestamp()
GOOD = {"stop_id": "4", "route": "101UP", "level": "packed"}


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(toy, tmp_path):  # noqa: F811
    clock = Clock()
    with TestClient(create_app(toy), client=("10.9.0.2", 5000)) as c:      # the socket peer is a private-network proxy
        c.app.state.reports = ReportStore(tmp_path / "local" / "reports.sqlite", now=clock)
        yield c, clock, tmp_path / "local" / "reports.sqlite"


def post(c, body=GOOD, ip="8.8.0.1"):
    return c.post("/v1/reports", json=body, headers={"x-forwarded-for": ip})


def test_post_stores_and_summary_counts_by_level(env):
    c, clock, _ = env
    r = post(c)
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True and j["count_today"] == 1
    assert "not in the model" in j["label"] and "restarts" in j["note"]
    assert post(c, {**GOOD, "level": "seats"}, ip="8.8.0.2").json()["count_today"] == 2
    assert post(c, {**GOOD, "level": "packed"}, ip="8.8.0.3").json()["count_today"] == 3
    s = c.get("/v1/reports/summary", params={"stop_id": "4", "route": "101UP"}).json()
    assert s["count"] == 3 and s["by_level"] == {"seats": 1, "standing": 0, "packed": 2}
    assert s["last_at"].startswith("2026-12-09T18:00:00") and s["scope"] == "today"
    assert "Rider reports (not in the model)" == s["label"]


def test_summary_is_empty_for_nothing_and_route_is_optional_and_case_free(env):
    c, clock, _ = env
    s = c.get("/v1/reports/summary", params={"stop_id": "4"}).json()
    assert s["count"] == 0 and s["by_level"] == {"seats": 0, "standing": 0, "packed": 0} and s["last_at"] is None
    post(c)
    assert c.get("/v1/reports/summary", params={"stop_id": "4"}).json()["count"] == 1
    assert c.get("/v1/reports/summary", params={"stop_id": "4", "route": "101up"}).json()["count"] == 1
    assert c.get("/v1/reports/summary", params={"stop_id": "4", "route": "999"}).json()["count"] == 0
    assert c.get("/v1/reports/summary", params={"stop_id": "3", "route": "101UP"}).json()["count"] == 0


def test_summary_covers_today_only(env):
    c, clock, _ = env
    post(c)
    clock.t += 86400
    assert c.get("/v1/reports/summary", params={"stop_id": "4", "route": "101UP"}).json()["count"] == 0
    assert post(c).json()["count_today"] == 1


def test_route_is_stored_in_the_planners_spelling(env):
    c, _, db = env
    assert post(c, {**GOOD, "route": "101up"}).status_code == 200
    assert sqlite3.connect(db).execute("SELECT route FROM reports").fetchall() == [("101UP",)]


@pytest.mark.parametrize("body,code", [
    ({"stop_id": "4", "route": "101UP", "level": "full"}, 422),
    ({"stop_id": "4", "route": "101UP"}, 422),
    ({"stop_id": "4", "level": "packed"}, 422),
    ({"stop_id": "", "route": "101UP", "level": "packed"}, 422),
    ({"stop_id": "4; DROP TABLE reports", "route": "101UP", "level": "packed"}, 422),
    ({"stop_id": "4", "route": "1" * 81, "level": "packed"}, 422),
    ({"stop_id": "4", "route": "101UP", "level": "packed", "note": "hi"}, 422),
    ({"stop_id": "4", "route": "<b>", "level": "packed"}, 422),
    ({"stop_id": "nope", "route": "101UP", "level": "packed"}, 404),       # no such stop
    ({"stop_id": "4", "route": "999ZZ", "level": "packed"}, 404),          # route does not call there
])
def test_input_is_validated(env, body, code):
    c, _, _ = env
    assert post(c, body).status_code == code
    assert c.get("/v1/reports/summary", params={"stop_id": "4"}).json()["count"] == 0


def test_not_json_and_wrong_methods(env):
    c, _, _ = env
    assert c.post("/v1/reports", content="level=packed").status_code == 422
    assert c.get("/v1/reports").status_code == 405
    assert c.post("/v1/reports/summary", json={}).status_code == 405
    assert c.get("/v1/reports/summary").status_code == 422


def test_the_same_client_cannot_repeat_a_report_for_ten_minutes(env):
    c, clock, _ = env
    assert post(c).status_code == 200
    r = post(c)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0 and "already" in r.json()["detail"]
    assert post(c, ip="8.8.0.9").status_code == 200                    # another client is unaffected
    clock.t += reports.SAME_BUS_GAP_S + 1
    assert post(c).status_code == 200
    assert c.get("/v1/reports/summary", params={"stop_id": "4"}).json()["count"] == 3


def test_a_client_is_limited_per_hour_across_stops(env, monkeypatch):
    c, clock, _ = env
    monkeypatch.setattr(reports, "PER_CLIENT_PER_HOUR", 2)
    assert post(c, {**GOOD, "route": "101UP"}).status_code == 200
    assert post(c, {**GOOD, "stop_id": "3"}).status_code == 200
    r = post(c, {**GOOD, "stop_id": "2"})
    assert r.status_code == 429 and "Too many" in r.json()["detail"]
    clock.t += 3601
    assert post(c, {**GOOD, "stop_id": "2"}).status_code == 200


def test_daily_cap_bounds_the_file(env, monkeypatch):
    c, _, _ = env
    monkeypatch.setattr(reports, "DAILY_CAP", 2)
    assert post(c, ip="1.1.1.1").status_code == 200
    assert post(c, ip="1.1.1.2").status_code == 200
    r = post(c, ip="1.1.1.3")
    assert r.status_code == 429 and "tomorrow" in r.json()["detail"]


def test_the_address_is_never_stored_and_hashes_differ_by_day(env):
    c, clock, db = env
    post(c, ip="93.184.216.77")
    clock.t += 86400
    post(c, ip="93.184.216.77")
    con = sqlite3.connect(db)
    raw = db.read_bytes()
    assert b"93.184.216.77" not in raw and b"93.184.216" not in raw
    cols = [r[1] for r in con.execute("PRAGMA table_info(reports)")]
    assert cols == ["id", "ts", "day", "stop_id", "route", "level", "client"]
    hashes = [r[0] for r in con.execute("SELECT client FROM reports ORDER BY id")]
    assert len(hashes) == 2 and hashes[0] != hashes[1] and all(len(h) == 24 for h in hashes)


def test_hashes_use_a_persisted_random_key(tmp_path):
    a = ReportStore(tmp_path / "x" / "r.sqlite")
    b = ReportStore(tmp_path / "x" / "r.sqlite")            # reopened: same key, so limits survive a restart
    d = ReportStore(tmp_path / "y" / "r.sqlite")
    assert a.client_hash("1.2.3.4", "2026-12-09") == b.client_hash("1.2.3.4", "2026-12-09")
    assert a.client_hash("1.2.3.4", "2026-12-09") != d.client_hash("1.2.3.4", "2026-12-09")


def test_the_proxy_added_address_is_the_client_and_left_entries_cannot_override_it(env):
    c, _, _ = env
    spoof = {"x-forwarded-for": "1.2.3.4, 9.9.9.9, 10.9.0.7"}      # 10.9.0.7: an internal hop, skipped
    assert c.post("/v1/reports", json=GOOD, headers=spoof).status_code == 200
    again = {"x-forwarded-for": "5.6.7.8, 9.9.9.9"}
    assert c.post("/v1/reports", json=GOOD, headers=again).status_code == 429


def _peer(toy, host):  # noqa: F811
    return TestClient(create_app(toy), client=(host, 5000))


@pytest.mark.parametrize("peer", ["127.0.0.1", "8.8.4.4", "testclient"])
def test_forwarded_header_is_ignored_unless_the_peer_is_a_private_proxy(toy, tmp_path, peer):  # noqa: F811
    with _peer(toy, peer) as c:
        c.app.state.reports = ReportStore(tmp_path / "local" / "reports.sqlite", now=Clock())
        assert post(c, ip="8.8.0.1").status_code == 200
        # rotating the header buys nothing: still the same device, so the same-bus gap applies
        assert post(c, ip="8.8.0.2").status_code == 429


def test_trust_override(toy, tmp_path, monkeypatch):  # noqa: F811
    with _peer(toy, "127.0.0.1") as c:
        c.app.state.reports = ReportStore(tmp_path / "local" / "reports.sqlite", now=Clock())
        monkeypatch.setenv("REPORTS_TRUST_XFF", "1")
        assert post(c, ip="8.8.0.1").status_code == 200
        assert post(c, ip="8.8.0.2").status_code == 200
        monkeypatch.setenv("REPORTS_TRUST_XFF", "0")
        assert post(c, ip="8.8.0.3").status_code == 200       # keyed on the peer now
        assert post(c, ip="8.8.0.4").status_code == 429


REAL_ROUTES = ["985_DOWN", "CBD2(+)UP", "D-1101(+)UP", "NS-12(NS)UP", "A" * 60,
               "ANDHERIA BAGH MORE / CHHATARPUR METRO STATION  UP", "RL-77.1"]


@pytest.mark.parametrize("name", REAL_ROUTES)
def test_real_route_short_names_pass_validation(env, name):
    c, _, _ = env
    # unknown to the toy planner: a 404 from the planner check, not a 422 from the pattern
    assert post(c, {**GOOD, "route": name}).status_code == 404
    assert c.get("/v1/reports/summary", params={"stop_id": "4", "route": name}).status_code == 200


@pytest.mark.parametrize("name", ["<b>", "a;b", "x'y", "a" * 81, "", "a\nb", "a%b"])
def test_route_names_with_odd_characters_are_rejected(env, name):
    c, _, _ = env
    assert post(c, {**GOOD, "route": name}).status_code == 422


def test_reports_never_reach_the_model_or_the_crowding_answers(env):
    c, _, db = env
    before = (c.get("/v1/crowding", params={"route_id": 101, "day": "weekday", "window": "08:00"}).json(),
              c.get("/v1/stops/4/next", params={"at": "08:30", "day": "weekday"}).json()["rows"])
    for i, lv in enumerate(("packed", "packed", "packed", "seats")):
        post(c, {**GOOD, "level": lv}, ip=f"8.8.1.{i}")
    after = (c.get("/v1/crowding", params={"route_id": 101, "day": "weekday", "window": "08:00"}).json(),
             c.get("/v1/stops/4/next", params={"at": "08:30", "day": "weekday"}).json()["rows"])
    assert before == after
    assert not any("report" in k for k in c.get("/v1/health").json())


def test_unwritable_location_is_a_503_not_a_crash(toy, tmp_path):  # noqa: F811
    blocked = tmp_path / "file"
    blocked.write_text("x")
    with TestClient(create_app(toy)) as c:
        c.app.state.s.processed = blocked / "processed"       # DATA_DIR/../local would sit under a plain file
        r = post(c)
        assert r.status_code == 503 and "not available" in r.json()["detail"]
        assert c.get("/v1/reports/summary", params={"stop_id": "4"}).status_code == 503


def test_default_location_is_beside_the_data_dir_in_local(toy):  # noqa: F811
    with TestClient(create_app(toy)) as c:
        assert post(c).status_code == 200
        db = c.app.state.s.processed.parent / "local" / "reports.sqlite"
        assert db.is_file()
        assert c.app.state.reports.path == db


def test_sqlite_files_are_git_ignored_and_never_bundled():
    from deploy import package_bundle
    from tests.test_bundle import REPO
    assert "*.sqlite" in (REPO / ".gitignore").read_text()
    assert not any(n.endswith(".sqlite") for n in package_bundle.ALLOWED)
