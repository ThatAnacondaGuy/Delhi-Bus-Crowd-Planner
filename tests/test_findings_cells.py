"""GET /v1/findings/cells: the WorldPop 1 km cells as GeoJSON, ranked by residents per bus that ran."""
import os

from tests.test_api import client, toy  # noqa: F401  (fixtures)

HEAD = ("cell_id,lat,lon,residents,edge,stops_800m,routes,scheduled_trips,ran_trips,residents_per_scheduled_trip,"
        "residents_per_ran_trip,fallback_share,status,nearest_stop\n")
ROWS = [
    "r1c1,28.6000,77.2000,6000.0,False,5.0,6.0,200.0,60.0,30.0,100.0,0.1,ranked,Alpha\n",
    "r1c2,28.6000,77.2083,9000.0,False,5.0,6.0,300.0,30.0,30.0,300.0,0.1,ranked,Bravo\n",
    "r1c3,28.6083,77.2000,500.0,True,1.0,1.0,10.0,5.0,50.0,100.0,0.0,below_min_population,Alpha\n",
    "r1c4,28.6083,77.2083,4000.0,False,0.0,0.0,0.0,0.0,,,0.0,no_scheduled_bus,\n",
]


def put(client, rows=ROWS, bump=0):
    f = client.app.state.s.processed / "findings_cells.csv"
    f.write_text(HEAD + "".join(rows))
    if bump:
        os.utime(f, (f.stat().st_atime, f.stat().st_mtime + bump))
    return f


def test_cells_geojson_with_ranks_and_no_ranking_of_unranked_cells(client):
    put(client)
    r = client.get("/v1/findings/cells")
    assert r.status_code == 200
    j = r.json()
    assert j["type"] == "FeatureCollection" and j["cells"] == 4 and j["ranked_cells"] == 2
    assert j["data_version"] == client.app.state.s.version
    assert j["credit"] == "Population: WorldPop (CC BY 4.0)" and "not a stop catchment" in j["label"]
    by = {f["id"]: f for f in j["features"]}
    assert by["r1c2"]["properties"]["rank"] == 1 and by["r1c1"]["properties"]["rank"] == 2
    assert by["r1c3"]["properties"]["rank"] is None and by["r1c4"]["properties"]["rank"] is None
    p = by["r1c2"]["properties"]
    assert p["residents"] == 9000 and p["residents_per_ran_trip"] == 300.0 and p["status"] == "ranked"
    assert by["r1c4"]["properties"]["residents_per_ran_trip"] is None
    assert by["r1c4"]["properties"]["nearest_stop"] is None
    assert by["r1c3"]["properties"]["edge"] is True and "too few" in by["r1c3"]["properties"]["status_text"]


def test_cell_is_a_closed_square_of_about_one_km_around_its_centre(client):
    put(client, bump=1)
    f = next(x for x in client.get("/v1/findings/cells").json()["features"] if x["id"] == "r1c1")
    ring = f["geometry"]["coordinates"][0]
    assert f["geometry"]["type"] == "Polygon" and ring[0] == ring[-1] and len(ring) == 5
    lons, lats = [c[0] for c in ring], [c[1] for c in ring]
    assert abs((max(lats) - min(lats)) - 1 / 120) < 1e-4 and abs((max(lons) - min(lons)) - 1 / 120) < 1e-4
    assert abs((max(lats) + min(lats)) / 2 - 28.6) < 1e-4 and abs((max(lons) + min(lons)) / 2 - 77.2) < 1e-4


def test_cells_follow_a_rebuilt_file_and_503_when_missing(client):
    f = put(client, ROWS[:1], bump=10)
    assert client.get("/v1/findings/cells").json()["cells"] == 1
    f.unlink()
    r = client.get("/v1/findings/cells")
    assert r.status_code == 503 and "findings_cells" in r.json()["detail"]


def test_cells_is_get_only_and_the_findings_route_still_works(client):
    assert client.post("/v1/findings/cells").status_code == 405
    (client.app.state.s.processed / "findings.json").write_text('{"title": "t"}')
    assert client.get("/v1/findings").json()["title"] == "t"
