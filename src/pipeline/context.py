"""Open-data context for each stretch: what OpenStreetMap lists within 400 m ("nearby", never "because").

Run:  python -m src.pipeline.context [--pbf PATH] [--download]
      -> data/processed/stretch_context.json   (aggregate counts per stretch only; no coordinates, no names)

Source: OpenStreetMap, the Delhi (National Capital Territory) extract published by OpenStreetMap France at
https://download.openstreetmap.fr/extracts/asia/india/national_capital_territory_of_delhi-latest.osm.pbf
(about 27 MB; (c) OpenStreetMap contributors, Open Database Licence 1.0, https://www.openstreetmap.org/copyright).
It is downloaded once into data/raw/osm/ (never committed) and read with src/pipeline/osmpbf.py. Overpass was tried
first and refused this machine, so the extract is the fallback.

What is counted (OSM tags, one feature = one count; features of the same kind with the same name within 150 m are
merged, stations within 400 m):
  metro      railway=station with station=subway, subway=yes or a Delhi Metro network/operator
  rail       other railway=station (not metro)
  college    amenity=college or university
  hospital   amenity=hospital
  market     amenity=marketplace, shop=mall or department_store
  office     office=* or building=office
  school     amenity=school
Ways are placed at the centre of their bounding box. Relations (multipolygons) are not read, so a campus mapped only
as a relation is missed: counts are a floor, and OSM is volunteer-mapped and uneven.

A stretch is the line between two consecutive stops of a route. A feature counts for it when it lies within
RADIUS_M of that line. The same feature near two consecutive stretches is counted in both, so counts of different
stretches must not be added together. Only stretches with at least one feature are stored: a missing stretch means
"nothing listed nearby", not "unknown".

`why` text only ever says what is listed nearby. Whether those places make a stretch crowded is a separate question,
and findings.json answers it with a comparison that finds no clear link.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from .findings import BOUNDARY, load_boundary, points_in_rings
from .osmpbf import read_features
from .paths import Paths

RADIUS_M = 400
KM_PER_DEG = 111.32
CATS = ("metro", "rail", "college", "hospital", "market", "office", "school")
SOURCE_URL = ("https://download.openstreetmap.fr/extracts/asia/india/"
              "national_capital_territory_of_delhi-latest.osm.pbf")
LICENCE = "(c) OpenStreetMap contributors, Open Database Licence 1.0 (ODbL), https://www.openstreetmap.org/copyright"
DEFAULT_PBF = Paths.default().repo / "data" / "raw" / "osm" / "delhi.osm.pbf"
FILE_NAME = "stretch_context.json"
MERGE_SAME_NAME_M = 150.0
MERGE_STATION_M = 400.0

# how a stretch is described: fixed order (the places people travel to most come first), at most MAX_SHOWN of them,
# and a category appears only from its minimum count. Team display choices, not measurements.
SHOW_ORDER = ("metro", "rail", "college", "hospital", "market", "office", "school")
MIN_COUNT = {"metro": 1, "rail": 1, "college": 1, "hospital": 1, "market": 1, "office": 5, "school": 2}
MAX_SHOWN = 3
WORDS_EN = {"metro": ("metro station", "metro stations"), "rail": ("railway station", "railway stations"),
            "college": ("college or university", "colleges or universities"), "hospital": ("hospital", "hospitals"),
            "market": ("market or mall", "markets or malls"), "office": ("office", "offices"),
            "school": ("school", "schools")}
# needs native Hindi review before the demo
WORDS_HI = {"metro": "मेट्रो स्टेशन", "rail": "रेलवे स्टेशन", "college": "कॉलेज/विश्वविद्यालय", "hospital": "अस्पताल",
            "market": "बाज़ार/मॉल", "office": "दफ़्तर", "school": "स्कूल"}
PREFIX_EN, PREFIX_HI = "Nearby: ", "आसपास: "
_METRO_NAME = re.compile(r"delhi metro|dmrc|delhi\s+metro rail", re.I)


# ---------------------------------------------------------------- reading OSM

def classify(tags: dict) -> str | None:
    """The category a feature falls in, or None."""
    amen, shop, rail = tags.get("amenity"), tags.get("shop"), tags.get("railway")
    if rail == "station" or (tags.get("public_transport") == "station" and tags.get("subway") == "yes"):
        metro = (tags.get("station") == "subway" or tags.get("subway") == "yes"
                 or bool(_METRO_NAME.search(tags.get("network", "") + " " + tags.get("operator", ""))))
        if metro:
            return "metro"
        if tags.get("station") in ("light_rail", "monorail", "tram") or tags.get("light_rail") == "yes":
            return None                                  # not a railway station for intercity or suburban trains
        return "rail" if rail == "station" else None
    if amen in ("college", "university"):
        return "college"
    if amen == "hospital":
        return "hospital"
    if amen == "marketplace" or shop in ("mall", "department_store"):
        return "market"
    if amen == "school":
        return "school"
    if "office" in tags or tags.get("building") == "office":
        return "office"
    return None


def _wanted(tags: dict) -> bool:
    return classify(tags) is not None


def download_extract(dest: Path = DEFAULT_PBF, url: str = SOURCE_URL, force: bool = False) -> Path:
    """Fetch the extract once. Never overwrites an existing file unless `force`."""
    dest = Path(dest)
    if dest.exists() and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "delhi-crowd-planner-hackathon/1.0"})
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)
    tmp.replace(dest)
    return dest


def _xy(lat, lon, lat0: float):
    return (np.asarray(lon, dtype=float) * KM_PER_DEG * 1000.0 * np.cos(np.radians(lat0)),
            np.asarray(lat, dtype=float) * KM_PER_DEG * 1000.0)


def merge_duplicates(pois: pd.DataFrame) -> pd.DataFrame:
    """One feature per real place: a hospital mapped as a point and as a building, a station as node and platform."""
    if pois.empty:
        return pois
    lat0 = float(pois["lat"].mean())
    x, y = _xy(pois["lat"], pois["lon"], lat0)
    pois = pois.assign(x=x, y=y).reset_index(drop=True)
    keep = np.ones(len(pois), dtype=bool)
    for cat, g in pois.groupby("cat"):
        radius = MERGE_STATION_M if cat in ("metro", "rail") else MERGE_SAME_NAME_M
        named = g[g["name"] != ""]
        for _name, h in named.groupby("name"):
            idx = h.index.to_numpy()
            if len(idx) < 2:
                continue
            hx, hy = h["x"].to_numpy(), h["y"].to_numpy()
            alive = np.ones(len(idx), dtype=bool)
            for a in range(len(idx)):
                if not alive[a]:
                    continue
                d = np.hypot(hx - hx[a], hy - hy[a])
                dup = alive & (d <= radius) & (np.arange(len(idx)) > a)
                keep[idx[dup]] = False
                alive &= ~dup
    return pois[keep].drop(columns=["x", "y"]).reset_index(drop=True)


def load_pois(pbf: Path, boundary: Path = BOUNDARY) -> pd.DataFrame:
    """POIs inside the Delhi boundary: columns cat, lat, lon, name (the name is used to merge duplicates only)."""
    feats = read_features(Path(pbf), _wanted)
    rows = []
    for f in feats:
        t = f["tags"]
        rows.append({"cat": classify(t), "lat": f["lat"], "lon": f["lon"],
                     "name": " ".join((t.get("name:en") or t.get("name") or "").lower().split())})
    df = pd.DataFrame(rows, columns=["cat", "lat", "lon", "name"])
    if df.empty:
        return df
    inside = points_in_rings(df["lon"].to_numpy(), df["lat"].to_numpy(), load_boundary(boundary))
    return merge_duplicates(df[inside].reset_index(drop=True))


# ---------------------------------------------------------------- counting

def count_near_segments(pairs: pd.DataFrame, stops: pd.DataFrame, pois: pd.DataFrame,
                        radius_m: float = RADIUS_M) -> dict[str, list[int]]:
    """{"from>to": [count per category in CATS]} for every stretch with at least one feature within radius_m.

    `pairs` has from_stop_id, to_stop_id; `stops` has stop_id, lat, lon. Distance is point to line segment."""
    if pois.empty or pairs.empty:
        return {}
    lat0 = float(stops["lat"].mean())
    sx, sy = _xy(stops["lat"], stops["lon"], lat0)
    pos = {str(s): (a, b) for s, a, b in zip(stops["stop_id"], sx, sy)}
    px, py = _xy(pois["lat"], pois["lon"], lat0)
    pcat = pois["cat"].map({c: i for i, c in enumerate(CATS)}).to_numpy()
    order = np.argsort(px)
    px, py, pcat = px[order], py[order], pcat[order]
    out: dict[str, list[int]] = {}
    for a, b in zip(pairs["from_stop_id"].astype(str), pairs["to_stop_id"].astype(str)):
        if a not in pos or b not in pos:
            continue
        (x0, y0), (x1, y1) = pos[a], pos[b]
        lo, hi = np.searchsorted(px, [min(x0, x1) - radius_m, max(x0, x1) + radius_m])
        if hi <= lo:
            continue
        qx, qy, qc = px[lo:hi], py[lo:hi], pcat[lo:hi]
        dx, dy = x1 - x0, y1 - y0
        seg2 = dx * dx + dy * dy
        t = np.clip(((qx - x0) * dx + (qy - y0) * dy) / seg2, 0.0, 1.0) if seg2 > 0 else np.zeros(len(qx))
        d = np.hypot(qx - (x0 + t * dx), qy - (y0 + t * dy))
        near = d <= radius_m
        if near.any():
            counts = np.bincount(qc[near], minlength=len(CATS)).tolist()
            out[f"{a}>{b}"] = counts
    return out


def stretch_pairs(canon: pd.DataFrame) -> pd.DataFrame:
    """Every distinct (from stop, to stop) pair of consecutive stops on a route."""
    c = canon.sort_values(["route_id", "seq"])
    nxt = c.groupby("route_id")["stop_id"].shift(-1)
    pairs = pd.DataFrame({"from_stop_id": c["stop_id"].astype(str), "to_stop_id": nxt.astype(str)})
    pairs = pairs[nxt.notna().to_numpy()]
    return pairs.drop_duplicates().reset_index(drop=True)


# ---------------------------------------------------------------- the words

def _phrase(cat: str, n: int) -> str:
    one, many = WORDS_EN[cat]
    return f"{n} {one if n == 1 else many}"


def why_text(counts) -> tuple[str, str] | None:
    """(English, Hindi) description of what is listed nearby, or None when there is nothing worth saying."""
    shown = []
    for cat in SHOW_ORDER:
        n = int(counts[CATS.index(cat)])
        if n >= MIN_COUNT[cat]:
            shown.append((cat, n))
        if len(shown) == MAX_SHOWN:
            break
    if not shown:
        return None
    en = PREFIX_EN + " · ".join(_phrase(c, n) for c, n in shown)
    hi = PREFIX_HI + " · ".join(f"{n} {WORDS_HI[c]}" for c, n in shown)
    return en, hi


class StretchContext:
    """Lookup of the `why` text for a stretch (from stop id, to stop id). Empty when the file is missing."""

    def __init__(self, doc: dict | None = None):
        self.stretches: dict[str, list[int]] = (doc or {}).get("stretches", {})
        self.credit = (doc or {}).get("credit", "")
        self._cache: dict[str, tuple[str, str] | None] = {}

    @classmethod
    def load(cls, processed: Path) -> "StretchContext":
        try:
            doc = json.loads((Path(processed) / FILE_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(doc, dict) or not isinstance(doc.get("stretches"), dict):
            return cls()
        return cls(doc)

    def counts(self, from_stop_id, to_stop_id) -> list[int] | None:
        return self.stretches.get(f"{from_stop_id}>{to_stop_id}")

    def why(self, from_stop_id, to_stop_id) -> tuple[str, str] | None:
        key = f"{from_stop_id}>{to_stop_id}"
        if key not in self._cache:
            c = self.stretches.get(key)
            self._cache[key] = why_text(c) if c else None
        return self._cache[key]

    def fields(self, from_stop_id, to_stop_id) -> dict:
        """{"why", "why_hi"} (both None when nothing is listed nearby), ready to merge into an API object."""
        w = self.why(from_stop_id, to_stop_id)
        return {"why": w[0] if w else None, "why_hi": w[1] if w else None}


# ---------------------------------------------------------------- stage

def build(pois: pd.DataFrame, pairs: pd.DataFrame, stops: pd.DataFrame) -> dict:
    counts = count_near_segments(pairs, stops, pois)
    totals = {c: int((pois["cat"] == c).sum()) for c in CATS}
    return {
        "title": "What OpenStreetMap lists within 400 m of each stretch",
        "wording": "Nearby places only. This is context, not a cause: the comparison in findings.json finds no clear "
                   "link between these places and how crowded a stretch is.",
        "credit": LICENCE, "source": SOURCE_URL, "radius_m": RADIUS_M, "categories": list(CATS),
        "definition": ("Features within 400 m of the line between two consecutive stops. Same-name duplicates are "
                       "merged. Relations are not read, so counts are a floor. Counts of neighbouring stretches "
                       "overlap and must not be added."),
        "pois_in_delhi": totals, "stretches_checked": int(len(pairs)), "stretches_with_any": int(len(counts)),
        "stretches": counts,
    }


def run(paths: Paths | None = None, pbf: Path | None = None, boundary: Path = BOUNDARY,
        download: bool = False) -> dict:
    paths = paths or Paths.from_env()
    pbf = Path(pbf or os.environ.get("OSM_PBF") or DEFAULT_PBF)
    if not pbf.exists():
        if not download:
            raise FileNotFoundError(f"OpenStreetMap extract not found at {pbf}; run with --download "
                                    f"(source {SOURCE_URL}, ODbL) or set OSM_PBF")
        download_extract(pbf)
    canon = pd.read_parquet(Path(paths.processed) / "planner" / "canonical_stops.parquet")
    canon["stop_id"] = canon["stop_id"].astype(str)
    stops = canon.drop_duplicates("stop_id")[["stop_id", "lat", "lon"]]
    doc = build(load_pois(pbf, boundary), stretch_pairs(canon), stops)
    (Path(paths.processed) / FILE_NAME).write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + "\n",
                                                   encoding="utf-8")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="context")
    ap.add_argument("--pbf", default=None)
    ap.add_argument("--download", action="store_true", help="fetch the OSM extract if it is missing")
    args = ap.parse_args(argv)
    doc = run(pbf=args.pbf, download=args.download)
    print(f"context: {doc['stretches_with_any']} of {doc['stretches_checked']} stretches have something listed "
          f"within {doc['radius_m']} m; features {doc['pois_in_delhi']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
