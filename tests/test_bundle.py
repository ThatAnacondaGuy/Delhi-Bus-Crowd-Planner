"""Hugging Face Space bundle: aggregates only, no ticket-level or vehicle-level data, API starts from it alone."""
import json
import re
import shutil
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest
import yaml
from fastapi.testclient import TestClient

from deploy import package_bundle
from src.api.main import create_app
from src.pipeline.config import PLANNER_TABLES
from tests.test_api import toy  # noqa: F401  (session fixture: a toy pipeline run)

FORBIDDEN_COLUMNS = {"vehicle", "vehicle_number", "vehicle_id", "registration", "ticket_id", "ts"}
REPO = Path(__file__).resolve().parents[1]
SOURCE_ONLY = ["work.duckdb", "resolved_tickets.parquet", "segment_crowding.parquet", "canonical_route_stops.parquet",
               "route_segment_shapes.pkl", "devi_vehicles.parquet", "tickets_resolved.parquet", "in.txt"]


@pytest.fixture(scope="module")
def processed(toy, tmp_path_factory):  # noqa: F811
    """The toy run's output folder plus the ticket-level and work files a real run leaves beside the aggregates."""
    src = tmp_path_factory.mktemp("src") / "processed"
    shutil.copytree(toy.processed, src)
    for name in SOURCE_ONLY:
        (src / name).write_bytes(b"ticket-level, must never be copied")
    (src / "findings.json").write_text(json.dumps({"headline": {"wp_residents": 1}, "template_numbers": {"a": 1},
                                                   "cells": [{"cell_id": "r1c1", "residents": 10}]}))
    (src / "findings_cells.csv").write_text(
        "cell_id,lat,lon,residents,edge,stops_800m,routes,scheduled_trips,ran_trips,residents_per_scheduled_trip,"
        "residents_per_ran_trip,fallback_share,status,nearest_stop\n"
        "r1c1,28.6,77.2,6000.0,False,5.0,6.0,200.0,60.0,30.0,100.0,0.1,ranked,Alpha\n")
    (src / "evidence_report.json").write_text("{}")
    for d in ("replay", "gps_replay"):
        (src / d).mkdir()
        (src / d / "2026-10-03.parquet").write_bytes(b"recorded vehicle positions")
    (src / "gps_work").mkdir()
    (src / "gps_work" / "2026-10-03_trips.parquet").write_bytes(b"vehicle-level")
    (src / "planner" / "devi_vehicles.parquet").write_bytes(b"vehicle-level")
    return src


@pytest.fixture(scope="module")
def bundle(processed, tmp_path_factory):
    out = tmp_path_factory.mktemp("bundle")
    package_bundle.build(out, processed)
    return out


def files(root: Path):
    return sorted(p for p in root.rglob("*") if p.is_file())


def columns(path: Path) -> set[str]:
    """Column names of a parquet or CSV file, or every key of a JSON / GeoJSON file, lower-cased."""
    if path.suffix == ".parquet":
        return {n.lower() for n in pq.read_schema(path).names}
    if path.suffix == ".csv":
        return {c.lower() for c in pd.read_csv(path, nrows=0).columns}
    if path.suffix in (".json", ".geojson"):
        keys: set[str] = set()

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    keys.add(str(k).lower())
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(json.loads(path.read_text()))
        return keys
    return set()


def test_bundle_has_no_ticket_or_vehicle_columns(bundle):
    seen = 0
    for p in files(bundle):
        bad = columns(p) & FORBIDDEN_COLUMNS
        assert not bad, f"{p.relative_to(bundle)} has forbidden columns {sorted(bad)}"
        seen += p.suffix in (".parquet", ".csv", ".json", ".geojson")
    assert seen >= 12


def test_bundle_files_are_on_the_allow_list(bundle, processed):
    allowed = package_bundle.ALLOWED
    got = {p.relative_to(bundle).as_posix() for p in files(bundle)}
    assert got <= allowed, sorted(got - allowed)
    assert {f"planner/{t}.parquet" for t in PLANNER_TABLES} <= got
    assert "stretch_crowding.parquet" in got and "manifest.json" in got
    assert "findings.json" in got and "findings_cells.csv" in got
    assert "arrival_accuracy.json" not in package_bundle.ALLOWED and "reports.sqlite" not in package_bundle.ALLOWED
    for name in SOURCE_ONLY + ["gps_work", "replay", "gps_replay", "evidence_report.json", "planner/devi_vehicles.parquet"]:
        assert not (bundle / name).exists(), name
    assert not list(bundle.rglob("*.duckdb")) and not list(bundle.rglob("*.pkl"))
    assert not any(re.search(r"ticket|vehicle|devi", p.name, re.I) for p in files(bundle))


def test_total_size_under_500_mb(bundle):
    assert sum(p.stat().st_size for p in files(bundle)) < 500 * 1024 * 1024


def test_manifest_in_bundle_has_no_local_paths(bundle):
    text = (bundle / "manifest.json").read_text()
    m = json.loads(text)
    assert m["run_id"] and "hash_cache" not in m
    assert "/Users/" not in text and "work.duckdb" not in text
    assert all(v["outputs"] == [] for v in m["stages"].values())


def test_audit_catches_a_forbidden_column_and_a_stray_file(bundle, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(bundle, bad)
    assert package_bundle.audit(bad) == []
    pd.DataFrame({"route_id": [1], "Vehicle_Number": ["DL1"]}).to_parquet(bad / "operator_trips.parquet")
    (bad / "work.duckdb").write_bytes(b"x")
    problems = " ".join(package_bundle.audit(bad))
    assert "Vehicle_Number" in problems and "work.duckdb" in problems


def test_build_refuses_to_publish_a_forbidden_column(processed, tmp_path):
    src = tmp_path / "processed"
    shutil.copytree(processed, src)
    pd.DataFrame({"route_id": [1], "ticket_id": [7]}).to_parquet(src / "operator_trips.parquet")
    with pytest.raises(ValueError, match="ticket_id"):
        package_bundle.build(tmp_path / "out", src)


def test_build_refuses_a_non_empty_out_dir_and_leaves_it_untouched(processed, tmp_path):
    out = tmp_path / "existing"
    out.mkdir()
    keep = out / "notes.txt"
    keep.write_text("not mine")
    with pytest.raises(ValueError, match="not empty"):
        package_bundle.build(out, processed)
    assert keep.read_text() == "not mine" and files(out) == [keep]


def test_failed_audit_removes_only_what_it_created(processed, tmp_path):
    src = tmp_path / "processed"
    shutil.copytree(processed, src)
    pd.DataFrame({"route_id": [1], "ticket_id": [7]}).to_parquet(src / "operator_trips.parquet")
    fresh = tmp_path / "fresh"
    with pytest.raises(ValueError, match="ticket_id"):
        package_bundle.build(fresh, src)
    assert not fresh.exists()
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="ticket_id"):
        package_bundle.build(empty, src)
    assert empty.is_dir() and not list(empty.iterdir())


def test_api_starts_from_the_bundle_alone(bundle, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(bundle))
    with TestClient(create_app()) as c:
        r = c.get("/v1/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"
        assert r.json()["counts"]["stretch_rows"] > 0
        assert c.get("/").status_code == 200 and c.get("/operator").status_code == 200
        plan = c.get("/v1/plan", params={"from": "Alpha Terminal", "to": "Echo Depot", "depart": "08:00",
                                         "day": "weekday"})
        assert plan.status_code == 200 and plan.json()["options"]
        assert c.get("/v1/operator/trips", params={"day": "weekday"}).status_code == 200
        assert c.get("/v1/corridors", params={"day": "weekday", "window": "08:00"}).status_code == 200


def test_space_repo_layout(processed, tmp_path):
    out = tmp_path / "space"
    package_bundle.build_space(out, processed)
    for name in ("Dockerfile", "README.md", "requirements.lock", ".gitattributes", "src/api/main.py",
                 "frontend/index.html", "frontend/operator.html", "data/stretch_crowding.parquet",
                 "data/planner/canonical_stops.parquet"):
        assert (out / name).is_file(), name
    assert not list(out.rglob("__pycache__")) and not list(out.rglob("*.duckdb"))
    assert package_bundle.audit(out / "data") == []
    assert "*.parquet filter=lfs" in (out / ".gitattributes").read_text()
    # what is in the Space is exactly the allow-listed data plus code: nothing under data/ is stray
    assert all(p.relative_to(out / "data").as_posix() in package_bundle.ALLOWED for p in files(out / "data"))


def test_space_readme_front_matter_and_credit():
    text = (REPO / "deploy" / "space_README.md").read_text()
    head = text.split("---")[1]
    meta = yaml.safe_load(head)
    assert meta["sdk"] == "docker" and meta["app_port"] == 7860
    assert all(meta.get(k) for k in ("title", "emoji", "colorFrom", "colorTo", "short_description"))
    assert "Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing." in text
    assert "aggregate" in text.lower()
    assert not re.search(r"κ|kappa|mcraptor|pareto|sigmoid|\bscore\b", text, re.I)


def test_dockerfile_contract():
    d = (REPO / "deploy" / "Dockerfile").read_text()
    assert d.startswith("FROM python:3.12-slim")
    assert "requirements.lock" in d and re.search(r"^ENV\b[^\n]*(\\\n[^\n]*)*\bDATA_DIR=/app/data", d, re.M)
    assert re.search(r"^USER\s+(user|1000)", d, re.M) and "WORKDIR /app" in d and "1000" in d
    assert 'CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "7860"]' in d
    assert all(re.search(rf"^COPY .*{s}", d, re.M) for s in ("src ./src", "frontend ./frontend", "data /app/data"))


def test_space_has_the_finals_code_and_no_replay_data(processed, tmp_path):
    out = tmp_path / "space"
    package_bundle.build_space(out, processed)
    for name in ("src/api/stops.py", "src/api/findings_api.py", "src/live/service.py", "src/live/feed.py",
                 "frontend/common.js", "frontend/stop.js", "frontend/stop.css", "frontend/data.js",
                 "frontend/config.js", "data/findings.json"):
        assert (out / name).is_file(), name
    names = {p.relative_to(out).as_posix() for p in files(out)}
    assert not [n for n in names if re.search(r"replay.*\.parquet|gps_work|\.duckdb|\.otd_key|\.pkl", n)]
    assert not (out / "data" / "replay").exists() and not (out / "data" / "gps_replay").exists()


def test_findings_and_stops_work_from_the_bundle_without_a_key_or_replay(bundle, tmp_path, monkeypatch):
    """The Space has no ~/.otd_key and no recorded GPS: At my stop falls back to labelled timetable rows."""
    home = tmp_path / "home"
    home.mkdir()
    for k in ("OTD_API_KEY", "OTD_KEY_FILE", "REPLAY_WEEKDAY_DATE", "REPLAY_WEEKEND_DATE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("REPLAY_DIR", str(tmp_path / "no_replay"))
    monkeypatch.setenv("LIVE_SOURCE", "auto")
    monkeypatch.setenv("DATA_DIR", str(bundle))
    with TestClient(create_app()) as c:
        f = c.get("/v1/findings")
        assert f.status_code == 200 and f.json()["headline"] == {"wp_residents": 1}
        assert "template_numbers" not in f.json()
        cells = c.get("/v1/findings/cells")
        assert cells.status_code == 200 and cells.json()["cells"] == 1
        assert cells.json()["features"][0]["properties"]["rank"] == 1
        assert c.get("/v1/stops/near", params={"lat": 28.63, "lon": 77.22}).status_code == 200
        j = c.get("/v1/stops/4/next", params={"at": "08:30", "day": "weekday"})
        assert j.status_code == 200
        body = j.json()
        assert body["live"]["status"] == "offline" and "replay_date" not in body
        assert all(r["source"] == "timetable" for r in body["rows"])


def test_audit_refuses_an_oversized_cells_file_and_stray_local_files(bundle, tmp_path):
    bad = tmp_path / "bad"
    shutil.copytree(bundle, bad)
    assert package_bundle.audit(bad) == []
    with (bad / "findings_cells.csv").open("a") as f:
        f.write("x" * (package_bundle.MAX_AGGREGATE_BYTES + 1))
    (bad / "arrival_accuracy.json").write_text("{}")
    (bad / "reports.sqlite").write_bytes(b"rider reports")
    problems = " ".join(package_bundle.audit(bad))
    assert "findings_cells.csv: larger than" in problems
    assert "arrival_accuracy.json: not on the allow-list" in problems and "reports.sqlite" in problems


def test_cells_csv_in_the_bundle_is_small_and_has_no_vehicle_columns(bundle):
    p = bundle / "findings_cells.csv"
    assert p.is_file() and p.stat().st_size < package_bundle.MAX_AGGREGATE_BYTES
    assert not columns(p) & FORBIDDEN_COLUMNS


def test_the_real_cells_csv_fits_the_bundle_limit():
    real = REPO / "data" / "processed" / "findings_cells.csv"
    if real.is_file():
        assert real.stat().st_size < package_bundle.MAX_AGGREGATE_BYTES
        assert not {c.lower() for c in pd.read_csv(real, nrows=0).columns} & FORBIDDEN_COLUMNS
