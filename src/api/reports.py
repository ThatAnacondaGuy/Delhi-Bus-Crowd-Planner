"""One-tap rider crowd reports: POST /v1/reports and GET /v1/reports/summary.

A report is "seats", "standing" or "packed" for one route at one stop, sent from the At-my-stop screen. Reports are
shown separately as "Rider reports (not in the model)": they never change a crowding level, a plan or any file the
model reads.

Storage is one SQLite file at DATA_DIR/../local/reports.sqlite (git-ignored, never bundled). The Hugging Face Space
disk is ephemeral, so reports there last only until the Space restarts or is rebuilt; the responses say so.
Privacy: the client address is never stored. A keyed hash of it (key kept in the same file, mixed with the day)
is stored only to rate-limit, so the hash cannot be matched across days. No other client detail is kept.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Callable, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter()
IST = timezone(timedelta(hours=5, minutes=30))
LEVELS = ("seats", "standing", "packed")
STOP_RE = r"^[A-Za-z0-9_.\-]{1,40}$"
# real route short names include _ ( ) + . / and spaces and run to ~80 characters (e.g. "D-1101(+)UP", "985_DOWN");
# the planner check in _known() decides whether the route really calls at the stop
ROUTE_RE = r"^[A-Za-z0-9_()+./ \-]{1,80}$"
LABEL = "Rider reports (not in the model)"
STORAGE_NOTE = "Kept on this server only, and may be cleared when it restarts."
PER_CLIENT_PER_HOUR = 12           # reports from one client in any 60 minutes
SAME_BUS_GAP_S = 600               # one client may report the same stop and route once in this long
DAILY_CAP = 20000                  # all clients together, per day: bounds the file


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stop_id: str = Field(pattern=STOP_RE)
    route: str = Field(pattern=ROUTE_RE)
    level: Literal["seats", "standing", "packed"]


class SummaryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stop_id: str = Field(pattern=STOP_RE)
    route: str | None = Field(None, pattern=ROUTE_RE)


class RateLimited(Exception):
    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.message, self.retry_after = message, retry_after


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d")


class ReportStore:
    def __init__(self, path: str | Path, now: Callable[[], float] = time.time):
        self.path = Path(path)
        self.now = now
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = self._con()
        try:
            con.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v BLOB)")
            con.execute("""CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, day TEXT NOT NULL, stop_id TEXT NOT NULL,
                route TEXT NOT NULL, level TEXT NOT NULL, client TEXT NOT NULL)""")
            con.execute("CREATE INDEX IF NOT EXISTS reports_stop ON reports (stop_id, route, day)")
            con.execute("CREATE INDEX IF NOT EXISTS reports_client ON reports (client, ts)")
            con.execute("INSERT OR IGNORE INTO meta (k, v) VALUES ('key', ?)", (secrets.token_bytes(32),))
            con.commit()
            self._key = bytes(con.execute("SELECT v FROM meta WHERE k = 'key'").fetchone()[0])
        finally:
            con.close()

    def _con(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    def client_hash(self, ip: str, day: str) -> str:
        return hmac.new(self._key, f"{day}|{ip}".encode(), hashlib.sha256).hexdigest()[:24]

    def add(self, ip: str, stop_id: str, route: str, level: str) -> int:
        """Store one report and return today's count for that stop and route. Raises RateLimited."""
        t = float(self.now())
        day = _day(t)
        who = self.client_hash(ip, day)
        with self._lock:
            con = self._con()
            try:
                if con.execute("SELECT count(*) FROM reports WHERE day = ?", (day,)).fetchone()[0] >= DAILY_CAP:
                    raise RateLimited("Too many reports today; try again tomorrow.", 3600)
                recent = con.execute("SELECT count(*), min(ts) FROM reports WHERE client = ? AND ts > ?",
                                     (who, t - 3600)).fetchone()
                if recent[0] >= PER_CLIENT_PER_HOUR:
                    raise RateLimited("Too many reports from this device; try again later.",
                                      max(1, int(recent[1] + 3600 - t)))
                last = con.execute("SELECT max(ts) FROM reports WHERE client = ? AND stop_id = ? AND route = ?",
                                   (who, stop_id, route)).fetchone()[0]
                if last is not None and t - last < SAME_BUS_GAP_S:
                    raise RateLimited("You already reported this route at this stop a moment ago.",
                                      max(1, int(last + SAME_BUS_GAP_S - t)))
                con.execute("INSERT INTO reports (ts, day, stop_id, route, level, client) VALUES (?,?,?,?,?,?)",
                            (t, day, stop_id, route, level, who))
                con.commit()
                return con.execute("SELECT count(*) FROM reports WHERE day = ? AND stop_id = ? AND route = ?",
                                   (day, stop_id, route)).fetchone()[0]
            finally:
                con.close()

    def summary(self, stop_id: str, route: str | None) -> dict:
        day = _day(float(self.now()))
        sql = "SELECT level, count(*), max(ts) FROM reports WHERE day = ? AND stop_id = ?"
        args: list = [day, stop_id]
        if route:
            sql += " AND route = ? COLLATE NOCASE"
            args.append(route)
        with self._lock:
            con = self._con()
            try:
                rows = con.execute(sql + " GROUP BY level", args).fetchall()
            finally:
                con.close()
        by = {lv: 0 for lv in LEVELS}
        last = None
        for lv, n, mx in rows:
            by[lv] = int(n)
            last = mx if last is None else max(last, mx)
        return {"count": sum(by.values()), "by_level": by,
                "last_at": None if last is None else datetime.fromtimestamp(last, IST).isoformat(timespec="seconds"),
                "day": day, "scope": "today", "label": LABEL, "note": STORAGE_NOTE}


def _addr(text: str):
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    """The address the rate limits are keyed on.

    X-Forwarded-For is believed only when the socket peer is itself a proxy on a private network (not a public address
    and not loopback), otherwise any client could rotate the header to dodge the limits. Then the entries are read from
    the right, skipping private hops, and the first public one is the client: entries added by a caller on the left
    cannot override it, and an extra internal proxy hop does not collapse everyone into one bucket.
    REPORTS_TRUST_XFF=1 always believes the header's last entry (when the host's proxy is known to set it); 0 never does.
    """
    peer = request.client.host if request.client else "unknown"
    mode = os.environ.get("REPORTS_TRUST_XFF", "").strip()
    pa = _addr(peer)
    trust = mode == "1" or (mode != "0" and pa is not None and not pa.is_global and not pa.is_loopback)
    if trust:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        for p in reversed(parts):
            a = _addr(p)
            if a is not None and (a.is_global or mode == "1"):
                return p[:64]
        if mode == "1" and parts:
            return parts[-1][:64]
    return peer[:64]


def store(request: Request) -> ReportStore:
    """The report store, opened on first use. Tests may set `app.state.reports` first."""
    app = request.app
    st = getattr(app.state, "reports", None)
    if st is None:
        path = Path(app.state.s.processed).parent / "local" / "reports.sqlite"
        try:
            st = app.state.reports = ReportStore(path)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "Rider reports are not available on this server.") from None
    return st


def _known(request: Request, stop_id: str, route: str) -> str:
    """The planner's own spelling of `route` when it calls at `stop_id` on some day type, else a 404."""
    p = request.app.state.s.planner
    s = p.stop_idx.get(str(stop_id))
    if s is None:
        raise HTTPException(404, f"Unknown stop {stop_id}")
    want = route.upper()
    for day_routes in p.stop_routes.values():
        for ri, _pos in day_routes[s]:
            if p.r_short[ri].upper() == want:
                return p.r_short[ri]
    raise HTTPException(404, f"Route {route} does not call at stop {stop_id}")


@router.post("/v1/reports")
def post_report(request: Request, body: ReportIn):
    canon = _known(request, body.stop_id, body.route)
    st = store(request)
    try:
        n = st.add(client_ip(request), body.stop_id, canon, body.level)
    except RateLimited as e:
        return JSONResponse({"detail": e.message}, status_code=429, headers={"Retry-After": str(e.retry_after)})
    except sqlite3.Error:
        raise HTTPException(503, "Rider reports are not available on this server.") from None
    return {"ok": True, "count_today": n, "label": LABEL, "note": STORAGE_NOTE}


@router.get("/v1/reports/summary")
def reports_summary(request: Request, q: Annotated[SummaryQuery, Query()]):
    st = store(request)
    try:
        return st.summary(q.stop_id, q.route)
    except sqlite3.Error:
        raise HTTPException(503, "Rider reports are not available on this server.") from None


def install(app) -> None:
    app.include_router(router)
