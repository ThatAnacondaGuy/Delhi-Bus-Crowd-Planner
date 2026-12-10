"""Replay of recorded GPS as a labelled demo fallback for the live feed.

Reads one recorded day (SQLite, opened read-only and immutable, never written) and, for a time of day, returns the
newest report of each vehicle in the last REPORT_WINDOW_S seconds in the same structure the live cache stores
(`Snapshot` of `Bus`), so the arrival engine does not know the difference. The API always labels the result as a
replay and names the recorded date; it is never presented as live.

Feed quirks handled as in the pipeline's gps module: duplicate polls (same vehicle and timestamp) collapse into one
report, and the `speed` column is never selected. Plates are replaced by a salted hash (salt random per process,
memory only) the moment a row is read; no plate, and no raw row, is ever returned or logged.

Nothing here is bundled: data/raw is not part of the deploy bundle or the static build (see tests).
"""
from __future__ import annotations

import hashlib
import hmac
import math
import os
import secrets
import sqlite3
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.live.feed import Bus, Snapshot

IST = timezone(timedelta(hours=5, minutes=30))
REPORT_WINDOW_S = 60            # newest report per vehicle within this long before the requested time
HISTORY_STEPS_S = (120, 90, 60, 30, 0)   # snapshots for the forward check: now minus these seconds, oldest first
CACHE_VIEWS = 32
BUCKET_S = 5                    # requested times are rounded down to this many seconds so lookups can be reused
DEFAULT_DIR = Path("data/raw/gps/days")
DEFAULT_DATES = {"weekday": "2026-10-22", "weekend": "2026-10-11"}
LAT_RANGE, LON_RANGE = (20.0, 35.0), (70.0, 85.0)


def day_file(directory: Path, date: str) -> Path:
    return Path(directory) / f"bus_movements_{date.replace('-', '_')}.db"


def midnight_ist(date: str) -> float:
    y, m, d = (int(x) for x in date.split("-"))
    return datetime(y, m, d, tzinfo=IST).timestamp()


class ReplayView:
    """What the arrival engine reads from a feed: `history()` (oldest first) and `latest()`."""

    def __init__(self, snaps: list[Snapshot], date: str):
        self._snaps, self.date = snaps, date

    def __repr__(self) -> str:
        return f"ReplayView({self.date}, snapshots={len(self._snaps)})"

    def history(self) -> list[Snapshot]:
        return list(self._snaps)

    def latest(self) -> Snapshot | None:
        return self._snaps[-1] if self._snaps else None


class Replay:
    def __init__(self, directory: str | Path = DEFAULT_DIR, dates: dict[str, str] | None = None):
        self.directory = Path(directory)
        self.dates = dict(DEFAULT_DATES)
        if dates:
            self.dates.update({k: v for k, v in dates.items() if v})
        self._salt = secrets.token_bytes(16)
        self._lock = threading.Lock()
        self._views: OrderedDict[tuple, ReplayView] = OrderedDict()

    def __repr__(self) -> str:
        return f"Replay({self.dates})"

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Replay":
        env = os.environ if env is None else env
        return cls(env.get("REPLAY_DIR") or DEFAULT_DIR,
                   {"weekday": env.get("REPLAY_WEEKDAY_DATE", ""), "weekend": env.get("REPLAY_WEEKEND_DATE", "")})

    def date_for(self, day: str) -> str:
        return self.dates["weekend" if day == "weekend" else "weekday"]

    def path_for(self, day: str) -> Path:
        return day_file(self.directory, self.date_for(day))

    def available(self, day: str) -> bool:
        return self.path_for(day).is_file()

    # ------------------------------------------------------------ lookup

    def view(self, day: str, tod_s: float, now_ts: float) -> ReplayView | None:
        """Positions of the recorded `day` type at time of day `tod_s` (seconds after midnight, IST).

        Report timestamps are moved onto the caller's clock: `now_ts` is the caller's "now" for that time of day, so
        ages come out right. None when the day file is missing or unreadable."""
        tod = int(tod_s // BUCKET_S * BUCKET_S) % 86400
        key = (day, tod)
        with self._lock:
            got = self._views.get(key)
            if got is not None:
                self._views.move_to_end(key)
        if got is None:
            got = self._build(day, tod)
            if got is None:
                return None
            with self._lock:
                self._views[key] = got
                while len(self._views) > CACHE_VIEWS:
                    self._views.popitem(last=False)
        d = now_ts - (midnight_ist(got.date) + tod)
        snaps = [Snapshot(s.fetched_at + d, s.data_ts + d,
                          {k: Bus(b.route_id, b.lat, b.lon, b.ts + d) for k, b in s.buses.items()})
                 for s in got._snaps]
        return ReplayView(snaps, got.date)

    def _build(self, day: str, tod: int) -> ReplayView | None:
        date = self.date_for(day)
        path = day_file(self.directory, date)
        if not path.is_file():
            return None
        end = int(midnight_ist(date)) + tod
        start = end - max(HISTORY_STEPS_S) - REPORT_WINDOW_S
        try:
            con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
            try:
                rows = con.execute(
                    "SELECT vehicle_id, lat, lng, route_id, timestamp FROM vehicle_feed "
                    "WHERE timestamp >= ? AND timestamp <= ? AND route_id IS NOT NULL AND vehicle_id IS NOT NULL",
                    (str(start), str(end))).fetchall()
            finally:
                con.close()
        except sqlite3.Error:
            return None
        reports: dict[str, list[tuple[int, int, float, float]]] = {}
        for plate, lat, lng, rid, ts in rows:
            try:
                t, r, la, lo = int(float(ts)), int(float(rid)), float(lat), float(lng)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(la) and math.isfinite(lo) and LAT_RANGE[0] <= la <= LAT_RANGE[1]
                    and LON_RANGE[0] <= lo <= LON_RANGE[1]):
                continue
            bid = hmac.new(self._salt, str(plate).encode(), hashlib.sha256).hexdigest()[:12]
            reports.setdefault(bid, []).append((t, r, la, lo))
        snaps = []
        for step in HISTORY_STEPS_S:
            at = end - step
            buses: dict[str, Bus] = {}
            for bid, lst in reports.items():
                best = None
                for t, r, la, lo in lst:                 # duplicate polls tie on timestamp and collapse here
                    if at - REPORT_WINDOW_S <= t <= at and (best is None or t > best[0]):
                        best = (t, r, la, lo)
                if best:
                    buses[bid] = Bus(best[1], best[2], best[3], float(best[0]))
            snaps.append(Snapshot(float(at), float(at), buses))
        return ReplayView(snaps, date)
