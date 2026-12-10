"""Finals findings: "residents per bus that ran" (WorldPop), the supply sentence and the how-right-are-we check.

Run: python -m src.pipeline.findings [--tif PATH]   -> data/processed/findings.json + findings_cells.csv

Definitions (fixed here, before any ranking is read):
  * Grid: WorldPop 2020 1 km population grid (CC BY 4.0), cells whose centre lies inside the Delhi boundary
    (OpenStreetMap, ODbL; src/pipeline/delhi_boundary.json) and holds at least one resident. A cell is an "edge cell"
    when any corner of its square lies outside the boundary.
  * Buffer: every stop within RADIUS_M (800 m) of the cell centre.
  * Scheduled trips: distinct timetable trips that visit at least one buffered stop. A trip is counted once per
    route, not once per passing. Trips run a prefix of the route's stops, so the trips that reach a route's first
    buffered stop are exactly those that enter the buffer.
  * Trips that ran: each such trip counts rho, the share of scheduled trips of that route seen running in GPS at the
    hour the trip reaches the buffer (weekday, gps_rho_fill.parquet; no GPS for a route-hour means rho = 1 there).
  * Residents per bus that ran = residents / (sum of rho over those trips). Only routes the planner may use on a
    weekday count (not school or DAF routes, not routes with fewer than MIN_DAILY_TRIPS trips a day).
  * Not ranked: cells below MIN_POPULATION residents; cells where the timetable lists buses but the denominator is 0
    (GPS saw none run); cells where fewer than MIN_RAN_TRIPS buses a day ran in our model (a denominator that small
    makes the ratio swing on a single GPS sample); cells with no scheduled bus in the buffer. Each is reported on its own.
Bus services only; Metro and RRTS are not counted. A modelled 2020 grid, not a stop catchment.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .config import MIN_DAILY_TRIPS
from .geotiff import GeoTiff
from .paths import Paths

RADIUS_M = 800
MIN_POPULATION = 2000          # team parameter: smaller cells are not ranked
MIN_RAN_TRIPS = 1.0            # team parameter: under one bus a day that ran, the ratio is too unstable to rank
TOP_N = 10
EXCLUDED_CLASSES = ("school", "daf")
FALLBACK_SRC = ("op_hour", "op_day", "none")
BOUNDARY = Path(__file__).with_name("delhi_boundary.json")
DEFAULT_TIF = Paths.default().repo / "data" / "raw" / "worldpop" / "ind_ppp_2020_1km.tif"
KM_PER_DEG = 111.32

WORLDPOP_CREDIT = (
    "Population: WorldPop (www.worldpop.org), 2020 1 km grid, Creative Commons Attribution 4.0 "
    "(University of Southampton and partners; DOI 10.5258/SOTON/WP00647). Delhi boundary: (c) OpenStreetMap "
    "contributors, ODbL.")
LABELS = [
    "Modelled 2020 1 km grid, not a stop catchment.",
    "Bus services only; Metro and RRTS are not counted.",
    "Residents per bus that ran, in our model: the buses are the scheduled trips we estimate actually ran.",
    "Counts residents only, not people who work, study or visit.",
    "Edge cells may be served by buses and stops outside Delhi that the timetable does not cover here.",
]


# ---------------------------------------------------------------- geometry

def load_boundary(path: Path = BOUNDARY) -> list[np.ndarray]:
    rings = json.loads(Path(path).read_text(encoding="utf-8"))["rings"]
    return [np.asarray(r, dtype=float) for r in rings]


def points_in_rings(lon: np.ndarray, lat: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    """Even-odd ray casting, vectorised over the points (rings are all outer rings; no holes in Delhi's)."""
    inside = np.zeros(lon.shape, dtype=bool)
    for ring in rings:
        x0, y0 = ring[:-1, 0], ring[:-1, 1]
        x1, y1 = ring[1:, 0], ring[1:, 1]
        hit = np.zeros(lon.shape, dtype=bool)
        for a, b, c, d in zip(x0, y0, x1, y1):
            if b == d:
                continue
            crosses = ((b > lat) != (d > lat))
            xint = a + (lat - b) * (c - a) / (d - b)
            hit ^= crosses & (lon < xint)
        inside |= hit
    return inside


def load_cells(tif: Path, rings: list[np.ndarray]) -> tuple[pd.DataFrame, dict]:
    """Populated grid cells whose centre is inside the boundary, plus grid totals."""
    allp = np.vstack(rings)
    g = GeoTiff.open(tif)
    arr, lon0, lat0 = g.read_bbox(allp[:, 0].min() - 0.02, allp[:, 1].min() - 0.02,
                                  allp[:, 0].max() + 0.02, allp[:, 1].max() + 0.02)
    pop = np.nan_to_num(arr, nan=0.0).astype(float)
    rr, cc = np.indices(pop.shape)
    clon = lon0 + (cc + 0.5) * g.dx
    clat = lat0 - (rr + 0.5) * g.dy
    inside = points_in_rings(clon.ravel(), clat.ravel(), rings).reshape(pop.shape)
    corners_in = np.ones(pop.shape, dtype=bool)
    for sx in (-0.5, 0.5):
        for sy in (-0.5, 0.5):
            corners_in &= points_in_rings((clon + sx * g.dx).ravel(), (clat + sy * g.dy).ravel(),
                                          rings).reshape(pop.shape)
    keep = inside & (pop > 0)
    cells = pd.DataFrame({
        "cell_id": [f"r{r}c{c}" for r, c in zip(rr[keep], cc[keep])],
        "lat": clat[keep], "lon": clon[keep], "residents": pop[keep], "edge": ~corners_in[keep]})
    totals = {"residents_inside_boundary": float(pop[inside].sum()), "populated_cells": int(keep.sum())}
    return cells.reset_index(drop=True), totals


# ---------------------------------------------------------------- supply side

def _stops_near_cells(cells: pd.DataFrame, stops: pd.DataFrame, radius_m: float) -> pd.DataFrame:
    """(cell index, stop_id, distance_m) for every stop within the radius of a cell centre."""
    lat0 = float(np.radians(cells["lat"].mean()))
    kx, ky = KM_PER_DEG * np.cos(lat0) * 1000.0, KM_PER_DEG * 1000.0
    sx, sy = stops["lon"].to_numpy() * kx, stops["lat"].to_numpy() * ky
    sid = stops["stop_id"].to_numpy()
    cx, cy = cells["lon"].to_numpy() * kx, cells["lat"].to_numpy() * ky
    out = []
    for a in range(0, len(cells), 200):
        d = np.hypot(cx[a:a + 200, None] - sx[None, :], cy[a:a + 200, None] - sy[None, :])
        i, j = np.nonzero(d <= radius_m)
        out.append(pd.DataFrame({"cell": i + a, "stop_id": sid[j], "dist_m": d[i, j]}))
    return pd.concat(out, ignore_index=True)


def route_seq_weights(passings: pd.DataFrame, rho: pd.DataFrame) -> pd.DataFrame:
    """Per (route, seq): trips reaching that seq, sum of rho over them, and the part of that sum from fallback rho."""
    p = passings.assign(hour=(passings["minute"] // 60) % 24)
    n = p.groupby(["route_id", "seq", "hour"]).size().rename("n").reset_index()
    r = rho[rho["day_type"] == "weekday"][["route_id", "hour", "rho", "rho_src"]]
    n = n.merge(r, on=["route_id", "hour"], how="left")
    n["no_gps"] = n["rho"].isna()
    n["rho"] = n["rho"].fillna(1.0)
    n["fallback"] = n["no_gps"] | n["rho_src"].isin(FALLBACK_SRC)
    n["ran"] = n["n"] * n["rho"]
    n["ran_fb"] = np.where(n["fallback"], n["ran"], 0.0)
    return (n.groupby(["route_id", "seq"])
            .agg(trips=("n", "sum"), ran=("ran", "sum"), ran_fb=("ran_fb", "sum")).reset_index())


def eligible_routes(canon: pd.DataFrame, passings: pd.DataFrame, classes: pd.DataFrame | None) -> set[int]:
    per_seq = passings.groupby(["route_id", "seq"]).size()
    trips = per_seq.groupby("route_id").max()
    ok = set(trips[trips >= MIN_DAILY_TRIPS].index.astype(int))
    if classes is not None:
        bad = set(classes.loc[classes["class"].isin(EXCLUDED_CLASSES), "route_id"].astype(int))
        ok -= bad
    return ok & set(canon["route_id"].astype(int))


def cell_supply(cells: pd.DataFrame, canon: pd.DataFrame, passings: pd.DataFrame, rho: pd.DataFrame,
                classes: pd.DataFrame | None, radius_m: float = RADIUS_M) -> pd.DataFrame:
    ok = eligible_routes(canon, passings, classes)
    canon = canon[canon["route_id"].isin(ok)]
    stops = canon.drop_duplicates("stop_id")[["stop_id", "lat", "lon", "stop_name"]]
    near = _stops_near_cells(cells, stops, radius_m)
    nearest = near.sort_values("dist_m").drop_duplicates("cell").merge(stops[["stop_id", "stop_name"]], on="stop_id")
    pairs = near.merge(canon[["stop_id", "route_id", "seq"]], on="stop_id")
    first = pairs.groupby(["cell", "route_id"])["seq"].min().rename("seq").reset_index()
    w = first.merge(route_seq_weights(passings, rho), on=["route_id", "seq"], how="left").fillna(
        {"trips": 0, "ran": 0.0, "ran_fb": 0.0})
    agg = w.groupby("cell").agg(routes=("route_id", "nunique"), scheduled_trips=("trips", "sum"),
                                ran_trips=("ran", "sum"), ran_fb=("ran_fb", "sum"))
    out = cells.copy()
    out = out.join(agg, how="left").join(near.groupby("cell").size().rename("stops_800m"))
    out = out.join(nearest.set_index("cell")["stop_name"].rename("nearest_stop"))
    for c in ("routes", "scheduled_trips", "ran_trips", "ran_fb", "stops_800m"):
        out[c] = out[c].fillna(0)
    out["fallback_share"] = np.where(out["ran_trips"] > 0, out["ran_fb"] / out["ran_trips"].where(out["ran_trips"] > 0, 1), 0.0)
    out = out.drop(columns="ran_fb")
    ranked = out["ran_trips"] > 0
    out["residents_per_scheduled_trip"] = np.where(out["scheduled_trips"] > 0,
                                                   out["residents"] / out["scheduled_trips"].where(out["scheduled_trips"] > 0, 1), np.nan)
    out["residents_per_ran_trip"] = np.where(ranked, out["residents"] / out["ran_trips"].where(ranked, 1), np.nan)
    status = np.select(
        [out["scheduled_trips"] == 0, out["ran_trips"] <= 0, out["residents"] < MIN_POPULATION,
         out["ran_trips"] < MIN_RAN_TRIPS],
        ["no_scheduled_bus", "gps_none_ran", "below_min_population", "under_one_bus_ran"], default="ranked")
    out["status"] = status
    return out


# ---------------------------------------------------------------- the findings document

def _cell_row(r) -> dict:
    return {"cell_id": r.cell_id, "near": " ".join(r.nearest_stop.split()) if isinstance(r.nearest_stop, str) else None,
            "lat": round(float(r.lat), 4), "lon": round(float(r.lon), 4),
            "residents": int(round(r.residents)), "routes": int(r.routes), "stops": int(r.stops_800m),
            "scheduled_trips": int(r.scheduled_trips), "ran_trips": round(float(r.ran_trips), 1),
            "residents_per_ran_trip": (None if pd.isna(r.residents_per_ran_trip)
                                       else round(float(r.residents_per_ran_trip), 1)),
            "edge": bool(r.edge)}


def supply_sentence(head: dict) -> dict:
    lo, hi = sorted((head["dtc_rho_effective"], head["dtc_implied_rho"]))
    return {
        "dtc_published_bus_km": head["dtc_bus_km_published"], "dtc_scheduled_bus_km": head["dtc_bus_km_scheduled"],
        "scheduled_over_published": head["dtc_bus_km_scheduled_ratio"],
        "share_low_pct": int(round(lo * 100)), "share_high_pct": int(round(hi * 100)),
        "text": (f"DTC's published bus-km and our GPS check agree on about {round(lo * 100):.0f}-"
                 f"{round(hi * 100):.0f}% of the timetable."),
        "note": "DTC only; the published figure is DTC's own."}


def how_right_are_we(head: dict) -> list[dict]:
    return [
        {"id": "app_riders_one_in", "value": head["app_riders_one_in"], "result": "context",
         "text": f"App tickets are about 1 in {head['app_riders_one_in']} riders, so we scale them up."},
        {"id": "unchanged_level_share", "value": round(head["unchanged_level_share"], 3), "result": "hit",
         "text": (f"Two different weeks, each alone: {head['unchanged_level_share']:.0%} of rider-weighted "
                  "cells keep their level.")},
        {"id": "range_coverage_heldout", "value": round(head["range_coverage_heldout"], 3), "result": "partial",
         "text": (f"A held-out week lands inside our range in {head['range_coverage_heldout']:.0%} of cells. "
                  "Not a confidence interval.")},
        {"id": "load_factor_model", "value": round(head["load_factor_model"], 2), "result": "miss",
         "text": (f"Fleet load factor {head['load_factor_model']:.2f} against the published "
                  f"{head['load_factor_band_low']:.2f}-{head['load_factor_band_high']:.2f}: a miss.")},
        {"id": "dtc_bus_km_hit", "value": head["dtc_bus_km_model"], "result": "hit",
         "text": (f"DTC bus-km a day: model {head['dtc_bus_km_model']:,.0f} against "
                  f"{head['dtc_bus_km_published']:,.0f} published, once GPS measured the trips that ran.")},
    ]


def build(cells: pd.DataFrame, grid: dict, head: dict) -> dict:
    ranked = cells[cells["status"] == "ranked"].sort_values("residents_per_ran_trip", ascending=False)
    pop_total = float(cells["residents"].sum())
    served = cells["scheduled_trips"] > 0
    per_trip_w = np.average(ranked["residents_per_ran_trip"], weights=ranked["residents"]) if len(ranked) else None
    return {
        "title": "Most residents per bus that actually ran, in our model",
        "labels": LABELS,
        "credit": WORLDPOP_CREDIT,
        "definition": {
            "radius_m": RADIUS_M, "min_population": MIN_POPULATION, "min_ran_trips": MIN_RAN_TRIPS,
            "min_daily_trips": MIN_DAILY_TRIPS,
            "cell": "WorldPop 2020 1 km cell, centre inside the Delhi boundary",
            "denominator": "distinct scheduled trips entering the 800 m buffer, each counted at the share of its "
                           "route-hour seen running on weekdays in GPS",
            "excluded_routes": "school and DAF routes, routes with fewer than 3 trips a day",
        },
        "grid": {
            "residents_in_boundary": round(grid["residents_inside_boundary"]),
            "populated_cells": grid["populated_cells"],
            "ranked_cells": int(len(ranked)),
            "cells_below_min_population": int((cells["status"] == "below_min_population").sum()),
            "cells_under_one_bus_ran": int((cells["status"] == "under_one_bus_ran").sum()),
            "residents_under_one_bus_ran": int(round(cells.loc[cells["status"] == "under_one_bus_ran", "residents"].sum())),
            "cells_gps_none_ran": int((cells["status"] == "gps_none_ran").sum()),
            "residents_gps_none_ran": int(round(cells.loc[cells["status"] == "gps_none_ran", "residents"].sum())),
            "cells_no_scheduled_bus": int((cells["status"] == "no_scheduled_bus").sum()),
            "residents_no_scheduled_bus": int(round(cells.loc[cells["status"] == "no_scheduled_bus", "residents"].sum())),
            "share_residents_with_scheduled_bus": round(float(cells.loc[served, "residents"].sum() / pop_total), 4),
            "median_residents_per_ran_trip": (round(float(ranked["residents_per_ran_trip"].median()), 1)
                                              if len(ranked) else None),
            "resident_weighted_mean_residents_per_ran_trip": None if per_trip_w is None else round(float(per_trip_w), 1),
        },
        "most_residents_per_bus": [dict(rank=i + 1, **_cell_row(r)) for i, r in
                                   enumerate(ranked.head(TOP_N).itertuples())],
        "fewest_residents_per_bus": [dict(rank=i + 1, **_cell_row(r)) for i, r in
                                     enumerate(ranked.iloc[::-1].head(TOP_N).itertuples())],
        "gps_none_ran": [_cell_row(r) for r in cells[cells["status"] == "gps_none_ran"]
                         .sort_values("residents", ascending=False).head(TOP_N).itertuples()],
        "under_one_bus_ran": [_cell_row(r) for r in cells[cells["status"] == "under_one_bus_ran"]
                              .sort_values("residents", ascending=False).head(TOP_N).itertuples()],
        "supply_sentence": supply_sentence(head),
        "how_right_are_we": how_right_are_we(head),
    }


def template_numbers(f: dict) -> dict:
    """Flat numbers the document templates may quote (render.py merges these)."""
    g, s = f["grid"], f["supply_sentence"]
    top, low = f["most_residents_per_bus"], f["fewest_residents_per_bus"]
    return {
        "wp_residents": g["residents_in_boundary"], "wp_populated_cells": g["populated_cells"],
        "wp_ranked_cells": g["ranked_cells"], "wp_median_per_bus": g["median_residents_per_ran_trip"],
        "wp_under_one_cells": g["cells_under_one_bus_ran"], "wp_under_one_residents": g["residents_under_one_bus_ran"],
        "wp_gps_none_cells": g["cells_gps_none_ran"], "wp_gps_none_residents": g["residents_gps_none_ran"],
        "wp_no_bus_cells": g["cells_no_scheduled_bus"], "wp_no_bus_residents": g["residents_no_scheduled_bus"],
        "wp_served_share": g["share_residents_with_scheduled_bus"],
        "wp_radius_m": f["definition"]["radius_m"], "wp_min_population": f["definition"]["min_population"],
        "wp_min_ran_trips": f["definition"]["min_ran_trips"],
        "wp_top_near": top[0]["near"] or "an outlying stop", "wp_top_residents": top[0]["residents"],
        "wp_top_per_bus": top[0]["residents_per_ran_trip"], "wp_top_edge": top[0]["edge"],
        "wp_low_near": low[0]["near"] or "a central stop", "wp_low_per_bus": low[0]["residents_per_ran_trip"],
        "supply_share_low": s["share_low_pct"], "supply_share_high": s["share_high_pct"],
    }


# ---------------------------------------------------------------- open-data context and surprising findings

def context_summary(processed: Path) -> dict | None:
    """What stretch_context.json (src/pipeline/context.py) holds, without the per-stretch table."""
    try:
        c = json.loads((Path(processed) / "stretch_context.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {k: c[k] for k in ("title", "wording", "credit", "source", "radius_m", "definition", "pois_in_delhi",
                              "stretches_checked", "stretches_with_any") if k in c}


def surprises_block(paths: Paths, processed: Path) -> dict | None:
    """Fresh rain / festival / nearby-place comparisons when their inputs exist, else the ones already saved."""
    from . import surprises
    fresh = surprises.compute(paths)
    if fresh["results"]:
        return fresh
    try:
        return json.loads((Path(processed) / "findings.json").read_text(encoding="utf-8")).get("surprises")
    except (OSError, ValueError):
        return None


def surprise_numbers(block: dict | None) -> dict:
    """Flat numbers the templates quote from the surprising findings; only the ones that exist."""
    if not block:
        return {}
    by = {r["id"]: r for r in block.get("results", [])}
    out = {"sp_clear": block["counts"]["clear"], "sp_weak": block["counts"]["weak"],
           "sp_none": block["counts"]["no effect"], "sp_total": len(block.get("results", []))}
    for key, rid, field in (("sp_rain_riders_pct", "rain_riders", "estimate_pct"),
                            ("sp_rain_rpb_pct", "rain_rpb", "estimate_pct"),
                            ("sp_festival_riders_pct", "festival_riders", "estimate_pct"),
                            ("sp_festival_rpb_pct", "festival_rpb", "estimate_pct"),
                            ("sp_hospital_gap_pp", "near_hospital", "estimate_pp"),
                            ("sp_metro_gap_pp", "near_metro", "estimate_pp"),
                            ("sp_college_gap_pp", "near_college", "estimate_pp")):
        if rid in by:
            out[key] = by[rid][field]
    for key, rid in (("sp_rain_result", "rain_riders"), ("sp_hospital_result", "near_hospital"),
                     ("sp_metro_result", "near_metro"), ("sp_festival_result", "festival_riders")):
        if rid in by:
            out[key] = by[rid]["result"]
    if "rain_riders" in by:
        s = by["rain_riders"]["sample"]
        out.update({"sp_rain_hours": s["rainy_hours"], "sp_rain_days": s["rainy_days"]})
    return out


def context_numbers(ctx: dict | None) -> dict:
    if not ctx:
        return {}
    p = ctx["pois_in_delhi"]
    return {"osm_stretches_any": ctx["stretches_with_any"], "osm_stretches_checked": ctx["stretches_checked"],
            "osm_radius_m": ctx["radius_m"], "osm_pois_total": sum(p.values()),
            **{f"osm_{k}": v for k, v in p.items()}}


# ---------------------------------------------------------------- stage

def run(paths: Paths | None = None, tif: Path | None = None, boundary: Path = BOUNDARY) -> dict:
    paths = paths or Paths.from_env()
    tif = Path(tif or os.environ.get("WORLDPOP_TIF") or DEFAULT_TIF)
    if not tif.exists():
        raise FileNotFoundError(f"WorldPop raster not found at {tif}; download ind_ppp_2020_1km.tif "
                                "(worldpop.org, CC BY 4.0) or set WORLDPOP_TIF")
    pl = Path(paths.processed) / "planner"
    canon = pd.read_parquet(pl / "canonical_stops.parquet")
    canon["stop_id"] = canon["stop_id"].astype(str)
    passings = pd.read_parquet(pl / "passings.parquet")
    rho = pd.read_parquet(pl / "gps_rho_fill.parquet")
    cp = pl / "service_class.parquet"
    classes = pd.read_parquet(cp) if cp.exists() else None
    head = json.loads((Path(paths.processed) / "validation_report.json").read_text(encoding="utf-8"))["headline_numbers"]
    cells, grid = load_cells(tif, load_boundary(boundary))
    cells = cell_supply(cells, canon, passings, rho, classes)
    doc = build(cells, grid, head)
    out = Path(paths.processed)
    ctx, sur = context_summary(out), surprises_block(paths, out)
    if ctx:
        doc["context"] = ctx
    if sur:
        doc["surprises"] = sur
    doc["template_numbers"] = template_numbers(doc) | surprise_numbers(sur) | context_numbers(ctx)
    (out / "findings.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    cols = ["cell_id", "lat", "lon", "residents", "edge", "stops_800m", "routes", "scheduled_trips", "ran_trips",
            "residents_per_scheduled_trip", "residents_per_ran_trip", "fallback_share", "status", "nearest_stop"]
    csv = cells[cols].copy()
    for c in ("lat", "lon"):
        csv[c] = csv[c].round(4)
    for c in ("residents", "ran_trips", "residents_per_scheduled_trip", "residents_per_ran_trip"):
        csv[c] = csv[c].round(1)
    csv["fallback_share"] = csv["fallback_share"].round(3)
    csv.to_csv(out / "findings_cells.csv", index=False)
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="findings")
    ap.add_argument("--tif", default=None)
    args = ap.parse_args(argv)
    doc = run(tif=args.tif)
    g = doc["grid"]
    print(f"findings: {g['ranked_cells']} ranked cells of {g['populated_cells']}, "
          f"{g['cells_gps_none_ran']} with no GPS-seen bus, {g['cells_no_scheduled_bus']} with no scheduled bus")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
