"""The At-my-stop answer: next buses at one stop, live where we have a moving bus, timetable otherwise."""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from src.live.arrivals import ArrivalEngine
from src.live.crowd import CrowdTable
from src.live.feed import LiveCache
from src.live.replay import Replay
from src.live.stopindex import StopIndex
from src.live.timetable import Timetable
from src.routing.hindi import how_sure_hi, notes_hi
from src.routing.planner import DAYS, _hhmm, _parse_depart

IST = timezone(timedelta(hours=5, minutes=30))
LIVE_AT_TOLERANCE_MIN = 5          # a typed time this close to now still gets live buses
MAX_LIVE_PER_ROUTE = 2
MAX_LIVE_ROWS = 30
MAX_TIMETABLE_ROWS = 30
TIMETABLE_HORIZON_MIN = 120        # a scheduled bus later than this is not listed
NIGHT_FROM, NIGHT_TO = 21 * 60, 5 * 60
NEXT_STOPS = 10
CREDIT = "Live positions: Delhi Open Transit Data."
REPLAY_CREDIT = "Recorded positions: Delhi Open Transit Data."


class StopNotFound(KeyError):
    pass


def _how_sure(level: str, evidence: str, stretch: dict | None, live: bool) -> str:
    if level == "no_data" or evidence == "none":
        text = "No usable ticket record for this ride at this hour."
    elif evidence == "firm":
        text = "Seen often in tickets on this ride at this hour."
    elif level == "seats":
        text = "Rough guess: no crowd seen in the tickets, but they are few or too mixed to be sure."
    else:
        text = "Rough guess: the tickets behind it are few or too mixed to be sure."
    if level in ("standing", "crowded") and stretch:
        text += f" Strongest from {stretch['from']} to {stretch['to']}."
    if live and level != "no_data":
        text += " Usual crowding on this ride, not this bus."
    return text


class StopService:
    def __init__(self, planner, planner_dir, processed_dir, cache: LiveCache, ran_share: float | None = None,
                 replay: Replay | None = None, source: str = "auto"):
        self.p = planner
        self.cache = cache
        self.replay = replay
        self.source = source if source in ("otd", "replay", "auto") else "auto"
        self.index = StopIndex(planner)
        self.crowd = CrowdTable(planner, processed_dir / "stretch_crowding.parquet")
        self.table = Timetable(planner, planner_dir / "passings.parquet")
        self.engine = ArrivalEngine(planner)
        self.ran_share = ran_share
        self._lock = threading.Lock()

    # ------------------------------------------------------------ time

    def _when(self, at: str | None, day: str | None):
        now_ts = self.cache.now()
        now = datetime.fromtimestamp(now_ts, IST)
        now_min = now.hour * 60 + now.minute + now.second / 60.0
        today = "weekend" if now.isoweekday() >= 6 else "weekday"
        day = day or today
        if day not in DAYS:
            raise ValueError("day must be weekday or weekend")
        if at is None:
            return now_ts, now, now_min, now_min, day, day == today
        at_min = float(_parse_depart(at))
        live_ok = day == today and abs(at_min - now_min) <= LIVE_AT_TOLERANCE_MIN
        return now_ts, now, now_min, at_min, day, live_ok

    # ------------------------------------------------------------ answer

    def next(self, stop_id: str, route: str | None = None, at: str | None = None, day: str | None = None) -> dict:
        p = self.p
        s = p.stop_idx.get(str(stop_id))
        if s is None or s not in self.index.group_of:
            raise StopNotFound(f"Unknown stop {stop_id}")
        now_ts, now, now_min, at_min, day, live_ok = self._when(at, day)
        feed, status, age, replay_date = self._feed(day, at_min, now_ts, now_min, live_ok)
        if replay_date:                                  # recorded buses at the asked time of day, labelled as such
            now_ts += (at_min - now_min) * 60.0
            now_min, live_ok = at_min, True
        use_live = live_ok and status in ("live", "stale", "replay")
        want = (route or "").strip().upper()
        calls = [(ri, pos) for ri, pos in p.stop_routes[day][s]
                 if pos < len(p.r_stops[ri]) - 1 and (not want or p.r_short[ri].upper().startswith(want))]
        live_rows, tt_rows = [], []
        stationary = at_start = 0
        for ri, pos in sorted(calls, key=lambda x: (p.r_short[x[0]], x[1])):
            got = []
            if use_live:
                with self._lock:
                    got, skip = self.engine.arrivals(feed, ri, pos, now_ts, now_min)
                stationary += skip.stationary
                at_start += skip.at_start
            for a in got[:MAX_LIVE_PER_ROUTE]:
                live_rows.append((a.lo, a.hi, self._row(ri, pos, day, now_min + a.eta_min, "live",
                                                        {"lo_min": a.lo, "hi_min": a.hi}, None)))
            if not got:
                nxt = self.table.next_after(ri, pos, at_min)
                if nxt is not None and nxt - at_min <= TIMETABLE_HORIZON_MIN:
                    tt_rows.append((nxt, p.r_short[ri], self._row(ri, pos, day, nxt, "timetable", None, _hhmm(nxt))))
        live_rows.sort(key=lambda x: (x[0], x[1], x[2]["route"]))
        tt_rows.sort(key=lambda x: (x[0], x[1]))
        rows = [r for *_k, r in live_rows[:MAX_LIVE_ROWS]] + [r for *_k, r in tt_rows[:MAX_TIMETABLE_ROWS]]
        side = self.index.side(s)
        out = {"data_version": p.version,
                "stop": {"stop_id": p.stop_ids[s], "name": p.stop_name[s], "towards": side["towards"]},
                "generated_at": now.isoformat(timespec="seconds"),
                "live": {"status": status, "feed_age_s": age},
                "rows": rows,
                "notes": self._notes(rows, status, age, live_ok, at_min, at is not None, stationary, at_start,
                                     bool(calls), replay_date)}
        out["notes_hi"] = notes_hi(out["notes"])
        if replay_date:
            out["replay_date"] = replay_date
        return out

    def _feed(self, day, at_min, now_ts, now_min, live_ok):
        """(feed, status, feed_age_s, replay_date). LIVE_SOURCE: otd = live feed only; replay = recorded day only;
        auto = live feed, and the recorded day when the live feed gives nothing (error, 401, no data at all)."""
        if self.source != "replay":
            self.cache.refresh()
            status, age = self.cache.status()
            if self.source == "otd" or status != "offline" or self.replay is None:
                return self.cache, status, age, None
        if self.replay is not None:
            sim_ts = now_ts + (at_min - now_min) * 60.0
            view = self.replay.view(day, at_min * 60.0, sim_ts)
            if view is not None and view.latest() is not None and view.latest().buses:
                return view, "replay", None, view.date
        status, age = self.cache.status()
        return self.cache, status, age, None

    def _row(self, ri: int, pos: int, day: str, t_min: float, source: str, eta, time) -> dict:
        p = self.p
        head = self.crowd.headline(ri, pos, t_min, day)
        nr = len(p.r_stops[ri])
        nxt = [p.stop_name[p.r_stops[ri][k if k < nr else k - (nr - 1)]]
               for k in range(pos + 1, min(pos + 1 + NEXT_STOPS, len(p.r_segs[ri])))]
        return {"route": p.r_short[ri], "route_id": int(p.route_ids[ri]), "towards": p.r_last_name[ri],
                "source": source, "eta": eta, "time": time, "level": head["level"], "evidence": head["evidence"],
                "how_sure": _how_sure(head["level"], head["evidence"], head["stretch"], source == "live"),
                "how_sure_hi": how_sure_hi(head["level"], head["evidence"], head["stretch"], source == "live"),
                "next_stops": nxt, **self._why(ri, pos, day, t_min, head["stretch"])}

    def _why(self, ri: int, pos: int, day: str, t_min: float, stretch: dict | None) -> dict:
        """What is listed near the stretch the level is about: the strongest one when there is one, else the first
        stretch of the ride. Always "nearby" wording; None when nothing is listed there."""
        ride = self.crowd.ride(ri, pos, t_min, day)
        if not ride:
            return {"why": None, "why_hi": None}
        seg = ride[0]
        if stretch:
            seg = next((s for s in ride if s["from_name"] == stretch["from"]), seg)
        return self.p.context.fields(seg["from_stop_id"], seg["to_stop_id"])

    def _notes(self, rows, status, age, live_ok, at_min, typed, stationary, at_start, any_calls,
               replay_date=None) -> list[str]:
        notes: list[str] = []
        if replay_date:
            notes.append(f"Replay: real buses recorded on {replay_date}, at the same time of day. "
                         "They are not running now.")
        live_n = sum(r["source"] == "live" for r in rows)
        tt_n = len(rows) - live_n
        if status == "offline":
            notes.append("The live feed is not available right now; these are timetable times only.")
        elif status == "stale":
            notes.append(f"Live positions are about {max(1, round((age or 0) / 60))} min old.")
        if typed and not live_ok and not replay_date:
            notes.append(f"Showing the timetable for {_hhmm(at_min)}; live buses are shown only for the time now.")
        if at_min >= NIGHT_FROM or at_min < NIGHT_TO:
            notes.append("Fewer buses report live at night, and many scheduled night trips do not run; "
                         "timetable rows are marked as such.")
        if live_n:
            notes.append("A live position shows where a bus is, not how full it is. The crowd level is what is "
                         "usual on this ride at this hour.")
            notes.append(REPLAY_CREDIT if replay_date else CREDIT)
        if tt_n:
            share = (f"only about {round(self.ran_share * 10)} in 10 scheduled weekday trips were seen running"
                     if self.ran_share else "many scheduled trips were not seen running")
            notes.append(f"Timetable rows are scheduled times; in October {share}.")
        if stationary or at_start:
            notes.append("Buses waiting at the first stop or not moving are not shown with minutes.")
        if not rows:
            notes.append("No buses found for this stop at this time." if any_calls
                         else "No bus route matches at this stop.")
        return notes

