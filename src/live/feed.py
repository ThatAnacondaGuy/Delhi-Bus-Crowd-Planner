"""Server-side cache of the live vehicle feed.

One fetch at most every MIN_INTERVAL_S whatever the number of visitors; started lazily by the first request, so
tests and imports never touch the network. The API key comes from env OTD_API_KEY or the file ~/.otd_key (or
OTD_KEY_FILE). It is read inside the fetcher only, sent as the x-api-key header (never in the URL), and never stored,
logged, returned or put in an exception. The feed address can be overridden with env OTD_FEED_URL.
Plates are replaced by a salted hash (salt random per process, memory only) the moment a message is decoded.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from src.live.pb import FeedFormatError, decode

# Delhi Open Transit Data on the Transport Stack backend (December 2026). The older otd.delhi.gov.in address answers 401.
FEED_URL = ("https://dts-backend.transportstack.in/api/dataset/otd/get-file"
            "?agency=delhi-buses&category=realtime_gtfs&filename=VehiclePositions.pb")
MIN_INTERVAL_S = 20.0
TIMEOUT_S = 10.0
MAX_BYTES = 8_000_000
KEEP = 8                        # snapshots kept for the forward check (about 2.5 minutes)
LIVE_MAX_AGE_S = 60.0           # feed data younger than this is "live"
STALE_MAX_AGE_S = 300.0         # older than this is "offline"
BUS_MAX_AGE_S = 900.0           # a vehicle report older than this at fetch time is dropped
BUS_MAX_FUTURE_S = 300.0        # ... or this far in the future (clock skew)


class LiveFeedError(Exception):
    """A fetch failed. Carries only the error class name and an HTTP status, never a URL or key."""

    def __init__(self, kind: str, status: int | None = None):
        super().__init__(kind if status is None else f"{kind} {status}")
        self.kind, self.status = kind, status


def read_key(env: dict | None = None) -> str | None:
    """The key from OTD_API_KEY, else the first non-empty line of OTD_KEY_FILE / ~/.otd_key; None if absent."""
    env = os.environ if env is None else env
    k = (env.get("OTD_API_KEY") or "").strip()
    if k:
        return k
    path = Path(env.get("OTD_KEY_FILE") or Path.home() / ".otd_key")
    try:
        for line in path.read_text().splitlines():
            if line.strip():
                return line.strip()
    except OSError:
        pass
    return None


def key_available(env: dict | None = None) -> bool:
    return read_key(env) is not None


class HttpFetcher:
    """Callable returning the raw feed bytes. The key goes in the x-api-key header, the only option the server accepts."""

    def __init__(self, url: str | None = None, timeout: float = TIMEOUT_S, env: dict | None = None):
        e = os.environ if env is None else env
        self._url = url or (e.get("OTD_FEED_URL") or "").strip() or FEED_URL
        self._timeout, self._env = timeout, env

    def __repr__(self) -> str:
        return "HttpFetcher()"

    def __call__(self) -> bytes:
        key = read_key(self._env)
        if key is None:
            raise LiveFeedError("NoKey")
        try:
            req = urllib.request.Request(self._url, headers={"User-Agent": "delhi-bus-crowd-planner/1", "x-api-key": key})
            del key
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                body = r.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            raise LiveFeedError("HTTPError", e.code) from None
        except Exception as e:                                  # URLError, timeout, ssl, ...: the class name only
            raise LiveFeedError(type(e).__name__) from None
        if len(body) > MAX_BYTES:
            raise LiveFeedError("TooLarge")
        return body


@dataclass(frozen=True)
class Bus:
    """One vehicle report, plate already hashed away."""
    route_id: int
    lat: float
    lon: float
    ts: float


@dataclass
class Snapshot:
    fetched_at: float
    data_ts: float
    buses: dict[str, Bus]               # salted plate hash -> report


class LiveCache:
    def __init__(self, fetcher: Callable[[], bytes] | None = None, now: Callable[[], float] = time.time,
                 min_interval: float = MIN_INTERVAL_S, keep: int = KEEP):
        self._fetch = fetcher if fetcher is not None else HttpFetcher()
        self.now = now
        self.min_interval = min_interval
        self._salt = secrets.token_bytes(16)
        self._hist: deque[Snapshot] = deque(maxlen=keep)
        self._lock = threading.Lock()
        self._last_try: float | None = None
        self.last_error: str | None = None          # error class name (and status) only

    def __repr__(self) -> str:
        return f"LiveCache(snapshots={len(self._hist)})"

    # ---------------------------------------------------------------- fetching

    def refresh(self, force: bool = False) -> bool:
        """Fetch if the last attempt is at least min_interval old. One thread fetches; the others carry on with
        the snapshots they have. True when a new snapshot was stored."""
        t = self.now()
        if not force and self._last_try is not None and 0 <= t - self._last_try < self.min_interval:
            return False
        if not self._lock.acquire(blocking=False):
            return False
        try:
            self._last_try = t
            try:
                snap = self._ingest(self._fetch(), t)
            except LiveFeedError as e:
                self.last_error = str(e)
                return False
            except FeedFormatError:
                self.last_error = "FeedFormatError"
                return False
            except Exception as e:                           # a custom fetcher; the class name only
                self.last_error = type(e).__name__
                return False
            self._hist.append(snap)
            self.last_error = None
            return True
        finally:
            self._lock.release()

    def _ingest(self, raw: bytes, t: float) -> Snapshot:
        feed = decode(raw)
        buses: dict[str, Bus] = {}
        for v in feed.vehicles:
            if v.plate is None or v.ts is None or v.lat is None or v.lon is None or v.route_id is None:
                continue
            try:
                rid = int(v.route_id)
            except ValueError:
                continue
            age = t - v.ts
            if age > BUS_MAX_AGE_S or age < -BUS_MAX_FUTURE_S:
                continue
            bid = hmac.new(self._salt, v.plate.encode(), hashlib.sha256).hexdigest()[:12]
            buses[bid] = Bus(rid, float(v.lat), float(v.lon), float(v.ts))
        ts = float(feed.timestamp) if feed.timestamp and -60 <= t - feed.timestamp <= BUS_MAX_AGE_S else t
        return Snapshot(t, ts, buses)

    # ---------------------------------------------------------------- reading

    def history(self) -> list[Snapshot]:
        return list(self._hist)

    def latest(self) -> Snapshot | None:
        return self._hist[-1] if self._hist else None

    def status(self) -> tuple[str, int | None]:
        """("live" | "stale" | "offline", feed_age_s)."""
        snap = self.latest()
        if snap is None:
            return "offline", None
        age = max(0.0, self.now() - snap.data_ts)
        if age <= LIVE_MAX_AGE_S:
            return "live", int(age)
        return ("stale" if age <= STALE_MAX_AGE_S else "offline"), int(age)
