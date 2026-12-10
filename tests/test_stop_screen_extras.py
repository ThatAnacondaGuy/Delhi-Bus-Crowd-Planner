"""Where-to chips, a route's stop list and Hindi hub names, on the toy network (101UP runs Alpha..Echo)."""
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.live.stopindex import StopIndex, route_key
from src.routing import planner as planner_mod
from src.routing.planner import PlaceNotFound, Planner, _norm
from tests.test_planner import build_export, crowd

REPO = Path(__file__).resolve().parents[1]
HUBS_HI = """\
Alpha Terminal:
  hi: [अल्फा टर्मिनल, अल्फा]
Bravo Market:
  hi: [ब्रावो मार्केट]
Delta Metro:
  hi: [डेल्टा मेट्रो]
Echo Depot:
  hi: [इको डिपो]
Charlie Chowk:
  hi: [चार्ली चौक]
Connaught Place:
  hi: [कनॉट प्लेस, कनाट प्लेस]
Nowhere At All:
  hi: [कहीं नहीं]
"""


@pytest.fixture(scope="module")
def paths(tmp_path_factory):
    from src.pipeline.db import connect
    tmp = tmp_path_factory.mktemp("stopextras")
    con = connect()
    rows = [r for s in (1, 2, 3, 4) for r in crowd(101, s, 40, 45, 50, tickets=20)]
    p = build_export(tmp, Path(__file__).parent / "fixtures" / "toy_gtfs", con, rows)
    con.close()
    (tmp / "hubs_hi.yaml").write_text(HUBS_HI, encoding="utf-8")
    return p


def hubs_hi_file(paths):
    return Path(paths.processed).parent / "hubs_hi.yaml"


@pytest.fixture(scope="module")
def planner(paths):
    mp = pytest.MonkeyPatch()
    mp.setattr(planner_mod, "HUBS_HI_FILE", hubs_hi_file(paths))
    try:
        yield Planner.load(paths)
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def index(planner):
    return StopIndex(planner)


@pytest.fixture(scope="module")
def client(paths):
    mp = pytest.MonkeyPatch()
    mp.setattr(planner_mod, "HUBS_HI_FILE", hubs_hi_file(paths))
    try:
        with TestClient(create_app(paths)) as c:
            yield c
    finally:
        mp.undo()


# ---------------------------------------------------------------- Devanagari in _norm

def test_norm_ascii_is_unchanged():
    assert _norm("  Rohini Sec-21 / Café ") == "rohini sec 21 cafe"
    assert _norm("") == "" and _norm(None) == ""


@pytest.mark.parametrize("a,b", [
    ("कनॉट प्लेस", "कनाट  प्लेस"),                    # the chandra-o sign and the plain aa
    ("आनंद विहार", "आनन्द विहार"),                    # anusvara or half-na
    ("धौला कुआँ", "धौला कुआं"),                        # chandrabindu or anusvara
    ("कड़कड़डूमा", "कड़कड़डुमा"),                        # nukta, long u
    ("निज़ामुद्दीन", "निजामुद्दीन"),                     # nukta dropped
    ("आईटीओ", "आइटीओ"),
])
def test_norm_folds_spelling_variants(a, b):
    assert _norm(a) == _norm(b) != ""


def test_norm_keeps_devanagari_and_drops_punctuation():
    assert _norm("कश्मीरी गेट।") == _norm("कश्मीरी गेट") != ""
    assert _norm("एम्स AIIMS").endswith(" aiims") and "।" not in _norm("एम्स।")


# ---------------------------------------------------------------- the hub file itself

def hub_file():
    return yaml.safe_load((REPO / "src" / "pipeline" / "hubs_hi.yaml").read_text(encoding="utf-8"))


def test_hubs_hi_file_covers_the_hubs_and_is_clean():
    hi = hub_file()
    english = yaml.safe_load((REPO / "src" / "pipeline" / "hubs.yaml").read_text(encoding="utf-8"))
    assert len(hi) >= 40
    assert set(english) <= set(hi)                       # every hub the planner already knows has a Hindi name
    seen = {}
    for hub, spec in hi.items():
        assert spec["hi"], hub
        for name in spec["hi"]:
            assert re.fullmatch(r"[ऀ-ॿ ]+", name), (hub, name)      # Devanagari and spaces only
            key = _norm(name)
            assert key and key not in seen, (hub, name, seen.get(key))
            seen[key] = hub
    for spec in hi.values():
        assert set(spec) <= {"hi", "match"}
    for must in ("कश्मीरी गेट", "आनंद विहार", "कनॉट प्लेस", "आईटीओ", "नेहरू प्लेस"):
        assert _norm(must) in seen


def test_hubs_hi_does_not_touch_the_english_hub_file():
    english = yaml.safe_load((REPO / "src" / "pipeline" / "hubs.yaml").read_text(encoding="utf-8"))
    assert all(set(v) == {"aliases", "gtfs_stems"} for v in english.values())


# ---------------------------------------------------------------- Hindi in the place search

def test_hindi_alias_finds_the_place_and_shows_the_hindi_name(planner):
    got = planner.search_places("इको डिपो")
    assert got[0]["name"] == "Echo Depot" and got[0]["match"] == "alias" and got[0]["name_hi"] == "इको डिपो"
    assert planner.search_places("कनाट प्लेस")[0]["name"] == "Connaught Place"      # a spelling variant


def test_hindi_word_start_matches(planner):
    got = planner.search_places("ब्रावो")
    assert got and got[0]["name"] == "Bravo Market"


def test_places_without_a_hindi_name_have_no_name_hi(planner):
    got = planner.search_places("Foxtrot Nagar")
    assert got and "name_hi" not in got[0]


def test_unknown_hindi_name_is_not_found(planner):
    with pytest.raises(PlaceNotFound):
        planner.plan("कोई जगह नहीं", "Echo Depot", "08:30", "weekday")


def test_a_hub_missing_from_the_data_is_skipped(planner):
    assert "Nowhere At All" not in planner.hub_key.values()
    assert planner.search_places("कहीं नहीं") == []


def test_plan_accepts_hindi_place_names(planner):
    res = planner.plan("अल्फा टर्मिनल", "इको डिपो", "08:30", "weekday")
    assert res["query"]["from"]["name"] == "Alpha Terminal" and res["query"]["to"]["name"] == "Echo Depot"
    assert any("Echo Depot" in n for n in res["notes"])


def test_english_search_is_unchanged_by_hindi_names(planner):
    assert planner.search_places("Echo Depot")[0]["name"] == "Echo Depot"
    assert planner.search_places("cp")[0]["name"] == "Connaught Place"


def test_places_api_returns_name_hi(client):
    body = client.get("/v1/places/search", params={"q": "डेल्टा मेट्रो"}).json()
    assert body["places"][0]["name"] == "Delta Metro" and body["places"][0]["name_hi"] == "डेल्टा मेट्रो"


# ---------------------------------------------------------------- Hindi in the stop search

def test_stop_search_in_hindi(index):
    got = index.search("चार्ली चौक")
    assert got and got[0]["name"] == "Charlie Chowk" and got[0]["name_hi"] == "चार्ली चौक"


def test_stop_search_in_hindi_by_word_start(index):
    assert index.search("डेल्टा")[0]["name"] == "Delta Metro"


def test_stop_search_english_has_no_hindi_name_for_other_stops(index):
    got = index.search("Foxtrot")
    assert got and "name_hi" not in got[0]


def test_stop_api_search_in_hindi(client):
    body = client.get("/v1/stops/search", params={"q": "इको डिपो"}).json()
    assert [g["name"] for g in body["stops"]][0] == "Echo Depot"


# ---------------------------------------------------------------- where to?

def test_where_to_lists_hubs_down_the_line(index, planner):
    got = index.where_to("1")                            # Alpha Terminal: 101UP runs on to Echo Depot
    names = [d["name"] for d in got]
    assert set(names) >= {"Bravo Market", "Charlie Chowk", "Delta Metro", "Echo Depot"}
    assert "Alpha Terminal" not in names                 # the stop's own hub is never a destination
    for d in got:
        pid = int(d["id"].split(":")[1])
        assert planner.hub_key[pid] == d["name"] and d["n_routes"] >= 1 and d["routes"]
        assert d["name_hi"]


def test_where_to_only_looks_forward(index):
    names = [d["name"] for d in index.where_to("6")]     # Foxtrot Nagar: 202DOWN runs back through Charlie to Bravo
    assert set(names) == {"Bravo Market", "Charlie Chowk"}


def test_where_to_ranks_by_scheduled_trips_and_honours_the_limit(index):
    got = index.where_to("1", limit=2)
    assert len(got) == 2
    full = index.where_to("1", limit=12)
    trips = [d["trips_per_day"] for d in full]
    assert trips == sorted(trips, reverse=True) and all(t > 0 for t in trips)


def test_where_to_unknown_stop_is_none(index):
    assert index.where_to("no-such-stop") is None


def test_where_to_leaves_out_hubs_you_can_walk_to(index, planner, monkeypatch):
    from src.live import stopindex
    near = [d["name"] for d in index.where_to("1")]
    monkeypatch.setattr(stopindex, "WHERE_TO_MIN_M", 2500.0)       # Bravo Market is 1.5 km from Alpha Terminal
    far = [d["name"] for d in index.where_to("1")]
    assert "Bravo Market" in near and "Bravo Market" not in far and "Charlie Chowk" in far


def test_where_to_api(client):
    body = client.get("/v1/stops/1/where-to").json()
    assert body["stop_id"] == "1" and body["data_version"] and body["destinations"]
    assert all(set(d) >= {"id", "name", "n_routes", "routes"} for d in body["destinations"])
    assert len(client.get("/v1/stops/1/where-to", params={"limit": 2}).json()["destinations"]) == 2


def test_where_to_api_errors(client):
    assert client.get("/v1/stops/no-such-stop/where-to").status_code == 404
    assert client.get("/v1/stops/1/where-to", params={"limit": 0}).status_code == 422
    assert client.get("/v1/stops/bad%20id/where-to").status_code == 422


def test_where_to_destination_opens_the_planner(client):
    d = client.get("/v1/stops/1/where-to").json()["destinations"][0]
    res = client.get("/v1/plan", params={"from": "stop:1", "to": d["id"], "depart": "08:30", "day": "weekday"})
    assert res.status_code == 200 and res.json()["options"]


# ---------------------------------------------------------------- a route's stop list

def test_route_key():
    assert route_key("101UP") == route_key("101 down") == "101"
    assert route_key("D-005UP") == "D-005" and route_key("543a up") == "543A"
    assert route_key("OMS(+)UP") == "OMS(+)"


def test_route_stops_both_directions_in_running_order(index, planner):
    got = index.route_stops("101")
    assert got["route"] == "101"
    assert [r["route"] for r in got["routes"]] == ["101DOWN", "101UP"]
    up = next(r for r in got["routes"] if r["route"] == "101UP")
    assert [s["name"] for s in up["stops"]] == ["Alpha Terminal", "Bravo Market", "Charlie Chowk", "Delta Metro", "Echo Depot"]
    assert [s["seq"] for s in up["stops"]] == [1, 2, 3, 4, 5]
    assert up["from"] == "Alpha Terminal" and up["towards"] == "Echo Depot" and up["n_stops"] == 5
    assert [s["can_board"] for s in up["stops"]] == [True, True, True, True, False]     # nobody boards at the last stop
    assert up["stops"][0]["stop_id"] == "1"


def test_route_stops_direction_and_case_and_spaces(index):
    assert [r["route"] for r in index.route_stops("101up")["routes"]] == ["101UP"]
    assert [r["route"] for r in index.route_stops(" 101 Down ")["routes"]] == ["101DOWN"]
    assert [r["route"] for r in index.route_stops("d-005")["routes"]] == ["D-005UP"]


def test_route_stops_unknown_and_unserved_routes(index):
    assert index.route_stops("999") is None and index.route_stops("") is None
    assert index.route_stops("SPL-1") is None                      # a school special: the planner never uses it


def test_route_stops_similar_numbers(index):
    assert index.similar_routes("1") == []
    assert index.similar_routes("999") == []


def test_route_stops_api(client):
    body = client.get("/v1/routes/101/stops").json()
    assert body["route"] == "101" and body["data_version"] and len(body["routes"]) == 2
    assert client.get("/v1/routes/101UP/stops").json()["routes"][0]["route"] == "101UP"
    assert client.get("/v1/routes/OMS(+)/stops").status_code == 200


def test_route_stops_api_errors(client):
    r = client.get("/v1/routes/999/stops")
    assert r.status_code == 404 and "999" in r.json()["detail"] and r.json()["similar"] == []
    assert client.get("/v1/routes/" + "9" * 40 + "/stops").status_code == 422
    assert client.get("/v1/routes/a%3Bb/stops").status_code == 422


def test_route_stop_ids_open_the_stop_screen(client):
    up = client.get("/v1/routes/101UP/stops").json()["routes"][0]
    sid = up["stops"][1]["stop_id"]
    res = client.get(f"/v1/stops/{sid}/next", params={"route": "101", "at": "08:30", "day": "weekday"})
    assert res.status_code == 200 and any(r["route"] == "101UP" for r in res.json()["rows"])
