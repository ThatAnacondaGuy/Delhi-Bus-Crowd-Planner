"""`why` ("Nearby: ...") on plan stretches and on At-my-stop rows, from stretch_context.json on a toy network."""
import json
from pathlib import Path

import pandas as pd
import pytest

from src.live.feed import LiveCache
from src.live.service import StopService
from src.pipeline.context import CATS, FILE_NAME
from src.pipeline.db import connect
from src.routing.planner import Planner
from tests.test_planner import build_export, crowd


def counts(**kw):
    return [kw.get(c, 0) for c in CATS]


@pytest.fixture(scope="module")
def paths(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("why")
    con = connect()
    rows = [r for s in (1, 2, 3, 4) for r in crowd(101, s, 40, 45, 50, tickets=20)]
    p = build_export(tmp, Path(__file__).parent / "fixtures" / "toy_gtfs", con, rows)
    con.close()
    sc = pd.read_parquet(p.processed / "stretch_crowding.parquet")
    sc["level"], sc["evidence"] = "standing", "many_tickets"
    sc.to_parquet(p.processed / "stretch_crowding.parquet", index=False)
    return p


def write_ctx(paths, stretches):
    (paths.processed / FILE_NAME).write_text(json.dumps({"stretches": stretches}), encoding="utf-8")


def bus_segments(plan):
    return [s for o in plan["options"] for leg in o["legs"] if leg["mode"] == "bus" for s in leg["segments"]]


def test_plan_stretches_carry_why_only_where_something_is_nearby(paths):
    write_ctx(paths, {"1>2": counts(hospital=2, college=1), "2>3": counts(school=1)})   # a lone school: not shown
    segs = bus_segments(Planner.load(paths).plan("Alpha Terminal", "Echo Depot", "08:00", "weekday"))
    by = {(s["from_stop_id"], s["to_stop_id"]): s for s in segs}
    assert by[("1", "2")]["why"] == "Nearby: 1 college or university · 2 hospitals"
    assert by[("1", "2")]["why_hi"].startswith("आसपास: ")
    assert by[("2", "3")]["why"] is None and by[("2", "3")]["why_hi"] is None
    assert all("why" in s and "why_hi" in s for s in segs)


def test_plan_without_a_context_file_still_works(tmp_path, paths):
    (paths.processed / FILE_NAME).unlink(missing_ok=True)
    segs = bus_segments(Planner.load(paths).plan("Alpha Terminal", "Echo Depot", "08:00", "weekday"))
    assert segs and all(s["why"] is None and s["why_hi"] is None for s in segs)


def test_stop_rows_carry_why_for_the_first_stretch_of_the_ride(paths):
    write_ctx(paths, {"3>4": counts(metro=1)})
    p = Planner.load(paths)
    svc = StopService(p, paths.planner_dir, paths.processed, LiveCache(lambda: b"", now=lambda: 0.0))
    rows = svc.next("3", "101UP", "08:30", "weekday")["rows"]
    assert rows and rows[0]["why"] == "Nearby: 1 metro station" and rows[0]["why_hi"] == "आसपास: 1 मेट्रो स्टेशन"
    rows = svc.next("1", "101UP", "08:30", "weekday")["rows"]
    assert rows and rows[0]["why"] is None
