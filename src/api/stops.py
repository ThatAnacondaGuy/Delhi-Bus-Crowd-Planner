"""At my stop: nearest stops, stop search and the next buses at one stop (router included by create_app)."""
from __future__ import annotations

import os
import threading
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from src.live.feed import LiveCache
from src.live.replay import Replay
from src.live.service import StopNotFound, StopService

router = APIRouter()
HHMM = r"^([01]?\d|2[0-3]):[0-5]\d$"
_build_lock = threading.Lock()


class NearQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    limit: int = Field(3, ge=1, le=10)


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(min_length=1, max_length=120)
    limit: int = Field(8, ge=1, le=20)


class NextQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: str | None = Field(None, max_length=20)
    at: str | None = Field(None, pattern=HHMM)
    day: Literal["weekday", "weekend"] | None = None


def service(request: Request) -> StopService:
    """The stop service, built on first use from the loaded planner. Tests may set `app.state.live` first."""
    app = request.app
    svc = getattr(app.state, "stop_service", None)
    if svc is None:
        with _build_lock:
            svc = getattr(app.state, "stop_service", None)
            if svc is None:
                s = app.state.s
                live = getattr(app.state, "live", None)
                if live is None:
                    live = app.state.live = LiveCache()
                source = os.environ.get("LIVE_SOURCE", "auto").strip().lower()
                if source not in ("otd", "replay", "auto"):
                    source = "auto"
                replay = getattr(app.state, "replay", None)      # tests may set it (a Replay, or None for none)
                if replay is None and not hasattr(app.state, "replay") and source != "otd":
                    replay = app.state.replay = Replay.from_env()
                head = (s.validation or {}).get("headline_numbers", {})
                svc = app.state.stop_service = StopService(
                    s.planner, s.paths.planner_dir, s.processed, live,
                    ran_share=head.get("gps_trips_ran_share_weekday"), replay=replay, source=source)
    return svc


@router.get("/v1/stops/near")
def stops_near(request: Request, q: Annotated[NearQuery, Query()]):
    svc = service(request)
    return {"data_version": svc.p.version, "stops": svc.index.near(q.lat, q.lon, q.limit)}


@router.get("/v1/stops/search")
def stops_search(request: Request, q: Annotated[SearchQuery, Query()]):
    svc = service(request)
    return {"data_version": svc.p.version, "stops": svc.index.search(q.q, q.limit)}


@router.get("/v1/stops/{stop_id}/next")
def stop_next(request: Request, stop_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.\-]{1,40}$")],
              q: Annotated[NextQuery, Query()]):
    try:
        return service(request).next(stop_id, q.route, q.at, q.day)
    except StopNotFound as e:
        raise HTTPException(404, str(e.args[0]))


def install(app: FastAPI) -> None:
    app.include_router(router)
