"""Stop groups ("one place to wait"), their sides, nearest-stop and name search.

A group is the set of stops within GROUP_RADIUS_M of a seed stop that share a normalised name or a base route
number with it (the two sides of a road, or the same stop spelled twice). Each stop id in a group is one side
of the road; its "towards" are the two most common last stops of the routes calling there.
"""
from __future__ import annotations

import difflib
import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from src.routing.planner import DAYS, _dist_m, _norm

GROUP_RADIUS_M = 100.0
NEAR_MAX_M = 2000.0
SEARCH_LIMIT = 8
MAX_EXTRA_WORDS = 3

_BASE = re.compile(r"^[A-Za-z\-]*\d+")


def route_base(short: str) -> str:
    """Route number without the UP/DOWN and letter suffixes: '543ADOWN' -> '543'."""
    m = _BASE.match(re.sub(r"(UP|DOWN)$", "", str(short).strip(), flags=re.I))
    return (m.group(0) if m else str(short)).upper()


@dataclass
class Group:
    id: str
    name: str
    lat: float
    lon: float
    stops: list[int]                                     # planner stop indices, busiest side first
    sides: list[dict] = field(default_factory=list)
    n_routes: int = 0


class StopIndex:
    def __init__(self, planner):
        self.p = planner
        # (route index, 0-based position) of every call from which a rider can board, both day types
        self.serve: dict[int, list[tuple[int, int]]] = {}
        for day in DAYS:
            for s, lst in enumerate(planner.stop_routes[day]):
                for ri, pos in lst:
                    if pos < len(planner.r_stops[ri]) - 1 and (ri, pos) not in self.serve.get(s, ()):
                        self.serve.setdefault(s, []).append((ri, pos))
        self.groups: list[Group] = []
        self.group_of: dict[int, Group] = {}
        self._build()
        self.by_id = {g.id: g for g in self.groups}
        self._s_idx = np.array(sorted(self.group_of), dtype=np.int64)
        self._s_grp = np.array([self.groups.index(self.group_of[i]) for i in self._s_idx], dtype=np.int64) \
            if len(self._s_idx) else np.zeros(0, dtype=np.int64)
        self._names = self._name_index()

    # ------------------------------------------------------------ build

    def _build(self) -> None:
        p = self.p
        bases = {s: {route_base(p.r_short[ri]) for ri, _ in lst} for s, lst in self.serve.items()}
        norm = {s: _norm(p.stop_name[s]) for s in self.serve}
        order = sorted(self.serve, key=lambda s: (-len({ri for ri, _ in self.serve[s]}), p.stop_ids[s]))
        done: set[int] = set()
        for seed in order:
            if seed in done:
                continue
            near = p._within([seed], GROUP_RADIUS_M)
            members = [seed] + sorted((j for j in near if j != seed and j in self.serve and j not in done
                                       and (norm[j] == norm[seed] or bases[j] & bases[seed])),
                                      key=lambda j: (-len({ri for ri, _ in self.serve[j]}), p.stop_ids[j]))
            done.update(members)
            names = Counter(p.stop_name[m] for m in members)
            name = max(names, key=lambda n: (names[n], n == p.stop_name[seed]))
            g = Group(id=f"g{p.stop_ids[seed]}", name=name,
                      lat=float(np.mean(p.stop_lat[members])), lon=float(np.mean(p.stop_lon[members])),
                      stops=members, n_routes=len({ri for m in members for ri, _ in self.serve[m]}))
            g.sides = [self.side(m) for m in members]
            self.groups.append(g)
            for m in members:
                self.group_of[m] = g

    def side(self, s: int) -> dict:
        p = self.p
        lasts = Counter(p.r_last_name[ri] for ri, _ in self.serve.get(s, ()))
        towards = [n for n, _ in sorted(lasts.items(), key=lambda kv: (-kv[1], kv[0]))[:2]]
        routes = sorted({p.r_short[ri] for ri, _ in self.serve.get(s, ())})
        return {"stop_id": p.stop_ids[s], "towards": towards, "routes": routes}

    def _name_index(self) -> list[tuple[str, str, tuple, int]]:
        out = []
        for gi, g in enumerate(self.groups):
            for part in {g.name, *g.name.split("/")}:
                n = _norm(part)
                if n:
                    out.append((n, n.replace(" ", ""), tuple(n.split()), gi))
        return out

    # ------------------------------------------------------------ output

    @staticmethod
    def _json(g: Group, dist: float | None) -> dict:
        return {"group_id": g.id, "name": g.name, "lat": round(g.lat, 6), "lon": round(g.lon, 6),
                "distance_m": None if dist is None else int(round(dist)), "sides": g.sides}

    def near(self, lat: float, lon: float, limit: int = 3) -> list[dict]:
        if not len(self._s_idx):
            return []
        d = _dist_m(lat, lon, self.p.stop_lat[self._s_idx], self.p.stop_lon[self._s_idx])
        best = np.full(len(self.groups), np.inf)
        np.minimum.at(best, self._s_grp, d)
        order = np.argsort(best, kind="stable")
        out = []
        for gi in order[: max(0, int(limit))]:
            if best[gi] > NEAR_MAX_M:
                break
            out.append(self._json(self.groups[int(gi)], float(best[gi])))
        return out

    def search(self, q: str, limit: int = SEARCH_LIMIT) -> list[dict]:
        qn = _norm(q)
        if len(qn) < 2:
            return []
        qc, qt = qn.replace(" ", ""), qn.split()
        qset = set(qt)
        best: dict[int, tuple[int, int]] = {}

        def put(gi, tier, extra):
            if gi not in best or (tier, extra) < best[gi]:
                best[gi] = (tier, extra)

        for nn, nc, toks, gi in self._names:
            if nn == qn or nc == qc:
                put(gi, 0, 0)
            elif len(toks) - len(qt) > MAX_EXTRA_WORDS:
                continue
            elif qset <= set(toks):
                put(gi, 1, len(toks) - len(qt))
            elif all(any(x.startswith(w) for x in toks) for w in qt):
                put(gi, 2, len(toks) - len(qt))
            elif len(qc) >= 4 and qc in nc:
                put(gi, 3, len(nc) - len(qc))
        if not best:
            uniq = {nn: gi for nn, _nc, _t, gi in self._names}
            for nm in difflib.get_close_matches(qn, list(uniq), n=limit, cutoff=0.72):
                for nn, _nc, _t, gi in self._names:
                    if nn == nm:
                        put(gi, 4, int(round((1 - difflib.SequenceMatcher(None, qn, nm).ratio()) * 100)))
        rows = sorted(((t, e, -self.groups[gi].n_routes, self.groups[gi].name, gi) for gi, (t, e) in best.items()))
        return [self._json(self.groups[r[4]], None) for r in rows[: max(0, int(limit))]]
