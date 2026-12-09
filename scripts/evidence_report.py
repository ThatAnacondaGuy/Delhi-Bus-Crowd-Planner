"""Numbers for the honesty fixes, written to data/processed/evidence_report.json.

1. The ticket-bucket table: how many stretch-windows sit in each ticket bucket, which level the pipeline gave them,
   and what the evidence mask (src/routing/evidence_mask.py) turns them into.
2. The No-data share before and after the mask.
3. The offer hit rate: over every ordered pair of named hubs at two departure times, how many journeys carry a
   less-crowded or leave-later card before (no mask, no range rule) and after (both on).

Run from the repo root:  venv/bin/python -m scripts.evidence_report [--skip-offers]
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from src.pipeline.config import T_FIRM, T_SHOW
from src.pipeline.paths import Paths
from src.routing import evidence_mask, planner as planner_mod
from src.routing.planner import PlaceNotFound, Planner

BUCKETS = [(0, 0, "0"), (1, 2, "1-2"), (3, T_FIRM - 1, f"3-{T_FIRM - 1}"), (T_FIRM, 19, f"{T_FIRM}-19"), (20, None, "20+")]
DEPARTURES = ("09:00", "18:00")


def bucket(t: pd.Series) -> pd.Series:
    out = pd.Series("", index=t.index)
    for lo, hi, name in BUCKETS:
        out[(t >= lo) & (t <= (hi if hi is not None else np.inf))] = name
    return out


def ticket_table(processed: Path) -> dict:
    df = pd.read_parquet(processed / "stretch_crowding.parquet",
                         columns=["level", "evidence", "tickets", "buses", "people_low", "people_mid", "people_high"])
    after = evidence_mask.mask_frame(df)
    b = bucket(df.tickets)
    rows = []
    for _lo, _hi, name in BUCKETS:
        m = b == name
        rows.append({"tickets": name, "cells": int(m.sum()),
                     "before": df.level[m].value_counts().to_dict(), "after": after.level[m].value_counts().to_dict(),
                     "firm_before": int((df.evidence[m] == "many_tickets").sum()),
                     "firm_after": int((after.evidence[m] == "many_tickets").sum())})
    n = len(df)
    return {"t_show": T_SHOW, "t_firm": T_FIRM, "cells": n, "buckets": rows,
            "no_data_share_before": round(float((df.level == "no_data").mean()), 4),
            "no_data_share_after": round(float((after.level == "no_data").mean()), 4),
            "zero_bus_cells": int((df.buses.fillna(-1) == 0).sum()),
            "firm_share_before": round(float((df.evidence == "many_tickets").mean()), 4),
            "firm_share_after": round(float((after.evidence == "many_tickets").mean()), 4)}


def offer_counts(pl: Planner) -> dict:
    hubs = list(pl.hub_names)
    cnt, errs = Counter(), 0
    for dep in DEPARTURES:
        for a, b in itertools.permutations(hubs, 2):
            try:
                res = pl.plan(a, b, dep, "weekday")
            except (PlaceNotFound, ValueError):
                errs += 1
                continue
            roles = [r for o in res["options"] for r in o["roles"]]
            cnt["queries"] += 1
            cnt["with_less_crowded"] += "less_crowded" in roles
            cnt["with_leave_later"] += "leave_later" in roles
            cnt["with_any_offer"] += any(r in ("less_crowded", "leave_later") for r in roles)
            lead = next((o for o in res["options"] if "fastest" in o["roles"]), None)
            head = lead["headline"] if lead else None
            cnt["fastest_no_data"] += bool(head and head["level"] == "no_data")
            if head and head["level"] == "crowded" and head["evidence"] == "many_tickets":
                cnt["fastest_firm_crowded"] += 1                      # candidates for a demo journey
                cnt["fastest_firm_crowded_with_offer"] += any(r in ("less_crowded", "leave_later") for r in roles)
    return {"hubs": len(hubs), "unresolved": errs, **cnt}


def offers_before_after(paths: Paths) -> dict:
    after = offer_counts(Planner.load(paths))
    real = (planner_mod.is_masked, planner_mod.is_firm_ok, planner_mod.clearly_better)
    try:                                   # the Phase 1 behaviour: nothing masked, no range rule
        planner_mod.is_masked = lambda t, b: np.zeros(np.shape(t), dtype=bool)
        planner_mod.is_firm_ok = lambda t: np.ones(np.shape(t), dtype=bool)
        planner_mod.clearly_better = lambda alt, fastest: True
        before = offer_counts(Planner.load(paths))
    finally:
        planner_mod.is_masked, planner_mod.is_firm_ok, planner_mod.clearly_better = real
    return {"departures": list(DEPARTURES), "before": before, "after": after}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-offers", action="store_true")
    args = ap.parse_args(argv)
    paths = Paths.default()
    out = {"ticket_table": ticket_table(paths.processed)}
    if not args.skip_offers:
        out["offers"] = offers_before_after(paths)
    dest = paths.processed / "evidence_report.json"
    dest.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
