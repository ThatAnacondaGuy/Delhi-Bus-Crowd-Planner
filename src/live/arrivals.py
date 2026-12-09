"""Arrival bands for live buses: project each position onto its route, check it is moving forward toward the
stop, then add the planner's own run times (the Clock's hour factors) from the bus to the stop.

The feed has no stop id, speed or load, so everything here is "position along the route plus our run-time
clock". Bands (not single minutes) use the arrival check on recorded positions (`python -m src.live.backtest`,
five October days, about 29,000 timed arrivals) as their half-width: the 80th-percentile error was 2.3 minutes under
8 minutes out, 4.95 for 8 to 15 and 8.2 for 15 to 30, rounded up to the next half minute. An earlier check
(5 Dec) had found about 16.5 beyond 30. Beyond 30 minutes we do not show a live arrival at all (the stop shows the
timetable instead).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

import numpy as np

from src.live.feed import Bus, LiveCache, Snapshot
from src.routing.planner import _dist_m, _r

PROJECT_MAX_M = 100.0         # a bus farther than this from its route line is not placed on it
TERMINAL_M = 150.0            # within this of the route's first stop: "waiting at the start" unless it has moved
MIN_SPAN_S = 60.0             # history this long is needed to judge movement
MIN_PROGRESS_M = 40.0         # forward progress along the route over that history
MAX_BUS_AGE_S = 300.0         # an older position is not used for minutes
MAX_ETA_MIN = 30.0            # farther out, the backtest error (about 16 min) is too wide to call it an arrival time
# half-width of the band: (eta below this many minutes, 80th-percentile absolute error in the backtest)
BAND_HALF_WIDTH = ((8.0, 2.5), (15.0, 5.0), (30.0, 8.5))
BAND_BEYOND_MIN = 16.5
K = 111_320.0


@dataclass
class Placed:
    s: int            # seq of the stop segment the bus is on (segment ending at 0-based position s - 1)
    f: float          # fraction along that segment, 0..1
    along_m: float    # metres from the route's first stop
    off_m: float      # distance from the route line


class RouteGeom:
    """The route's polyline as flat segment arrays in local metres."""

    def __init__(self, planner, ri: int):
        p, rid = planner, planner.route_ids[ri]
        stops = p.r_stops[ri]
        self.lat0, self.lon0 = float(p.stop_lat[stops[0]]), float(p.stop_lon[stops[0]])
        self.cos = math.cos(math.radians(self.lat0))
        pts: list[tuple[float, float]] = []
        seg_seq: list[int] = []
        for seq in range(2, len(stops) + 1):
            shape = p.shape.get((rid, seq))
            if shape:
                coords = [(float(a), float(b)) for a, b in json.loads(shape[0])]
            else:
                a, b = stops[seq - 2], stops[seq - 1]
                coords = [(float(p.stop_lat[a]), float(p.stop_lon[a])), (float(p.stop_lat[b]), float(p.stop_lon[b]))]
            for (la, lo), (lb, lob) in zip(coords, coords[1:]):
                pts.append((la, lo, lb, lob))
                seg_seq.append(seq)
        self.n = len(stops)
        if not pts:
            self.ax = self.ay = self.bx = self.by = self.ln = self.off = self.cum = np.zeros(0)
            self.seq = np.zeros(0, dtype=np.int64)
            self.stop_len = {}
            self.stop_start: dict[int, float] = {}
            return
        arr = np.asarray(pts)
        self.ay, self.ax = (arr[:, 0] - self.lat0) * K, (arr[:, 1] - self.lon0) * K * self.cos
        self.by, self.bx = (arr[:, 2] - self.lat0) * K, (arr[:, 3] - self.lon0) * K * self.cos
        self.ln = np.hypot(self.bx - self.ax, self.by - self.ay)
        self.seq = np.asarray(seg_seq, dtype=np.int64)
        self.cum = np.r_[0.0, np.cumsum(self.ln)[:-1]]               # metres from route start to each segment start
        self.stop_start = {}
        self.stop_len = {}
        for s in np.unique(self.seq):
            m = self.seq == s
            self.stop_start[int(s)] = float(self.cum[m][0])
            self.stop_len[int(s)] = float(self.ln[m].sum())
        self.off = np.array([self.cum[i] - self.stop_start[int(self.seq[i])] for i in range(len(self.seq))])

    def project(self, lat: float, lon: float) -> Placed | None:
        if not len(self.ln):
            return None
        px, py = (lon - self.lon0) * K * self.cos, (lat - self.lat0) * K
        dx, dy = self.bx - self.ax, self.by - self.ay
        d2 = np.maximum(dx * dx + dy * dy, 1e-9)
        t = np.clip(((px - self.ax) * dx + (py - self.ay) * dy) / d2, 0.0, 1.0)
        dist = np.hypot(self.ax + t * dx - px, self.ay + t * dy - py)
        i = int(np.argmin(dist))
        if dist[i] > PROJECT_MAX_M:
            return None
        s = int(self.seq[i])
        within = float(self.off[i] + t[i] * self.ln[i])
        total = self.stop_len[s]
        return Placed(s, within / total if total > 0 else 0.0, float(self.cum[i] + t[i] * self.ln[i]), float(dist[i]))


def band(eta_min: float) -> tuple[int, int]:
    """(lo, hi) whole minutes around a point estimate; never below 1, never narrower than 1 minute. The half-width
    is the backtest's 80th-percentile error for that distance."""
    hw = next((w for limit, w in BAND_HALF_WIDTH if eta_min < limit), BAND_BEYOND_MIN)
    lo = max(1, _r(eta_min - hw))
    return lo, max(lo + 1, _r(eta_min + hw))


@dataclass
class Arrival:
    eta_min: float            # point estimate, age-corrected
    lo: int
    hi: int
    age_s: float


@dataclass
class Skipped:
    stationary: int = 0
    at_start: int = 0
    off_route: int = 0
    passed: int = 0


class ArrivalEngine:
    def __init__(self, planner):
        self.p = planner
        self._geom: dict[int, RouteGeom] = {}
        self._placed: dict[tuple, Placed | None] = {}
        self._by_route: dict[float, dict[int, list[tuple[str, Bus]]]] = {}

    def geom(self, ri: int) -> RouteGeom:
        g = self._geom.get(ri)
        if g is None:
            g = self._geom[ri] = RouteGeom(self.p, ri)
        return g

    def _route_buses(self, snap: Snapshot) -> dict[int, list[tuple[str, Bus]]]:
        d = self._by_route.get(snap.fetched_at)
        if d is None:
            if len(self._by_route) > 12:
                self._by_route.clear()
            d = {}
            for bid, b in snap.buses.items():
                d.setdefault(b.route_id, []).append((bid, b))
            self._by_route[snap.fetched_at] = d
        return d

    def _place(self, ri: int, snap: Snapshot, bid: str, b: Bus) -> Placed | None:
        key = (ri, snap.fetched_at, bid)
        if key not in self._placed:
            if len(self._placed) > 60_000:
                self._placed.clear()
            self._placed[key] = self.geom(ri).project(b.lat, b.lon)
        return self._placed[key]

    def run_minutes(self, ri: int, bus_seq: int, f: float, target_pos: int, t_min: float) -> float | None:
        """Minutes from a bus on the segment ending at stop position bus_seq - 1 (fraction f along it) to the
        stop at `target_pos`, stepping the hour factor as time advances. None when the bus is already past it."""
        p = self.p
        segs, fac, nr = p.r_segs[ri], p.r_fac[ri], len(p.r_stops[ri])
        e, tgt = bus_seq - 1, target_pos
        if e > tgt:
            if not p.r_ring[ri] or tgt + (nr - 1) > len(segs) - 1:
                return None
            tgt += nr - 1
        if e < 1 or e > len(segs) - 1:
            return None
        t = float(t_min)
        m = (1.0 - f) * segs[e] * fac[int(t // 60) % 24] / 60.0
        t += m
        total = m
        for k in range(e + 1, tgt + 1):
            m = segs[k] * fac[int(t // 60) % 24] / 60.0
            t += m
            total += m
        return total

    def arrivals(self, cache: LiveCache, ri: int, target_pos: int, now_ts: float, now_min: float
                 ) -> tuple[list[Arrival], Skipped]:
        """Live buses of route index `ri` that will still reach the stop at `target_pos`, soonest first."""
        p, skip = self.p, Skipped()
        hist = cache.history()
        if not hist:
            return [], skip
        rid = p.route_ids[ri]
        last = hist[-1]
        stops = p.r_stops[ri]
        first = (float(p.stop_lat[stops[0]]), float(p.stop_lon[stops[0]]))
        out: list[Arrival] = []
        for bid, b in self._route_buses(last).get(rid, []):
            age = max(0.0, now_ts - b.ts)
            if age > MAX_BUS_AGE_S:
                continue
            pl = self._place(ri, last, bid, b)
            if pl is None:
                skip.off_route += 1
                continue
            verdict = self._moving(ri, hist, bid, b, pl)
            at_start = float(_dist_m(first[0], first[1], b.lat, b.lon)) <= TERMINAL_M
            if verdict == "back" or verdict == "still":
                skip.stationary += 1
                continue
            if at_start and verdict != "forward":
                skip.at_start += 1
                continue
            eta = self.run_minutes(ri, pl.s, pl.f, target_pos, now_min)
            if eta is None:
                skip.passed += 1
                continue
            eta = max(0.0, eta - age / 60.0)
            if eta > MAX_ETA_MIN:
                continue
            lo, hi = band(eta)
            out.append(Arrival(eta, lo, hi, age))
        out.sort(key=lambda a: a.eta_min)
        return out, skip

    def _moving(self, ri: int, hist: list[Snapshot], bid: str, b: Bus, pl: Placed) -> str:
        """"forward" (moved along the route), "still", "back", or "unknown" when the history is too short."""
        for snap in hist[:-1]:
            old = snap.buses.get(bid)
            if old is None or old.route_id != b.route_id or b.ts - old.ts < MIN_SPAN_S:
                continue
            was = self._place(ri, snap, bid, old)
            if was is None:
                return "unknown"
            moved = pl.along_m - was.along_m
            total = self.geom(ri).cum[-1] + self.geom(ri).ln[-1] if len(self.geom(ri).ln) else 0.0
            if moved < -0.5 * total and self.p.r_ring[ri]:
                return "forward"                                     # wrapped round a ring
            if moved >= MIN_PROGRESS_M:
                return "forward"
            return "back" if moved <= -MIN_PROGRESS_M else "still"
        return "unknown"
