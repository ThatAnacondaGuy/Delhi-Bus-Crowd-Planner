"""Usual crowding on the ride from a stop, masked for honesty.

Reads `stretch_crowding.parquet` once into per-day arrays (row x window) of level and evidence. A cell with no bus
(buses = 0) or fewer than T_SHOW tickets is `no_data`; "firm" evidence needs at least T_FIRM tickets (and the
pipeline's own evidence of many tickets); every other shown cell is "rough". The ride is summed with the
planner's own `headline_of`, so the words match the journey planner.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.pipeline.config import WINDOWS
from src.routing.evidence_mask import mask_frame
from src.routing.planner import DAYS, headline_of

RIDE_MIN = 20.0                  # minutes of riding the level summarises
RIDE_MAX_STOPS = 12
LEVELS = ("no_data", "seats", "standing", "crowded")
_CODE = {name: i for i, name in enumerate(LEVELS)}


class CrowdTable:
    def __init__(self, planner, path: Path):
        self.p = planner
        cols = ["route_id", "seq", "day_type", "window_start_min", "tickets", "buses", "level", "evidence"]
        try:
            sc = pd.read_parquet(path, columns=cols)
        except (OSError, ValueError, KeyError):
            sc = pd.DataFrame(columns=cols)
        sc = mask_frame(sc) if len(sc) else sc               # the one honesty rule, shared with the planner and API
        start = pd.Series(planner.r_row0, index=planner.route_ids)
        self.lvl, self.ev, self.step = {}, {}, {}
        for day in DAYS:
            step = WINDOWS[day].step_min
            nwin = 1440 // step
            lv = np.zeros((planner.n_rows, nwin), dtype=np.uint8)
            ev = np.zeros((planner.n_rows, nwin), dtype=np.uint8)           # 0 none, 1 rough, 2 firm
            g = sc[sc["day_type"] == day]
            ri = g["route_id"].map(start)
            ok = ri.notna().to_numpy()
            g, row = g[ok], (ri[ok].to_numpy() + g["seq"].to_numpy() - 1).astype(np.int64)
            j = (g["window_start_min"].to_numpy() // step).astype(np.int64)
            keep = (row >= 0) & (row < planner.n_rows) & (j >= 0) & (j < nwin)
            shown = g["level"].isin(("seats", "standing", "crowded")).to_numpy() & keep
            codes = g["level"].map(_CODE).fillna(0).to_numpy(dtype=np.uint8)
            firm = shown & g["evidence"].isin(("many_tickets", "firm")).to_numpy()
            lv[row[shown], j[shown]] = codes[shown]
            ev[row[shown], j[shown]] = np.where(firm[shown], 2, 1)
            self.lvl[day], self.ev[day], self.step[day] = lv, ev, step

    def cell(self, row: int, t_min: float, day: str) -> tuple[str, str]:
        step = self.step[day]
        j = min(int((t_min % 1440) // step), self.lvl[day].shape[1] - 1)
        return LEVELS[int(self.lvl[day][row, j])], ("none", "rough", "firm")[int(self.ev[day][row, j])]

    def ride(self, ri: int, pos: int, t_min: float, day: str) -> list[dict]:
        """Stretches from stop position `pos` onward for about RIDE_MIN minutes, in `headline_of`'s shape."""
        p = self.p
        stops, segs, crow, fac = p.r_stops[ri], p.r_segs[ri], p.r_crow[ri], p.r_fac[ri]
        nr, out, t, total = len(stops), [], float(t_min), 0.0
        for k in range(pos, min(pos + RIDE_MAX_STOPS, len(segs) - 1)):
            end = k + 1
            m = segs[end] * fac[int(t // 60) % 24] / 60.0
            level, evidence = self.cell(crow[end], t + m / 2, day)
            a, b = stops[k if k < nr else k - (nr - 1)], stops[end if end < nr else end - (nr - 1)]
            out.append({"minutes": max(m, 0.1), "level": level, "leg": 0, "from_name": p.stop_name[a],
                        "to_name": p.stop_name[b], "from_stop_id": p.stop_ids[a], "to_stop_id": p.stop_ids[b],
                        "evidence": {"firm": "many_tickets", "rough": "rough"}.get(evidence, "none")})
            t += m
            total += m
            if total >= RIDE_MIN:
                break
        return out

    def headline(self, ri: int, pos: int, t_min: float, day: str) -> dict:
        """{"level", "evidence": firm|rough|none, "stretch": {from,to,minutes}|None} for the ride from `pos`."""
        segs = self.ride(ri, pos, t_min, day)
        if not segs:
            return {"level": "no_data", "evidence": "none", "stretch": None}
        h = headline_of(segs, "level")
        if h["level"] == "no_data":
            return {"level": "no_data", "evidence": "none", "stretch": h.get("stretch")}
        return {"level": h["level"], "evidence": "firm" if h["evidence"] in ("many_tickets", "firm") else "rough",
                "stretch": h.get("stretch")}
