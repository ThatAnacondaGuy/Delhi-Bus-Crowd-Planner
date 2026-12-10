"""GET /v1/findings: the open-data finding, the supply sentence and the how-right-are-we check.

Read-only. Serves data/processed/findings.json as written by `python -m src.pipeline.findings`, with the
template-only block left out. Everything in it is an aggregate by 1 km grid cell or a headline number.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
_CACHE: dict[str, tuple[float, dict]] = {}
_CELLS: dict[str, tuple[float, dict]] = {}
HALF_CELL_DEG = 0.5 / 120.0          # WorldPop 1 km grid = 30 arc-seconds; the CSV holds each cell's centre
CELLS_CREDIT = "Population: WorldPop (CC BY 4.0)"
CELLS_LABEL = ("Modelled 2020 1 km grid, not a stop catchment. Residents only. Bus services only; "
               "Metro and RRTS are not counted.")
STATUS_WORDS = {"ranked": "ranked", "below_min_population": "too few residents to rank",
                "gps_none_ran": "timetable lists buses, none seen running",
                "under_one_bus_ran": "under one bus a day ran", "no_scheduled_bus": "no scheduled bus within 800 m"}


def _load(path: Path) -> dict:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        raise HTTPException(503, "findings.json is not available in this data build; "
                                 "run python -m src.pipeline.findings") from None
    key = str(path)
    hit = _CACHE.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("template_numbers", None)
    _CACHE[key] = (mtime, doc)
    return doc


@router.get("/v1/findings")
def findings(request: Request):
    s = request.app.state.s
    return {"data_version": s.version, **_load(Path(s.processed) / "findings.json")}


def _num(x, nd=1):
    if x is None or (isinstance(x, float) and not math.isfinite(x)) or pd.isna(x):
        return None
    return round(float(x), nd)


def _cells(path: Path) -> dict:
    """GeoJSON of the 1 km cells in findings_cells.csv. Rank 1 is the most residents per bus that ran; only cells
    with status "ranked" have a rank (the others are shown unranked, with the reason in `status_text`)."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        raise HTTPException(503, "findings_cells.csv is not available in this data build; "
                                 "run python -m src.pipeline.findings") from None
    key = str(path)
    hit = _CELLS.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    df = pd.read_csv(path)
    ranked = df[df["status"] == "ranked"].sort_values(["residents_per_ran_trip", "cell_id"], ascending=[False, True])
    rank = {cid: i + 1 for i, cid in enumerate(ranked["cell_id"])}
    h = HALF_CELL_DEG
    feats = []
    for r in df.itertuples():
        la, lo = float(r.lat), float(r.lon)
        ring = [[round(lo - h, 5), round(la - h, 5)], [round(lo + h, 5), round(la - h, 5)],
                [round(lo + h, 5), round(la + h, 5)], [round(lo - h, 5), round(la + h, 5)],
                [round(lo - h, 5), round(la - h, 5)]]
        feats.append({"type": "Feature", "id": r.cell_id, "geometry": {"type": "Polygon", "coordinates": [ring]},
                      "properties": {"cell_id": r.cell_id, "residents": _num(r.residents, 0),
                                     "ran_trips": _num(r.ran_trips, 1),
                                     "residents_per_ran_trip": _num(r.residents_per_ran_trip),
                                     "residents_per_scheduled_trip": _num(r.residents_per_scheduled_trip),
                                     "rank": rank.get(r.cell_id), "status": r.status,
                                     "status_text": STATUS_WORDS.get(r.status, r.status),
                                     "edge": bool(r.edge),
                                     "nearest_stop": None if pd.isna(r.nearest_stop) else str(r.nearest_stop)}})
    doc = {"type": "FeatureCollection", "ranked_cells": len(rank), "cells": len(feats),
           "label": CELLS_LABEL, "credit": CELLS_CREDIT, "features": feats}
    _CELLS[key] = (mtime, doc)
    return doc


@router.get("/v1/findings/cells")
def findings_cells(request: Request):
    s = request.app.state.s
    return {**_cells(Path(s.processed) / "findings_cells.csv"), "data_version": s.version}
