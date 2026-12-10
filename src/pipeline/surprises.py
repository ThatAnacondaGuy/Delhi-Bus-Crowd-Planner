"""Surprising findings: does rain, a festival day, a hospital or a metro station go with more crowding?

Run: python -m src.pipeline.surprises [--fetch-weather]  -> merges `surprises` into data/processed/findings.json

Every result is one of three words and none is a cause:
  clear      the comparison shows a difference that is large enough to matter and not explained by chance alone
  weak       there is a hint (a difference that is small, or too uncertain), worth watching but not worth a claim
  no effect  no difference we can detect with this sample. This does NOT prove there is none; the sample size is shown.
The rules below were fixed before any result was read (team parameters, not measurements):
  * Hour comparisons (rain): the log ratio of each rainy weekday hour to the average dry weekday hour at the same time
    of day; the 95% range comes from resampling whole days (a Poisson bootstrap, seed 7, 4000 draws), because rain
    hours of one day are not independent. "clear" needs the range to exclude 0, an effect of at least 5%, and at
    least 5 rainy days; "weak" is the range excluding 0, or an effect of at least 5%; otherwise "no effect".
  * Whole-day comparisons (festival days, heavy-rain days): there are only a few such days, so no interval is
    claimed. "clear" = every such day lies outside the min-max range of ordinary weekdays on the same side, and the
    mean differs by at least 10%; "weak" = the mean differs by at least 5%; otherwise "no effect".
  * Nearby places (a place within 400 m of the stretch): the share of weekday peak-hour stretch-windows (08:00-10:00
    and 17:00-20:00) that our table rates "crowded", among those it can rate, for stretches with the place nearby
    against those without. Difference in percentage points; the 95% range comes from resampling stretches (Poisson
    bootstrap, seed 7, 2000 draws). "clear" = the range excludes 0 and the gap is at least 2 points; "weak" = the
    range excludes 0 (a smaller gap) or the gap is at least 2 points; otherwise "no effect". No adjustment is made
    for route, time of day or stop spacing.
Data: ONDC app tickets (about 2.3% of riders) counted by hour in IST; Open-Meteo archive hourly precipitation for one
point in central Delhi (CC BY 4.0, non-commercial); our own stretch_crowding table and OpenStreetMap places
(stretch_context.json). Riders per bus is app riders per bus that sold at least one app ticket that hour: a bus with
no app ticket is not counted, so it is a measure of busyness among buses seen, not of crowding on board.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .config import EXCLUDED_DATES, EXCLUDED_WINDOWS, TZ
from .paths import Paths

WEATHER_URL = ("https://archive-api.open-meteo.com/v1/archive?latitude=28.61&longitude=77.21&start_date=2026-10-01"
               "&end_date=2026-10-31&hourly=precipitation&timezone=Asia%2FKolkata")
WEATHER_FILE = "open-meteo-archive_2026-10_delhi.json"
WEATHER_CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0), https://open-meteo.com/ (ERA5 reanalysis, hourly precipitation)."
OSM_CREDIT = "(c) OpenStreetMap contributors, ODbL."
RAIN_MM = 1.0                      # a rainy hour has at least this much precipitation
HEAVY_DAY_MM = 15.0                # a heavy-rain day has at least this much precipitation over the local day
HOURS = range(6, 22)               # service hours compared: 06:00 to 21:59
DAY_HOURS = range(6, 19)           # hours used for whole-day comparisons: 06:00 to 18:59 (clear of the 29 Oct evening hole)
MIN_RAIN_DAYS = 5
HOUR_EFFECT, DAY_CLEAR, DAY_WEAK = 0.05, 0.10, 0.05
POI_GAP_PP = 2.0
PEAK_WINDOWS = ((480, 600), (1020, 1200))     # window start minutes: 08:00-10:00 and 17:00-20:00
BOOT_HOURS, BOOT_POI, SEED = 4000, 2000, 7
FESTIVAL_NAMES = {"2026-10-02": "2 Oct (Gandhi Jayanti, public holiday)", "2026-10-20": "20 Oct (Dussehra)"}
POI_TITLE = {"hospital": "a hospital", "metro": "a metro station", "college": "a college or university",
             "market": "a market or mall", "rail": "a railway station", "office": "an office", "school": "a school"}
POI_ORDER = ("hospital", "metro", "college", "market", "rail", "office", "school")


# ---------------------------------------------------------------- inputs

def fetch_weather(dest: Path, url: str = WEATHER_URL) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "delhi-crowd-planner-hackathon/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    json.loads(data)                                       # refuse to save something that is not JSON
    dest.write_bytes(data)
    return dest


def load_weather(path: Path) -> pd.DataFrame:
    h = json.loads(Path(path).read_text(encoding="utf-8"))["hourly"]
    t = pd.to_datetime(h["time"])
    return pd.DataFrame({"date": t.date, "hour": t.hour, "precip": pd.to_numeric(pd.Series(h["precipitation"]),
                                                                                  errors="coerce").to_numpy()})


def ticket_hours(path: Path) -> pd.DataFrame:
    """App riders and distinct buses with a ticket, per IST date and hour. Plates are counted, never kept."""
    t = pd.read_parquet(path, columns=["created_at", "passenger_count", "vehicle_number"])
    d = t["created_at"].dt.tz_convert(TZ)
    t = t.assign(date=d.dt.date, hour=d.dt.hour)
    g = t.groupby(["date", "hour"]).agg(riders=("passenger_count", "sum"), buses=("vehicle_number", "nunique"))
    return g.reset_index()


def hour_table(tickets: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    hh = tickets.merge(weather, on=["date", "hour"], how="left")
    hh["precip"] = hh["precip"].fillna(0.0)
    hh = hh.sort_values(["date", "hour"]).reset_index(drop=True)
    prev = hh.groupby("date")["precip"].shift(1).fillna(0.0)
    hh["dry"] = (hh["precip"] <= 0) & (prev <= 0)
    hh["rain"] = hh["precip"] >= RAIN_MM
    start = pd.to_datetime(hh["date"].astype(str)) + pd.to_timedelta(hh["hour"], unit="h")
    hole = np.zeros(len(hh), dtype=bool)
    for a, b in EXCLUDED_WINDOWS:
        a0, b0 = pd.Timestamp(a.replace(tzinfo=None)), pd.Timestamp(b.replace(tzinfo=None))
        hole |= ((start < b0) & (start + pd.Timedelta(hours=1) > a0)).to_numpy()
    hh["hole"] = hole
    hh["weekday"] = pd.to_datetime(hh["date"].astype(str)).dt.day_of_week < 5
    hh["excluded"] = hh["date"].astype(str).isin(EXCLUDED_DATES)
    hh["rpb"] = hh["riders"] / hh["buses"].where(hh["buses"] > 0)
    return hh


# ---------------------------------------------------------------- statistics

def poisson_boot(weights_fn, n_clusters: int, draws: int, seed: int = SEED) -> np.ndarray:
    """`weights_fn(w)` evaluated for `draws` Poisson(1) weight vectors over the clusters."""
    rng = np.random.default_rng(seed)
    return np.array([weights_fn(rng.poisson(1.0, n_clusters).astype(float)) for _ in range(draws)])


def hour_verdict(est: float, lo: float, hi: float, n_days: int) -> str:
    excludes = lo > 0 or hi < 0
    if excludes and abs(est) >= HOUR_EFFECT and n_days >= MIN_RAIN_DAYS:
        return "clear"
    if excludes or abs(est) >= HOUR_EFFECT:
        return "weak"
    return "no effect"


def day_verdict(case: list[float], base: list[float]) -> tuple[str, float]:
    """(verdict, mean difference as a fraction of the ordinary-day mean) for whole days against ordinary days."""
    m = float(np.mean(base))
    diff = float(np.mean(case)) / m - 1.0
    lo, hi = min(base), max(base)
    outside_same_side = all(c < lo for c in case) or all(c > hi for c in case)
    if outside_same_side and abs(diff) >= DAY_CLEAR:
        return "clear", diff
    if abs(diff) >= DAY_WEAK:
        return "weak", diff
    return "no effect", diff


def gap_verdict(gap: float, lo: float, hi: float) -> str:
    excludes = lo > 0 or hi < 0
    if excludes and abs(gap) >= POI_GAP_PP:
        return "clear"
    if excludes or abs(gap) >= POI_GAP_PP:
        return "weak"
    return "no effect"


def _pct(x: float) -> str:
    return f"{x * 100:+.0f}%"


def _word(result: str) -> str:
    return {"clear": "a clear difference", "weak": "a weak hint", "no effect": "no effect we can detect"}[result]


# ---------------------------------------------------------------- the comparisons

def rain_hours(hh: pd.DataFrame) -> list[dict]:
    ok = hh[hh["weekday"] & ~hh["excluded"] & ~hh["hole"] & hh["hour"].isin(list(HOURS)) & hh["buses"].gt(0)]
    base = ok[ok["dry"]].groupby("hour")[["riders", "rpb"]].mean()
    rain = ok[ok["rain"] & ok["hour"].isin(base.index)].copy()
    out = []
    if rain.empty:
        return out
    days = sorted(rain["date"].unique())
    for key, label, noun in (("riders", "app riders", "app riders"), ("rpb", "app riders per bus", "app riders per bus")):
        lr = np.log(rain[key].to_numpy() / base.loc[rain["hour"], key].to_numpy())
        rain["lr"] = lr
        per_day = rain.groupby("date")["lr"].agg(["sum", "count"]).loc[days]
        s, c = per_day["sum"].to_numpy(float), per_day["count"].to_numpy(float)
        est = float(s.sum() / c.sum())
        boots = poisson_boot(lambda w: (w * s).sum() / max((w * c).sum(), 1.0), len(days), BOOT_HOURS)
        lo, hi = np.exp(np.percentile(boots, [2.5, 97.5])) - 1.0
        e = float(np.exp(est) - 1.0)
        result = hour_verdict(e, float(lo), float(hi), len(days))
        out.append({
            "id": f"rain_{key}", "group": "rain",
            "title": f"Rain and {noun}",
            "result": result, "estimate_pct": round(e * 100, 1), "ci_low_pct": round(float(lo) * 100, 1),
            "ci_high_pct": round(float(hi) * 100, 1),
            "sample": {"rainy_hours": int(len(rain)), "rainy_days": len(days),
                       "dry_hours": int(ok["dry"].sum())},
            "text": (f"In the {len(rain)} weekday hours with at least {RAIN_MM:g} mm of rain (on {len(days)} days), "
                     f"{label} were {_pct(e)} against dry weekday hours at the same time of day "
                     f"(95% range {_pct(lo)} to {_pct(hi)}): {_word(result)}."),
            "method": "Each rainy hour against the average dry hour at the same time of day; range by resampling days.",
            "caveat": ("App tickets only (about 2.3% of riders); few rainy days; one weather point for all of Delhi; "
                       "no control for day of week. Bus counts are buses with an app ticket that hour."),
        })
    return out


def _day_table(hh: pd.DataFrame, hours) -> pd.DataFrame:
    sel = hh[hh["hour"].isin(list(hours))]
    g = sel.groupby("date").agg(riders=("riders", "sum"), bus_hours=("buses", "sum"), n=("hour", "nunique"),
                                hole=("hole", "any"))
    g["rain_mm"] = hh.groupby("date")["precip"].sum()                    # the whole local day, 00:00-23:59
    g = g[g["n"] == len(list(hours))].copy()
    g["rpb"] = g["riders"] / g["bus_hours"].where(g["bus_hours"] > 0)
    d = pd.to_datetime(pd.Series(g.index.astype(str), index=g.index))
    g["weekday"] = d.dt.day_of_week < 5
    g["excluded"] = g.index.astype(str).isin(EXCLUDED_DATES)
    return g


def whole_days(hh: pd.DataFrame) -> list[dict]:
    g = _day_table(hh, DAY_HOURS)
    ordinary = g[g["weekday"] & ~g["excluded"] & ~g["hole"] & (g["rain_mm"] < RAIN_MM)]
    out = []
    fest = g[g["excluded"] & ~g["hole"] & g["weekday"]]
    heavy = g[g["weekday"] & ~g["excluded"] & ~g["hole"] & (g["rain_mm"] >= HEAVY_DAY_MM)]
    hours_txt = f"{DAY_HOURS.start:02d}:00-{DAY_HOURS.stop - 1:02d}:59"
    for gid, days, what, names in (("festival", fest, "Festival and holiday days", FESTIVAL_NAMES),
                                   ("heavy_rain", heavy, "Heavy-rain days", {})):
        if days.empty or len(ordinary) < 5:
            continue
        for key, label in (("riders", "app riders"), ("rpb", "app riders per bus")):
            case, base = [float(v) for v in days[key]], [float(v) for v in ordinary[key]]
            result, diff = day_verdict(case, base)
            shown = ", ".join(names.get(str(d), str(d)) for d in days.index) if names else \
                ", ".join(f"{pd.Timestamp(str(d)):%-d %b} ({r:.0f} mm)" for d, r in zip(days.index, days["rain_mm"]))
            out.append({
                "id": f"{gid}_{key}", "group": gid, "title": f"{what} and {label}",
                "result": result, "estimate_pct": round(diff * 100, 1), "ci_low_pct": None, "ci_high_pct": None,
                "sample": {"days": int(len(days)), "ordinary_days": int(len(ordinary)),
                           "days_listed": [str(d) for d in days.index]},
                "text": (f"{what} ({shown}) had {label} {_pct(diff)} against {len(ordinary)} ordinary dry weekdays "
                         f"({hours_txt}); " + ("every one of these days lay outside the range of the ordinary weekdays"
                                               if result == "clear" else
                                               "not every one of these days lay outside the range of the ordinary weekdays")
                         + f": {_word(result)}."),
                "method": "Mean of the listed days against the mean of ordinary dry weekdays; no interval (too few days).",
                "caveat": ("App tickets only; " + ("two days; the calendar lists only these two festival days, "
                                                    "while Navratri and other days were not marked. " if gid == "festival"
                                                    else "few days. ") + "Not a cause."),
            })
    return out


def nearby_places(crowd: pd.DataFrame, ctx: dict, inside: set[str]) -> list[dict]:
    """crowd: weekday stretch-windows with from_stop_id, to_stop_id, window_start_min, level (after the evidence
    mask). ctx: stretch_context.json. inside: stops inside the Delhi boundary."""
    cats = list(ctx["categories"])
    c = crowd[crowd["window_start_min"].between(PEAK_WINDOWS[0][0], PEAK_WINDOWS[0][1] - 1)
              | crowd["window_start_min"].between(PEAK_WINDOWS[1][0], PEAK_WINDOWS[1][1] - 1)]
    c = c[c["level"].isin(("seats", "standing", "crowded"))]
    key = c["from_stop_id"].astype(str) + ">" + c["to_stop_id"].astype(str)
    both_in = c["from_stop_id"].astype(str).isin(inside) & c["to_stop_id"].astype(str).isin(inside)
    c = c[both_in.to_numpy()]
    key = key[both_in.to_numpy()]
    per = pd.DataFrame({"key": key.to_numpy(), "crowded": (c["level"] == "crowded").to_numpy().astype(float)})
    per = per.groupby("key").agg(crowded=("crowded", "sum"), shown=("crowded", "size"))
    counts = {k: v for k, v in ctx["stretches"].items() if k in per.index}
    out = []
    for cat in POI_ORDER:
        if cat not in cats:
            continue
        j = cats.index(cat)
        near = per.index.map(lambda k: (counts.get(k, [0] * len(cats))[j] > 0)).to_numpy(bool)
        if near.sum() < 10 or (~near).sum() < 10:
            continue
        cr, sh = per["crowded"].to_numpy(float), per["shown"].to_numpy(float)

        def gap(w, near=near, cr=cr, sh=sh):
            a = (w * cr * near).sum() / max((w * sh * near).sum(), 1.0)
            b = (w * cr * ~near).sum() / max((w * sh * ~near).sum(), 1.0)
            return 100.0 * (a - b)

        est = gap(np.ones(len(per)))
        lo, hi = np.percentile(poisson_boot(gap, len(per), BOOT_POI), [2.5, 97.5])
        result = gap_verdict(est, float(lo), float(hi))
        a, b = 100 * cr[near].sum() / sh[near].sum(), 100 * cr[~near].sum() / sh[~near].sum()
        out.append({
            "id": f"near_{cat}", "group": "nearby_places", "title": f"Stretches with {POI_TITLE[cat]} nearby",
            "result": result, "estimate_pp": round(est, 1), "ci_low_pp": round(float(lo), 1),
            "ci_high_pp": round(float(hi), 1),
            "sample": {"stretches_with": int(near.sum()), "stretches_without": int((~near).sum()),
                       "stretch_windows_with": int(sh[near].sum()), "stretch_windows_without": int(sh[~near].sum())},
            "text": (f"Weekday peak hours: {a:.1f}% of rated stretch-windows are crowded where {POI_TITLE[cat]} is "
                     f"within 400 m ({int(near.sum()):,} stretches), against {b:.1f}% without ({int((~near).sum()):,} "
                     f"stretches): a gap of {est:+.1f} points (95% range {lo:+.1f} to {hi:+.1f}), {_word(result)}"
                     + (", and if anything in the other direction (fewer crowded, not more)." if est < 0 and result != "no effect"
                        else ".")),
            "method": "Share of rated peak-hour stretch-windows rated crowded, with against without; range by resampling stretches.",
            "caveat": ("OpenStreetMap lists are uneven; no adjustment for route, time of day or stop spacing; "
                       "nearby is not a cause."),
        })
    return out


# ---------------------------------------------------------------- stage

def compute(paths: Paths, weather_path: Path | None = None) -> dict:
    from .findings import load_boundary, points_in_rings        # local import: findings imports this module's result
    from src.routing.evidence_mask import mask_frame
    proc = Path(paths.processed)
    weather_path = Path(weather_path or paths.repo / "data" / "raw" / "weather" / WEATHER_FILE)
    items: list[dict] = []
    notes: list[str] = []
    tickets_path = proc / "resolved_tickets.parquet"
    if weather_path.exists() and tickets_path.exists():
        hh = hour_table(ticket_hours(tickets_path), load_weather(weather_path))
        items += rain_hours(hh) + whole_days(hh)
    else:
        notes.append("Rain and festival comparisons were not run: the Open-Meteo file or the ticket table is missing.")
    ctx_path, crowd_path = proc / "stretch_context.json", proc / "stretch_crowding.parquet"
    if ctx_path.exists() and crowd_path.exists():
        ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
        crowd = pd.read_parquet(crowd_path, columns=["from_stop_id", "to_stop_id", "day_type", "window_start_min",
                                                     "tickets", "buses", "level", "evidence"])
        crowd = mask_frame(crowd[crowd["day_type"] == "weekday"])
        canon = pd.read_parquet(proc / "planner" / "canonical_stops.parquet", columns=["stop_id", "lat", "lon"])
        canon = canon.drop_duplicates("stop_id")
        ok = points_in_rings(canon["lon"].to_numpy(float), canon["lat"].to_numpy(float), load_boundary())
        items += nearby_places(crowd, ctx, set(canon.loc[ok, "stop_id"].astype(str)))
    else:
        notes.append("Nearby-place comparisons were not run: stretch_context.json is missing.")
    return {
        "title": "Surprising findings: what goes with more crowding, and what does not",
        "rules": ("clear = a large, reliable difference; weak = a hint, not a claim; no effect = no difference we can "
                  "detect with this sample (not proof of none). None of these says why."),
        "credit": [WEATHER_CREDIT, OSM_CREDIT],
        "results": items, "notes": notes,
        "counts": {w: sum(1 for i in items if i["result"] == w) for w in ("clear", "weak", "no effect")},
    }


def merge_into_findings(paths: Paths, surprises: dict) -> Path:
    p = Path(paths.processed) / "findings.json"
    doc = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    doc["surprises"] = surprises
    p.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="surprises")
    ap.add_argument("--fetch-weather", action="store_true", help="download the Open-Meteo October file if missing")
    ap.add_argument("--weather", default=None)
    args = ap.parse_args(argv)
    paths = Paths.from_env()
    wp = Path(args.weather or paths.repo / "data" / "raw" / "weather" / WEATHER_FILE)
    if args.fetch_weather and not wp.exists():
        fetch_weather(wp)
    doc = compute(paths, wp)
    merge_into_findings(paths, doc)
    for r in doc["results"]:
        print(f"{r['result']:>9}  {r['id']}: {r['text']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
