"""Arrival accuracy check: how close are the live arrival ranges to when buses actually reached the stop?

    python -m src.live.backtest [--dates 2026-10-22 2026-10-11] [--stops 25] [--every 15] [--out FILE]

For each recorded GPS day (opened read-only and immutable, never written) and each sample time, the same
`ArrivalEngine` that serves At-my-stop is given the positions recorded up to that time (the same newest-report-per-
vehicle rule and five 30-second snapshots as the replay) and asked, for a sample of stops and the routes through
them, when each shown bus will arrive. The answer is then compared with what the recorded positions show happened
afterwards: the moment that same bus's position along its route reached the stop (linear between two consecutive
reports). Nothing after the prediction time is given to the engine.

What is measured, by how far out the arrival was predicted (under 8, 8 to 15, 15 to 30 minutes, the app's own
distance classes): the error (actual minus predicted, so positive means the bus was later), the share of buses that
arrived inside the range shown to the rider (the shown whole minutes, so an arrival rounding to a shown minute counts
as inside), and the no-show rate: shown buses that never reached the stop within an hour of the prediction.

What it does not measure: buses that arrived but were never shown (a stationary or unplaced bus), and anything for
ring routes. A bus whose reports around the crossing are more than GAP_MAX_S apart cannot be timed and is left out
(counted as "not timed"). The no-show rate also counts a bus that went silent, left the route or ended its trip, so
it is an upper bound on buses that truly skipped the stop. The run-time factors the engine uses were fitted on the
same October days, so this is a check of the method on recorded days, not a fully held-out test.

Plates are replaced by an integer in memory the moment a row is read; the output holds only aggregates.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import statistics
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from src.live.arrivals import BAND_BEYOND_MIN, BAND_HALF_WIDTH, MAX_BUS_AGE_S, ArrivalEngine
from src.live.feed import Bus, Snapshot
from src.live.replay import (DEFAULT_DATES, DEFAULT_DIR, HISTORY_STEPS_S, LAT_RANGE, LON_RANGE, REPORT_WINDOW_S,
                             ReplayView, day_file, midnight_ist)
from src.live.service import MAX_LIVE_PER_ROUTE
from src.pipeline.paths import Paths

DEFAULT_OUT = Paths.default().processed / "arrival_accuracy.json"
HORIZONS = ((0.0, 8.0, "under 8 min"), (8.0, 15.0, "8 to 15 min"), (15.0, 30.0, "15 to 30 min"))
GAP_MAX_S = 240.0             # reports around the crossing farther apart than this: the arrival cannot be timed
WAIT_S = 3600.0               # a shown bus that has not reached the stop this long after the prediction: no-show
RESTART_M = 500.0             # a backwards jump this long along the route means the trip ended and a new one began
FROM_MIN, TO_MIN = 6 * 60, 22 * 60


# ------------------------------------------------------------------ recorded day

@dataclass
class Rows:
    """Reports of the sample routes, sorted by time. `veh` is a per-process integer, never a plate."""
    ts: np.ndarray
    veh: np.ndarray
    route: np.ndarray
    lat: np.ndarray
    lon: np.ndarray

    def __len__(self) -> int:
        return len(self.ts)


def load_rows(path: Path, route_ids, midnight: float) -> Rows:
    """The day's reports on `route_ids` (one full scan of the file, read-only and immutable)."""
    ids = sorted({int(r) for r in route_ids})
    if not ids:
        return Rows(*(np.zeros(0) for _ in range(5)))
    q = ("SELECT vehicle_id, lat, lng, route_id, timestamp FROM vehicle_feed NOT INDEXED "
         f"WHERE route_id IN ({','.join(str(i) for i in ids)})")
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    seen: dict[str, int] = {}
    ts, veh, rt, la, lo = [], [], [], [], []
    try:
        for plate, lat, lng, rid, t in con.execute(q):
            try:
                t_, r_, la_, lo_ = int(float(t)), int(float(rid)), float(lat), float(lng)
            except (TypeError, ValueError):
                continue
            if not (math.isfinite(la_) and math.isfinite(lo_) and LAT_RANGE[0] <= la_ <= LAT_RANGE[1]
                    and LON_RANGE[0] <= lo_ <= LON_RANGE[1]):
                continue
            ts.append(t_), rt.append(r_), la.append(la_), lo.append(lo_)
            veh.append(seen.setdefault(plate, len(seen)))
    finally:
        con.close()
    return make_rows(ts, veh, rt, la, lo, midnight)


def make_rows(ts, veh, rt, la, lo, midnight: float = 0.0) -> Rows:
    ts, veh, rt = np.asarray(ts, dtype=np.int64), np.asarray(veh, dtype=np.int64), np.asarray(rt, dtype=np.int64)
    la, lo = np.asarray(la, dtype=float), np.asarray(lo, dtype=float)
    keep = (ts >= midnight - 1800) & (ts <= midnight + 86400 + 4000)
    ts, veh, rt, la, lo = ts[keep], veh[keep], rt[keep], la[keep], lo[keep]
    o = np.lexsort((rt, veh, ts))                                    # time order; duplicate polls become neighbours
    ts, veh, rt, la, lo = ts[o], veh[o], rt[o], la[o], lo[o]
    if len(ts):
        dup = np.r_[False, (ts[1:] == ts[:-1]) & (veh[1:] == veh[:-1])]
        ts, veh, rt, la, lo = ts[~dup], veh[~dup], rt[~dup], la[~dup], lo[~dup]
    return Rows(ts, veh, rt, la, lo)


def snapshots(rows: Rows, end: float) -> list[Snapshot]:
    """The replay's rule: for each of five instants (oldest first), each vehicle's newest report within
    REPORT_WINDOW_S before it."""
    out = []
    for step in HISTORY_STEPS_S:
        at = end - step
        a, b = np.searchsorted(rows.ts, at - REPORT_WINDOW_S, "left"), np.searchsorted(rows.ts, at, "right")
        buses: dict[str, Bus] = {}
        for i in range(a, b):                                        # time order: the newest report wins
            buses[str(rows.veh[i])] = Bus(int(rows.route[i]), float(rows.lat[i]), float(rows.lon[i]),
                                          float(rows.ts[i]))
        out.append(Snapshot(float(at), float(at), buses))
    return out


class Tracks:
    """Each bus's recorded track along one route: (times, metres along the route), off-route reports dropped."""

    def __init__(self, engine: ArrivalEngine, rows: Rows):
        self.engine, self.rows = engine, rows
        self._cache: dict[int, dict[int, tuple[np.ndarray, np.ndarray]]] = {}

    def of(self, ri: int) -> dict[int, tuple[np.ndarray, np.ndarray]]:
        got = self._cache.get(ri)
        if got is not None:
            return got
        geom = self.engine.geom(ri)
        sel = np.flatnonzero(self.rows.route == int(self.engine.p.route_ids[ri]))
        out: dict[int, tuple[list, list]] = {}
        for i in sel:                                                # already in time order
            pl = geom.project(float(self.rows.lat[i]), float(self.rows.lon[i]))
            if pl is not None:
                t, a = out.setdefault(int(self.rows.veh[i]), ([], []))
                t.append(float(self.rows.ts[i])), a.append(pl.along_m)
        got = self._cache[ri] = {v: (np.asarray(t), np.asarray(a)) for v, (t, a) in out.items()}
        return got


def stop_along(geom, pos: int) -> float | None:
    """Metres along the route to the stop at 0-based position `pos`."""
    if (pos + 2) in geom.stop_start:
        return geom.stop_start[pos + 2]
    if (pos + 1) in geom.stop_start:
        return geom.stop_start[pos + 1] + geom.stop_len[pos + 1]
    return None


def crossing(ts, along, t0: float, target: float, wait_s: float = WAIT_S, gap_max_s: float = GAP_MAX_S):
    """When did a bus at time `t0` reach `target` metres along its route?

    `ts` ascending, `along` the metres along the route at those times. Returns ("arrived", seconds after t0),
    ("not_timed", None) when the reports around the crossing are more than gap_max_s apart, or ("no_show", None)
    when it had not reached the target `wait_s` after t0, or began a new trip first."""
    ts, along = np.asarray(ts, dtype=float), np.asarray(along, dtype=float)
    k0 = int(np.searchsorted(ts, t0, "right")) - 1
    if k0 < 0 or along[k0] >= target:
        return "no_show", None
    prev = k0
    for k in range(k0 + 1, len(ts)):
        if ts[k] > t0 + wait_s:
            break
        a = along[k]
        if a < along[prev] - RESTART_M:
            break
        if a >= target:
            if ts[k] - ts[prev] > gap_max_s:
                return "not_timed", None
            f = (target - along[prev]) / (a - along[prev]) if a > along[prev] else 1.0
            return "arrived", float(ts[prev] + f * (ts[k] - ts[prev]) - t0)
        if a > along[prev]:
            prev = k
    return "no_show", None


# ------------------------------------------------------------------ predictions

@dataclass
class Outcome:
    day_type: str
    eta_min: float
    lo: int
    hi: int
    status: str                       # arrived / not_timed / no_show
    actual_min: float | None = None


def horizon_of(eta_min: float) -> str:
    return next((name for lo, hi, name in HORIZONS if lo <= eta_min < hi), HORIZONS[-1][2])


def inside(o: Outcome) -> bool:
    """Arrived inside the shown range: the rider sees whole minutes, so an actual time that rounds to one of the
    shown minutes counts as inside."""
    return o.lo - 0.5 <= o.actual_min < o.hi + 0.5


def candidates(engine: ArrivalEngine, view: ReplayView, ri: int, pos: int, now_ts: float, now_min: float
               ) -> dict[float, list[str]]:
    """Which bus each predicted time belongs to: the engine's own place-and-run-time steps per bus, so a predicted
    minute value maps back to the bus that produced it (the engine's answer carries no bus id)."""
    out: dict[float, list[str]] = {}
    last = view.latest()
    rid = engine.p.route_ids[ri]
    for bid, b in engine._route_buses(last).get(rid, []):
        age = max(0.0, now_ts - b.ts)
        if age > MAX_BUS_AGE_S:
            continue
        pl = engine._place(ri, last, bid, b)
        if pl is None:
            continue
        eta = engine.run_minutes(ri, pl.s, pl.f, pos, now_min)
        if eta is None:
            continue
        out.setdefault(round(max(0.0, eta - age / 60.0), 9), []).append(bid)
    return out


def run_day(planner, rows: Rows, date: str, day_type: str, pairs, times_min) -> tuple[list[Outcome], dict]:
    """Predict at each time for each (route index, position) and time the outcome. Returns (outcomes, counters)."""
    engine = ArrivalEngine(planner)
    tracks = Tracks(engine, rows)
    mid = midnight_ist(date)
    out: list[Outcome] = []
    n = {"unmatched": 0, "pairs_with_live": set(), "times": len(times_min)}
    for t_min in times_min:
        now_ts = mid + t_min * 60.0
        view = ReplayView(snapshots(rows, now_ts), date)
        if not view.latest() or not view.latest().buses:
            continue
        for ri, pos in pairs:
            got, _skip = engine.arrivals(view, ri, pos, now_ts, float(t_min))
            if not got:
                continue
            cand = candidates(engine, view, ri, pos, now_ts, float(t_min))
            target = stop_along(engine.geom(ri), pos)
            for a in got[:MAX_LIVE_PER_ROUTE]:
                who = cand.get(round(a.eta_min, 9), [])
                if len(who) != 1 or target is None:
                    n["unmatched"] += 1
                    continue
                trk = tracks.of(ri).get(int(who[0]))
                if trk is None:
                    n["unmatched"] += 1
                    continue
                status, secs = crossing(trk[0], trk[1], now_ts, target)
                n["pairs_with_live"].add((ri, pos))
                out.append(Outcome(day_type, a.eta_min, a.lo, a.hi, status,
                                   None if secs is None else secs / 60.0))
    n["pairs_with_live"] = len(n["pairs_with_live"])
    return out, n


# ------------------------------------------------------------------ sample and summary

def day_type_of(date: str) -> str:
    y, m, d = (int(x) for x in date.split("-"))
    return "weekend" if datetime(y, m, d).isoweekday() >= 6 else "weekday"


def sample_pairs(planner, day_type: str, n_stops: int, seed: int, min_routes: int = 3, max_routes_per_stop: int = 12):
    """(route index, position) calls at a seeded random sample of stops served by several routes (ring routes
    and last stops left out)."""
    rnd = random.Random(seed)
    calls = planner.stop_routes[day_type]
    ok = []
    for s, lst in enumerate(calls):
        use = [(ri, pos) for ri, pos in lst if not planner.r_ring[ri] and pos < len(planner.r_stops[ri]) - 1]
        if len({ri for ri, _ in use}) >= min_routes:
            ok.append((s, use))
    rnd.shuffle(ok)
    pairs = []
    for s, use in ok[:n_stops]:
        use = sorted(set(use))
        rnd.shuffle(use)
        pairs += sorted(use[:max_routes_per_stop])
    return pairs


def _pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def _r(x, nd=2):
    return None if x is None else round(float(x), nd)


def summarize_group(os_: list[Outcome]) -> dict:
    timed = [o for o in os_ if o.status == "arrived"]
    miss = [o for o in os_ if o.status == "no_show"]
    err = [o.actual_min - o.eta_min for o in timed]
    absr = [abs(e) for e in err]
    scored = len(timed) + len(miss)
    return {
        "shown": len(os_), "timed": len(timed), "not_timed": sum(o.status == "not_timed" for o in os_),
        "no_show": len(miss), "no_show_rate": _r(len(miss) / scored, 4) if scored else None,
        "inside_shown_range_share": _r(sum(inside(o) for o in timed) / len(timed), 4) if timed else None,
        "median_error_min": _r(statistics.median(err)) if err else None,
        "median_abs_error_min": _r(statistics.median(absr)) if absr else None,
        "p80_abs_error_min": _r(_pct(absr, 0.8)),
        "p90_abs_error_min": _r(_pct(absr, 0.9)),
        "share_later_than_range": _r(sum(o.actual_min >= o.hi + 0.5 for o in timed) / len(timed), 4) if timed else None,
        "share_earlier_than_range": _r(sum(o.actual_min < o.lo - 0.5 for o in timed) / len(timed), 4) if timed else None,
        "mean_range_width_min": _r(statistics.mean(o.hi - o.lo for o in os_)) if os_ else None,
    }


def summarize(outcomes: list[Outcome]) -> dict:
    return {
        "overall": summarize_group(outcomes),
        "by_horizon": [{"band": name, **summarize_group([o for o in outcomes if horizon_of(o.eta_min) == name])}
                       for _lo, _hi, name in HORIZONS],
        "by_day_type": {d: summarize_group([o for o in outcomes if o.day_type == d])
                        for d in sorted({o.day_type for o in outcomes})},
    }


def suggested_half_widths(by_horizon: list[dict]) -> list[float | None]:
    """The 80th-percentile absolute error per horizon class, rounded up to the next half minute: the half-width
    that would put about 80% of timed arrivals inside a symmetric range."""
    return [None if g["p80_abs_error_min"] is None else math.ceil(g["p80_abs_error_min"] * 2) / 2
            for g in by_horizon]


def build_report(outcomes, dates, extras: dict) -> dict:
    s = summarize(outcomes)
    return {
        "what": "Live arrival ranges against when buses actually reached the stop, on recorded GPS days.",
        "method": ("The arrival engine that serves At my stop is given the recorded positions up to each sample time "
                   "and asked when each shown bus will reach a stop; the answer is compared with the time that same "
                   "bus's position along its route reached the stop afterwards. Error is actual minus predicted: "
                   "positive means the bus was later than predicted."),
        "recorded_days": [{"date": d, "day_type": day_type_of(d)} for d in dates],
        **extras,
        "shown_half_widths_min": {"under 8 min": BAND_HALF_WIDTH[0][1], "8 to 15 min": BAND_HALF_WIDTH[1][1],
                                  "15 to 30 min": BAND_HALF_WIDTH[2][1]},
        "suggested_half_widths_min": dict(zip((h[2] for h in HORIZONS), suggested_half_widths(s["by_horizon"]))),
        **s,
        "caveats": [
            "Recorded days only. The run-time factors the engine uses were fitted on the same October days, so this "
            "checks the method on recorded positions, not a fully held-out week.",
            "A shown bus counts as a no-show when it did not reach the stop within an hour. That includes a bus that "
            "went silent, left the route or ended its trip, so the rate is an upper bound on buses that skipped the stop.",
            "Buses that arrived but were never shown with minutes (waiting at the first stop, not moving, off the "
            "route line) are not measured. Ring routes are left out.",
            "A bus whose reports around the crossing are more than four minutes apart cannot be timed and is left out "
            "of the error figures.",
        ],
    }


# ------------------------------------------------------------------ command line

def run(planner, dates, directory, n_stops, every, seed, out: Path | None, progress=None) -> dict:
    times = list(range(FROM_MIN, TO_MIN + 1, every))
    outcomes: list[Outcome] = []
    stats = {"stops_sampled_per_day": n_stops, "sample_every_min": every, "sample_from": "06:00", "sample_to": "22:00",
             "pairs_with_live_bus": 0, "unmatched": 0}
    for date in dates:
        path = day_file(directory, date)
        if not path.is_file():
            raise FileNotFoundError(f"no recorded day at {path}")
        dt = day_type_of(date)
        pairs = sample_pairs(planner, dt, n_stops, seed)
        if progress:
            progress(f"{date} ({dt}): {len(pairs)} stop-route calls, reading the day ...")
        rows = load_rows(path, {int(planner.route_ids[ri]) for ri, _ in pairs}, midnight_ist(date))
        o, n = run_day(planner, rows, date, dt, pairs, times)
        if progress:
            progress(f"  {len(rows)} reports, {len(o)} predictions scored")
        outcomes += o
        stats["pairs_with_live_bus"] += n["pairs_with_live"]
        stats["unmatched"] += n["unmatched"]
    doc = build_report(outcomes, dates, stats)
    if out is not None:
        Path(out).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="backtest", description=__doc__.splitlines()[0])
    ap.add_argument("--dates", nargs="+", default=list(dict.fromkeys(DEFAULT_DATES.values())),
                    help="recorded days (YYYY-MM-DD); default the replay's weekday and weekend days")
    ap.add_argument("--dir", default=str(DEFAULT_DIR), help="folder of bus_movements_YYYY_MM_DD.db files")
    ap.add_argument("--stops", type=int, default=25, help="stops sampled per day")
    ap.add_argument("--every", type=int, default=15, help="minutes between sample times")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args(argv)
    from src.routing.planner import Planner
    planner = Planner.load(Paths.from_env())
    doc = run(planner, a.dates, Path(a.dir), a.stops, a.every, a.seed, Path(a.out), progress=print)
    o = doc["overall"]
    print(f"scored {o['timed']} arrivals: inside the shown range {o['inside_shown_range_share']}, "
          f"median abs error {o['median_abs_error_min']} min, no-show rate {o['no_show_rate']}")
    for g in doc["by_horizon"]:
        print(f"  {g['band']:>13}: n={g['timed']:5d} inside={g['inside_shown_range_share']} "
              f"p80 abs err={g['p80_abs_error_min']} min  (shown half-width {doc['shown_half_widths_min'][g['band']]})")
    print("suggested half-widths:", doc["suggested_half_widths_min"], f"beyond 30 min: {BAND_BEYOND_MIN}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
