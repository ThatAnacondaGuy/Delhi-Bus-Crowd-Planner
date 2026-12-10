"""The residents-per-bus finding on a toy city: a hand-built raster, boundary, timetable and trip-ran shares."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.pipeline import findings
from src.pipeline.paths import Paths
from tests.tiff_fixture import write_geotiff

LON0, LAT0, PX = 76.95, 28.65, 0.01
FORBIDDEN = re.compile(r"κ|kappa|mcraptor|pareto|sigmoid|\bscore\b", re.I)


def centre(r, c):
    return LON0 + (c + 0.5) * PX, LAT0 - (r + 0.5) * PX


# cell (row, col) -> residents
POP = {(6, 6): 6000, (6, 8): 3000, (8, 6): 5000, (8, 8): 5000, (10, 6): 4000, (10, 8): 500, (12, 6): 3000,
       (5, 5): 2500,                                   # edge cell: its corners leave the boundary
       (1, 1): 9000}                                   # outside the boundary entirely


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("findings")
    proc = tmp / "processed"
    (proc / "planner").mkdir(parents=True)
    arr = np.zeros((20, 20), dtype="float32")
    for (r, c), v in POP.items():
        arr[r, c] = v
    tif = tmp / "toy.tif"
    write_geotiff(tif, arr, LON0, LAT0, PX, compression="lzw", predictor=True)
    boundary = tmp / "boundary.json"
    boundary.write_text(json.dumps({"rings": [[[77.003, 28.503], [77.097, 28.503], [77.097, 28.597],
                                               [77.003, 28.597], [77.003, 28.503]]]}))
    stops = {  # stop_id -> (cell, name)
        "S1": ((6, 6), "Alpha  Chowk"), "S1b": ((6, 6), "Alpha Chowk 2"), "S2": ((6, 8), "Beta"),
        "S4": ((8, 6), "Delta"), "S5": ((8, 8), "Epsilon"), "S6": ((10, 8), "Zeta"), "S7": ((5, 5), "Edge Stop"),
        "S8": ((1, 1), "Far Away")}
    pos = {k: centre(*v[0]) for k, v in stops.items()}
    pos["S1b"] = (pos["S1b"][0] + 0.0004, pos["S1b"][1])           # about 40 m from S1
    rows = []

    def route(rid, name, seq_stops):
        for i, s in enumerate(seq_stops, 1):
            rows.append(dict(route_id=rid, short_name=name, operator="DTC", seq=i, stop_id=s,
                             stop_name=stops[s][1], lat=pos[s][1], lon=pos[s][0], template_s=60, cum_template_s=60 * i))

    route(1, "1UP", ["S1", "S1b", "S2"])
    route(2, "2UP", ["S1"])           # school route
    route(3, "3UP", ["S1"])           # two trips a day
    route(4, "4UP", ["S4"])           # GPS saw none run
    route(5, "5UP", ["S5"])           # under one bus a day that ran
    route(6, "6UP", ["S6"])           # under the population floor
    route(7, "7UP", ["S7"])
    route(8, "8UP", ["S8"])
    canon = pd.DataFrame(rows)
    canon.to_parquet(proc / "planner" / "canonical_stops.parquet", index=False)
    pas = []

    def trips(rid, per_seq, hour=8):
        for seq, n in per_seq.items():
            pas.extend(dict(route_id=rid, seq=seq, minute=hour * 60 + i) for i in range(n))

    trips(1, {1: 10, 2: 10, 3: 6})
    trips(2, {1: 20})
    trips(3, {1: 2})
    trips(4, {1: 8})
    trips(5, {1: 4})
    trips(6, {1: 12})
    trips(7, {1: 5})
    trips(8, {1: 5})
    pd.DataFrame(pas).to_parquet(proc / "planner" / "passings.parquet", index=False)
    rho = []
    for rid, v, src in [(1, 0.5, "cell"), (2, 1.0, "cell"), (3, 1.0, "cell"), (4, 0.0, "cell"), (5, 0.1, "op_hour"),
                        (6, 1.0, "cell"), (7, 1.0, "route"), (8, 1.0, "cell")]:
        rho += [dict(route_id=rid, hour=8, day_type=d, rho=v, rho_src=src) for d in ("weekday", "weekend")]
    pd.DataFrame(rho).to_parquet(proc / "planner" / "gps_rho_fill.parquet", index=False)
    pd.DataFrame({"route_id": list(range(1, 9)), "class": ["regular", "school"] + ["regular"] * 6}
                 ).to_parquet(proc / "planner" / "service_class.parquet", index=False)
    head = dict(dtc_rho_effective=0.4324, dtc_implied_rho=0.4366, dtc_bus_km_published=501000.0,
                dtc_bus_km_scheduled=1147445.4, dtc_bus_km_scheduled_ratio=2.29, app_riders_one_in=44,
                unchanged_level_share=0.7616, range_coverage_heldout=0.626, load_factor_model=0.54,
                load_factor_band_low=0.78, load_factor_band_high=0.89, dtc_bus_km_model=496157.6)
    (proc / "validation_report.json").write_text(json.dumps({"headline_numbers": head}))
    paths = Paths(tmp, tmp, tmp, tmp, tmp, proc)
    doc = findings.run(paths, tif=tif, boundary=boundary)
    return doc, pd.read_csv(proc / "findings_cells.csv"), proc


def cell(csv, r, c):
    lon, lat = centre(r, c)
    m = csv[(abs(csv.lon - lon) < 1e-3) & (abs(csv.lat - lat) < 1e-3)]
    assert len(m) == 1
    return m.iloc[0]


def test_cells_outside_the_boundary_are_dropped(toy):
    doc, csv, _ = toy
    assert len(csv) == len(POP) - 1 and doc["grid"]["populated_cells"] == len(POP) - 1
    assert doc["grid"]["residents_in_boundary"] == sum(POP.values()) - 9000


def test_a_trip_is_counted_once_per_route_and_weighted_by_the_share_that_ran(toy):
    _, csv, _ = toy
    p = cell(csv, 6, 6)
    # route 1 has two stops in the buffer but one trip stream: 10 trips, not 20; the school and 2-trip routes are out
    assert (p.scheduled_trips, p.ran_trips, p.stops_800m) == (10, 5.0, 2)
    assert p.residents_per_ran_trip == pytest.approx(1200.0) and p.residents_per_scheduled_trip == pytest.approx(600.0)
    assert p.status == "ranked" and p.nearest_stop == "Alpha  Chowk"
    q = cell(csv, 6, 8)
    assert (q.scheduled_trips, q.ran_trips) == (6, 3.0)         # short-turn trips: only 6 reach the third stop
    assert q.residents_per_ran_trip == pytest.approx(1000.0)


def test_the_unranked_groups_are_reported_on_their_own(toy):
    doc, csv, _ = toy
    assert cell(csv, 8, 6).status == "gps_none_ran"
    low = cell(csv, 8, 8)
    assert low.status == "under_one_bus_ran" and low.ran_trips == pytest.approx(0.4) and low.fallback_share == 1.0
    assert cell(csv, 10, 6).status == "no_scheduled_bus" and cell(csv, 12, 6).status == "no_scheduled_bus"
    assert cell(csv, 10, 8).status == "below_min_population"
    g = doc["grid"]
    assert (g["cells_gps_none_ran"], g["cells_under_one_bus_ran"], g["cells_no_scheduled_bus"],
            g["cells_below_min_population"], g["ranked_cells"]) == (1, 1, 2, 1, 3)
    assert g["residents_no_scheduled_bus"] == 7000
    assert doc["gps_none_ran"][0]["residents"] == 5000
    assert all(r["residents_per_ran_trip"] is not None for r in doc["most_residents_per_bus"])
    ids = [r["cell_id"] for r in doc["most_residents_per_bus"] + doc["fewest_residents_per_bus"]]
    assert not any(cell(csv, 8, 6).cell_id == i for i in ids)     # never ranked


def test_ranking_order_and_edge_flag(toy):
    doc, csv, _ = toy
    top = [r["residents_per_ran_trip"] for r in doc["most_residents_per_bus"]]
    bottom = [r["residents_per_ran_trip"] for r in doc["fewest_residents_per_bus"]]
    assert top == sorted(top, reverse=True) == [1200.0, 1000.0, 500.0] and bottom == sorted(bottom)
    assert doc["most_residents_per_bus"][0]["rank"] == 1 and doc["most_residents_per_bus"][0]["near"] == "Alpha Chowk"
    assert bool(cell(csv, 5, 5).edge) and not bool(cell(csv, 6, 6).edge)
    assert next(r for r in doc["most_residents_per_bus"] if r["near"] == "Edge Stop")["edge"] is True


def test_supply_sentence_and_how_right_come_from_the_report(toy):
    doc, _, _ = toy
    s = doc["supply_sentence"]
    assert (s["share_low_pct"], s["share_high_pct"]) == (43, 44) and "43-44%" in s["text"]
    card = {c["id"]: c for c in doc["how_right_are_we"]}
    assert card["app_riders_one_in"]["value"] == 44 and card["unchanged_level_share"]["value"] == 0.762
    assert card["range_coverage_heldout"]["value"] == 0.626 and "Not a confidence interval" in card["range_coverage_heldout"]["text"]
    assert card["load_factor_model"]["result"] == "miss" and card["load_factor_model"]["value"] == 0.54


def test_labels_credit_and_no_forbidden_words(toy):
    doc, _, proc = toy
    text = (proc / "findings.json").read_text(encoding="utf-8")
    assert "not a stop catchment" in " ".join(doc["labels"]) and "Metro and RRTS" in " ".join(doc["labels"])
    assert "WorldPop" in doc["credit"] and "Creative Commons Attribution 4.0" in doc["credit"]
    assert not FORBIDDEN.search(text)
    assert not re.search(r"\b[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}\b", text)         # no plate-shaped strings


def test_template_numbers_are_flat_and_complete(toy):
    doc, _, _ = toy
    n = doc["template_numbers"]
    assert n["wp_ranked_cells"] == 3 and n["supply_share_low"] == 43 and n["wp_top_near"] == "Alpha Chowk"
    assert all(v is not None and not isinstance(v, (dict, list)) for v in n.values())


def test_missing_raster_names_the_fix(tmp_path):
    with pytest.raises(FileNotFoundError, match="WORLDPOP_TIF"):
        findings.run(Paths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path, tmp_path), tif=tmp_path / "nope.tif")


def test_point_in_ring_handles_a_concave_shape():
    ring = np.array([[0, 0], [4, 0], [4, 4], [2, 1], [0, 4], [0, 0]], dtype=float)      # a notch from the top
    lon, lat = np.array([1.0, 3.0, 2.0, 5.0]), np.array([2.0, 2.0, 3.0, 1.0])
    assert findings.points_in_rings(lon, lat, [ring]).tolist() == [True, True, False, False]


REAL = Path(__file__).resolve().parents[1] / "data" / "raw" / "worldpop" / "ind_ppp_2020_1km.tif"
PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


@pytest.mark.skipif(not (REAL.exists() and (PROCESSED / "planner" / "passings.parquet").exists()),
                    reason="real WorldPop raster or planner tables missing")
def test_real_run_is_sane():
    doc = findings.build(*_real_inputs())
    g = doc["grid"]
    assert g["residents_in_boundary"] == 19_771_808
    assert g["ranked_cells"] + g["cells_below_min_population"] + g["cells_gps_none_ran"] + \
        g["cells_under_one_bus_ran"] + g["cells_no_scheduled_bus"] == g["populated_cells"]
    assert 0.8 < g["share_residents_with_scheduled_bus"] < 1.0


def _real_inputs():
    pl = PROCESSED / "planner"
    canon = pd.read_parquet(pl / "canonical_stops.parquet")
    canon["stop_id"] = canon["stop_id"].astype(str)
    cells, grid = findings.load_cells(REAL, findings.load_boundary())
    cells = findings.cell_supply(cells, canon, pd.read_parquet(pl / "passings.parquet"),
                                 pd.read_parquet(pl / "gps_rho_fill.parquet"), pd.read_parquet(pl / "service_class.parquet"))
    head = json.loads((PROCESSED / "validation_report.json").read_text())["headline_numbers"]
    return cells, grid, head
