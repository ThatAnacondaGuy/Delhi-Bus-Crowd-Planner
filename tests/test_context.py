"""Open-data context per stretch: OSM classes, merging, counting near a line, the words, the lookup and the stage."""
import json
import re

import numpy as np
import pandas as pd
import pytest

from src.pipeline import context
from src.pipeline.paths import Paths
from tests.osmpbf_fixture import write_pbf

FORBIDDEN = re.compile(r"κ|kappa|mcraptor|pareto|sigmoid|\bscore\b|because|cause|due to|crowded by", re.I)


@pytest.mark.parametrize("tags,cat", [
    ({"railway": "station", "station": "subway", "name": "Kashmere Gate"}, "metro"),
    ({"railway": "station", "network": "Delhi Metro"}, "metro"),
    ({"railway": "station", "operator": "Delhi Metro Rail Corporation"}, "metro"),
    ({"railway": "station"}, "rail"),
    ({"railway": "station", "station": "light_rail"}, None),
    ({"amenity": "college"}, "college"), ({"amenity": "university"}, "college"),
    ({"amenity": "hospital"}, "hospital"), ({"amenity": "clinic"}, None),
    ({"amenity": "marketplace"}, "market"), ({"shop": "mall"}, "market"), ({"shop": "department_store"}, "market"),
    ({"shop": "bakery"}, None), ({"amenity": "school"}, "school"),
    ({"office": "government"}, "office"), ({"building": "office"}, "office"), ({"building": "yes"}, None),
    ({}, None)])
def test_classify(tags, cat):
    assert context.classify(tags) == cat


def poi(cat, lat, lon, name=""):
    return {"cat": cat, "lat": lat, "lon": lon, "name": name}


def test_merge_duplicates_same_name_same_place_only():
    df = pd.DataFrame([poi("hospital", 28.6000, 77.2000, "city hospital"),
                       poi("hospital", 28.6003, 77.2002, "city hospital"),      # building + point: one hospital
                       poi("hospital", 28.7000, 77.3000, "city hospital"),      # same name, 15 km away: another
                       poi("hospital", 28.6001, 77.2001, ""),                   # unnamed never merged
                       poi("hospital", 28.6001, 77.2001, ""),
                       poi("metro", 28.6100, 77.2100, "rajiv chowk"),
                       poi("metro", 28.6104, 77.2103, "rajiv chowk")])          # platform + entrance node
    out = context.merge_duplicates(df)
    assert out["cat"].value_counts().to_dict() == {"hospital": 4, "metro": 1}


def toy_stops():
    # a 1 km west-east road at lat 28.6, stops A (77.200) B (77.2105) C (77.221)
    return pd.DataFrame({"stop_id": ["A", "B", "C"], "lat": [28.6, 28.6, 28.6], "lon": [77.200, 77.2105, 77.221]})


def test_count_near_segments_uses_distance_to_the_line_not_the_stops():
    pois = pd.DataFrame([poi("college", 28.6020, 77.2052),       # 220 m north of the middle of A-B: inside
                         poi("college", 28.6020, 77.2160),       # 220 m north of the middle of B-C: other stretch
                         poi("hospital", 28.6060, 77.2052),      # 670 m north: outside
                         poi("metro", 28.6000, 77.1950),         # 520 m west of A: outside A-B
                         poi("school", 28.6000, 77.1985)])       # 160 m west of A, beyond the end of the line: inside
    pairs = pd.DataFrame({"from_stop_id": ["A", "B", "Z"], "to_stop_id": ["B", "C", "A"]})
    got = context.count_near_segments(pairs, toy_stops(), pois)
    ab = dict(zip(context.CATS, got["A>B"]))
    assert ab["college"] == 1 and ab["school"] == 1 and ab["hospital"] == 0 and ab["metro"] == 0
    assert dict(zip(context.CATS, got["B>C"]))["college"] == 1
    assert "Z>A" not in got                                        # unknown stop: skipped, not an error


def test_stretch_with_nothing_nearby_is_not_stored():
    got = context.count_near_segments(pd.DataFrame({"from_stop_id": ["A"], "to_stop_id": ["B"]}), toy_stops(),
                                      pd.DataFrame([poi("school", 28.7, 77.3)]))
    assert got == {}


def test_stretch_pairs_are_consecutive_distinct_and_per_route():
    canon = pd.DataFrame({"route_id": [1, 1, 1, 2, 2], "seq": [1, 2, 3, 1, 2], "stop_id": ["A", "B", "C", "A", "B"]})
    p = context.stretch_pairs(canon)
    assert sorted(zip(p["from_stop_id"], p["to_stop_id"])) == [("A", "B"), ("B", "C")]


def counts(**kw):
    return [kw.get(c, 0) for c in context.CATS]


def test_why_text_wording_order_cap_and_thresholds():
    en, hi = context.why_text(counts(college=3, metro=1))
    assert en == "Nearby: 1 metro station · 3 colleges or universities"
    assert hi == "आसपास: 1 मेट्रो स्टेशन · 3 कॉलेज/विश्वविद्यालय"
    assert context.why_text(counts(school=1, office=4)) is None             # below the display minimums
    en, _ = context.why_text(counts(metro=1, rail=1, college=2, hospital=4, school=9))
    assert en.count("·") == context.MAX_SHOWN - 1 and "hospital" not in en  # capped at three, in priority order
    assert context.why_text(counts()) is None
    for c in context.CATS:
        e, h = context.why_text(counts(**{c: 9}))
        assert not FORBIDDEN.search(e) and e.startswith("Nearby: ") and h.startswith("आसपास: ")


def test_lookup_missing_file_and_bad_file(tmp_path):
    sc = context.StretchContext.load(tmp_path)
    assert sc.fields("A", "B") == {"why": None, "why_hi": None}
    (tmp_path / context.FILE_NAME).write_text("not json")
    assert context.StretchContext.load(tmp_path).fields("A", "B")["why"] is None
    (tmp_path / context.FILE_NAME).write_text(json.dumps({"stretches": [1, 2]}))
    assert context.StretchContext.load(tmp_path).fields("A", "B")["why"] is None
    (tmp_path / context.FILE_NAME).write_text(json.dumps({"stretches": {"A>B": counts(hospital=2)}}))
    f = context.StretchContext.load(tmp_path).fields("A", "B")
    assert f["why"] == "Nearby: 2 hospitals" and f["why_hi"] == "आसपास: 2 अस्पताल"


def test_stage_end_to_end_with_a_built_pbf(tmp_path):
    proc = tmp_path / "processed"
    (proc / "planner").mkdir(parents=True)
    canon = pd.DataFrame({"route_id": [1, 1, 1], "short_name": "1UP", "operator": "DTC", "seq": [1, 2, 3],
                          "stop_id": ["A", "B", "C"], "stop_name": ["a", "b", "c"], "lat": 28.6,
                          "lon": [77.200, 77.2105, 77.221], "template_s": 60, "cum_template_s": [0, 60, 120]})
    canon.to_parquet(proc / "planner" / "canonical_stops.parquet")
    nodes = [(1, 28.6020, 77.2052, {"amenity": "college", "name": "Toy College"}),
             (2, 28.6021, 77.2053, {"amenity": "college", "name": "Toy College"}),     # duplicate of 1
             (3, 28.6000, 77.2160, {"amenity": "hospital"}),
             (4, 28.9, 77.9, {"amenity": "hospital"})]                                  # outside the boundary
    pbf = write_pbf(tmp_path / "toy.pbf", nodes)
    boundary = tmp_path / "b.json"
    boundary.write_text(json.dumps({"rings": [[[77.0, 28.5], [77.5, 28.5], [77.5, 28.7], [77.0, 28.7], [77.0, 28.5]]]}))
    paths = Paths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, proc)
    doc = context.run(paths, pbf=pbf, boundary=boundary)
    assert doc["pois_in_delhi"]["college"] == 1 and doc["pois_in_delhi"]["hospital"] == 1
    assert doc["stretches_checked"] == 2 and doc["stretches_with_any"] == 2
    assert dict(zip(context.CATS, doc["stretches"]["A>B"]))["college"] == 1
    assert dict(zip(context.CATS, doc["stretches"]["B>C"]))["hospital"] == 1
    saved = json.loads((proc / context.FILE_NAME).read_text(encoding="utf-8"))
    assert "OpenStreetMap" in saved["credit"] and "lat" not in json.dumps(saved["stretches"])
    assert set(saved["stretches"]["A>B"]) <= set(range(100))


def test_stage_refuses_a_missing_extract_without_download(tmp_path):
    paths = Paths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path)
    with pytest.raises(FileNotFoundError, match="--download"):
        context.run(paths, pbf=tmp_path / "nope.pbf")


# ---------------------------------------------------------------- the screen

import shutil
import subprocess
from pathlib import Path as _P

_FRONT = _P(__file__).resolve().parents[1] / "frontend"
_NODE = shutil.which("node")


@pytest.mark.skipif(_NODE is None, reason="node is not installed")
def test_stretch_rows_carry_the_nearby_text_and_nothing_else_is_invented():
    opt = {"legs": [{"mode": "bus", "route": "405UP", "segments": [
        {"minutes": 3, "level": "standing", "evidence": "firm", "from_name": "A", "to_name": "B",
         "why": "Nearby: 2 hospitals", "why_hi": "आसपास: 2 अस्पताल"},
        {"minutes": 2, "level": "seats", "evidence": "rough", "from_name": "B", "to_name": "C"}]}]}
    code = f"const c=require({json.dumps(str(_FRONT / 'common.js'))}); console.log(JSON.stringify(c.stretchRows({json.dumps(opt)})))"
    rows = json.loads(subprocess.run([_NODE, "-e", code], capture_output=True, text=True, timeout=30, check=True).stdout)
    assert rows[0]["why"] == "Nearby: 2 hospitals" and rows[0]["why_hi"] == "आसपास: 2 अस्पताल"
    assert rows[1]["why"] is None and rows[1]["why_hi"] is None


def test_stretch_sheet_shows_nearby_text_as_text_with_the_osm_credit():
    js = (_FRONT / "app.js").read_text(encoding="utf-8")
    assert "stretch-near" in js and "r.why_hi" in js and "OpenStreetMap contributors (ODbL)" in js
    assert "innerHTML" not in js


def test_the_context_file_is_bundled_and_passes_the_audit(tmp_path):
    from deploy import package_bundle
    assert context.FILE_NAME in package_bundle.ALLOWED
    (tmp_path / "stretch_context.json").write_text(json.dumps({"stretches": {"1>2": [0, 0, 0, 2, 0, 0, 0]},
                                                               "credit": context.LICENCE}))
    assert package_bundle.audit(tmp_path) == []


def test_stop_row_shows_the_nearby_text_as_text():
    js = (_FRONT / "stop.js").read_text(encoding="utf-8")
    assert "r.why_hi" in js and "srow-near" in js and "innerHTML" not in js
