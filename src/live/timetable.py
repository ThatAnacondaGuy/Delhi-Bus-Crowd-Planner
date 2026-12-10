"""Scheduled passing times at a stop, from the planner's `passings.parquet` (one typical service day)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

_BIG = 100_000


class Timetable:
    def __init__(self, planner, path: Path):
        try:
            pas = pd.read_parquet(path, columns=["route_id", "seq", "minute"])
        except (OSError, ValueError, KeyError):
            pas = pd.DataFrame({"route_id": [], "seq": [], "minute": []})
        start = pd.Series(planner.r_row0, index=planner.route_ids)
        pas = pas[pas["route_id"].isin(start.index)]
        rows = (pas["route_id"].map(start).to_numpy() + pas["seq"].to_numpy() - 1).astype(np.int64)
        self._key = np.unique(rows * _BIG + pas["minute"].to_numpy().astype(np.int64))
        self._row0 = planner.r_row0

    def next_after(self, ri: int, pos: int, t_min: float) -> int | None:
        """First scheduled minute at or after `t_min` on the same day at that stop, else None."""
        row = self._row0[ri] + pos
        i = int(np.searchsorted(self._key, row * _BIG + int(np.ceil(t_min))))
        if i < len(self._key) and self._key[i] // _BIG == row:
            return int(self._key[i] % _BIG)
        return None
