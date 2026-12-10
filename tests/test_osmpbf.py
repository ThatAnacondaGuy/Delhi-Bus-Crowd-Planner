"""The dependency-free OSM PBF reader on small hand-built files."""
import pytest

from src.pipeline import osmpbf
from tests.osmpbf_fixture import blob, write_pbf


def wanted(tags):
    return tags.get("amenity") == "hospital"


def test_dense_nodes_with_tags_and_untagged_neighbours(tmp_path):
    nodes = [(10, 28.6001, 77.2001, {}), (11, 28.6100, 77.2200, {"amenity": "hospital", "name": "Alpha Hospital"}),
             (12, 28.6200, 77.2300, {"amenity": "cafe"}), (13, 28.6300, 77.2400, {"amenity": "hospital"})]
    f = write_pbf(tmp_path / "a.pbf", nodes)
    got = {x["osm"]: x for x in osmpbf.read_features(f, wanted)}
    assert set(got) == {"node/11", "node/13"}
    assert got["node/11"]["lat"] == pytest.approx(28.6100, abs=1e-6)
    assert got["node/11"]["lon"] == pytest.approx(77.2200, abs=1e-6)
    assert got["node/11"]["tags"] == {"amenity": "hospital", "name": "Alpha Hospital"}


def test_way_is_placed_at_the_centre_of_its_nodes(tmp_path):
    nodes = [(1, 28.60, 77.20, {}), (2, 28.60, 77.22, {}), (3, 28.62, 77.22, {}), (4, 28.62, 77.20, {})]
    ways = [(100, [1, 2, 3, 4, 1], {"amenity": "hospital"}), (101, [1, 2], {"amenity": "bench"})]
    got = osmpbf.read_features(write_pbf(tmp_path / "w.pbf", nodes, ways), wanted)
    assert [g["osm"] for g in got] == ["way/100"]
    assert got[0]["lat"] == pytest.approx(28.61, abs=1e-6) and got[0]["lon"] == pytest.approx(77.21, abs=1e-6)


def test_way_with_unknown_node_refs_is_skipped_and_partial_refs_still_work(tmp_path):
    nodes = [(1, 28.60, 77.20, {}), (2, 28.62, 77.22, {})]
    ways = [(100, [1, 2, 999], {"amenity": "hospital"}), (101, [998, 999], {"amenity": "hospital"})]
    got = osmpbf.read_features(write_pbf(tmp_path / "w.pbf", nodes, ways), wanted)
    assert [g["osm"] for g in got] == ["way/100"]


def test_plain_nodes_and_offsets(tmp_path):
    f = write_pbf(tmp_path / "p.pbf", [], plain_nodes=[(77, 28.55, 77.15, {"amenity": "hospital"})])
    got = osmpbf.read_features(f, wanted)
    assert len(got) == 1 and got[0]["osm"] == "node/77"
    assert got[0]["lat"] == pytest.approx(28.55, abs=1e-6) and got[0]["lon"] == pytest.approx(77.15, abs=1e-6)


def test_other_tags_are_dropped_to_the_kept_keys(tmp_path):
    seen = []
    nodes = [(1, 28.6, 77.2, {"amenity": "hospital", "wheelchair": "yes"})]
    osmpbf.read_features(write_pbf(tmp_path / "k.pbf", nodes), lambda t: seen.append(dict(t)) or True)
    assert seen == [{"amenity": "hospital"}]


@pytest.mark.parametrize("data", [b"", b"\x00\x00", b"\x00\x00\x00\x05abc", b"\xff" * 40])
def test_garbage_raises_pbf_error(tmp_path, data):
    p = tmp_path / "bad.pbf"
    p.write_bytes(data)
    if data == b"":
        with pytest.raises(osmpbf.PbfError):
            osmpbf.read_features(p, wanted)           # no header block: not an OSM file
        return
    with pytest.raises(osmpbf.PbfError):
        osmpbf.read_features(p, wanted)


def test_bad_zlib_and_missing_header(tmp_path):
    p = tmp_path / "z.pbf"
    good = blob(b"OSMData", b"\x00")
    p.write_bytes(good.replace(good[-3:], b"\xff\xff\xff"))
    with pytest.raises(osmpbf.PbfError):
        osmpbf.read_features(p, wanted)
