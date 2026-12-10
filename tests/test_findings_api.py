"""GET /v1/findings on the toy API app."""
import json

from tests.test_api import client, toy  # noqa: F401  (fixtures)

DOC = {"title": "t", "labels": ["Modelled 2020 1 km grid, not a stop catchment."], "credit": "WorldPop",
       "grid": {"ranked_cells": 3}, "how_right_are_we": [], "template_numbers": {"wp_ranked_cells": 3}}


def test_findings_served_without_the_template_block(client):
    f = client.app.state.s.processed / "findings.json"
    f.write_text(json.dumps(DOC))
    r = client.get("/v1/findings")
    assert r.status_code == 200
    body = r.json()
    assert body["data_version"] == client.app.state.s.version
    assert body["grid"] == {"ranked_cells": 3} and "template_numbers" not in body


def test_findings_picks_up_a_rebuilt_file_and_503s_when_missing(client):
    f = client.app.state.s.processed / "findings.json"
    f.write_text(json.dumps({**DOC, "title": "second"}))
    import os
    os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 5))
    assert client.get("/v1/findings").json()["title"] == "second"
    f.unlink()
    r = client.get("/v1/findings")
    assert r.status_code == 503 and "findings" in r.json()["detail"]


def test_findings_is_get_only(client):
    assert client.post("/v1/findings").status_code == 405


def test_findings_serves_the_surprises_and_the_context_summary(client):
    sur = {"title": "s", "rules": "r", "credit": ["Open-Meteo", "OpenStreetMap"], "counts": {"clear": 0, "weak": 1, "no effect": 0},
           "notes": [], "results": [{"id": "rain_riders", "result": "weak", "text": "t", "sample": {"rainy_hours": 21}}]}
    f = client.app.state.s.processed / "findings.json"
    f.write_text(json.dumps({**DOC, "title": "third", "surprises": sur, "context": {"stretches_with_any": 2}}))
    import os
    os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 10))
    body = client.get("/v1/findings").json()
    assert body["surprises"]["results"][0]["result"] == "weak" and body["context"] == {"stretches_with_any": 2}
