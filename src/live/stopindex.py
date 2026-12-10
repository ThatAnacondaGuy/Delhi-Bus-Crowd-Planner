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
WHERE_TO_LIMIT = 6              # "Where to?" chips on the stop screen
WHERE_TO_MIN_M = 500.0          # a hub this close is a walk, not a bus ride (planner WALK_ONLY_M)
SIMILAR_LIMIT = 12

_BASE = re.compile(r"^[A-Za-z\-]*\d+")


def route_key(short: str) -> str:
    """A route number without spaces and without the UP/DOWN direction: '543 a up' -> '543A'."""
    return re.sub(r"(UP|DOWN)$", "", re.sub(r"\s+", "", str(short).upper()))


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
    name_hi: str | None = None                           # Devanagari name, only for a hub the stop is named after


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
        self._hub_of_stop: dict[int, int] = {}                 # planner stop -> the hub place it belongs to
        for pid in getattr(planner, "hub_key", {}):
            for s in planner.place_stops.get(pid, ()):
                self._hub_of_stop.setdefault(s, pid)
        self._names = self._name_index()
        self._by_key: dict[str, list[int]] = {}                # route number (no UP/DOWN) -> directions, by name
        for ri in range(planner.n_routes):
            if any(planner._allowed(ri, d) for d in DAYS):
                self._by_key.setdefault(route_key(planner.r_short[ri]), []).append(ri)
        for lst in self._by_key.values():
            lst.sort(key=lambda ri: (planner.r_short[ri], ri))
        self._keys_of_base: dict[str, list[str]] = {}
        for k in self._by_key:
            self._keys_of_base.setdefault(route_base(k), []).append(k)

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
        hub_hi = getattr(self.p, "hub_hi", {})
        for gi, g in enumerate(self.groups):
            parts = {g.name, *g.name.split("/")}
            own = {_norm(x) for x in parts}
            for pid in {self._hub_of_stop[m] for m in g.stops if m in self._hub_of_stop}:
                # a stop in a hub is also found by the hub's Devanagari names; it shows the Hindi name only when the
                # stop is called what the hub is called ("Nehru Place" at Nehru Place, not "Nehru Place Flyover")
                names = hub_hi.get(pid) or []
                parts.update(names)
                if names and own & {_norm(self.p.place_name[pid]), _norm(self.p.hub_key.get(pid, ""))}:
                    g.name_hi = names[0]
            for part in parts:
                n = _norm(part)
                if n:
                    out.append((n, n.replace(" ", ""), tuple(n.split()), gi))
        return out

    # ------------------------------------------------------------ output

    @staticmethod
    def _json(g: Group, dist: float | None) -> dict:
        out = {"group_id": g.id, "name": g.name, "lat": round(g.lat, 6), "lon": round(g.lon, 6),
               "distance_m": None if dist is None else int(round(dist)), "sides": g.sides}
        if g.name_hi:
            out["name_hi"] = g.name_hi
        return out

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

    # ------------------------------------------------------------ where to? and a route's stops

    def where_to(self, stop_id: str, limit: int = WHERE_TO_LIMIT) -> list[dict] | None:
        """Hubs a rider can reach from this stop on one bus: the hubs that the routes boarding here call at later,
        most scheduled trips a day first (a hub served by one rare bus ranks below one served by many). None when the
        stop is unknown. Hubs within walking distance of the stop are left out."""
        p = self.p
        s = p.stop_idx.get(str(stop_id))
        if s is None:
            return None
        here = self._hub_of_stop.get(s)
        reach: dict[int, dict[int, int]] = {}                  # hub -> {route direction: scheduled trips a day}
        for ri, pos in self.serve.get(s, ()):
            seen = set()
            for t in p.r_stops[ri][pos + 1:]:
                pid = self._hub_of_stop.get(t)
                if pid is not None and pid != here and pid not in seen:
                    seen.add(pid)
                    reach.setdefault(pid, {})[ri] = int(p.r_trips[ri])
        out = []
        for pid, dirs in reach.items():
            st = p.place_stops[pid]
            if float(np.min(_dist_m(p.stop_lat[s], p.stop_lon[s], p.stop_lat[st], p.stop_lon[st]))) < WHERE_TO_MIN_M:
                continue
            routes = {route_key(p.r_short[ri]) for ri in dirs}
            trips = sum(dirs.values())
            names = p.hub_hi.get(pid) or []
            row = {"id": f"place:{pid}", "name": p.hub_key[pid], "n_routes": len(routes), "routes": sorted(routes)[:4],
                   "trips_per_day": trips}
            if names:
                row["name_hi"] = names[0]
            out.append((-trips, -len(routes), p.hub_key[pid], row))
        out.sort(key=lambda x: x[:3])
        return [r for *_k, r in out[: max(0, int(limit))]]

    def route_stops(self, q: str) -> dict | None:
        """The stops of a bus number, one entry per direction, in running order. `q` is what a rider types: '578',
        '578up', '543 a'. Without UP or DOWN both directions come back. None when no route has that number."""
        p = self.p
        raw = re.sub(r"\s+", "", str(q)).upper()
        if not raw:
            return None
        key = route_key(raw)
        ris = self._by_key.get(key, [])
        if raw != key:                                             # '578UP': only that direction
            ris = [ri for ri in ris if re.sub(r"\s+", "", p.r_short[ri]).upper() == raw]
        if not ris:
            return None
        routes = []
        for ri in ris:
            stops = p.r_stops[ri]
            routes.append({
                "route": p.r_short[ri], "route_id": p.route_ids[ri], "from": p.stop_name[stops[0]],
                "towards": p.r_last_name[ri], "n_stops": len(stops),
                "stops": [{"seq": i + 1, "stop_id": p.stop_ids[s], "name": p.stop_name[s],
                           "can_board": i < len(stops) - 1} for i, s in enumerate(stops)]})
        return {"route": key, "routes": routes, "similar": self.similar_routes(key)}

    def similar_routes(self, q: str) -> list[str]:
        """Bus numbers that share the typed number's digits (for 'no route 543': 543A ...), best first."""
        key = route_key(re.sub(r"\s+", "", str(q)))
        return sorted(k for k in self._keys_of_base.get(route_base(key), []) if k != key)[:SIMILAR_LIMIT]
