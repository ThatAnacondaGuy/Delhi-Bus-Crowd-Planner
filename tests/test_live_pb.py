"""The dependency-free VehiclePositions decoder, against hand-built protobuf bytes."""
import pytest

from src.live.pb import FeedFormatError, decode
from tests.pbfixture import ld, message, varint, vint


def test_decodes_fields_and_skips_the_rest():
    raw = message([(101, 28.6, 77.2, 1_765_000_010, "DL1PC0001"), ("543", 28.7, 77.1, 1_765_000_020, "DL51GC0002")],
                  header_ts=1_765_000_030)
    feed = decode(raw)
    assert feed.timestamp == 1_765_000_030
    assert len(feed.vehicles) == 2
    a, b = feed.vehicles
    assert (a.route_id, a.ts, a.plate) == ("101", 1_765_000_010, "DL1PC0001")
    assert a.lat == pytest.approx(28.6, abs=1e-5) and a.lon == pytest.approx(77.2, abs=1e-5)
    assert b.route_id == "543" and b.plate == "DL51GC0002"


def test_plate_is_not_in_repr():
    feed = decode(message([(101, 28.6, 77.2, 1_765_000_010, "DL1PC0001")]))
    assert "DL1PC0001" not in repr(feed) and "DL1PC0001" not in str(feed.vehicles)


def test_label_used_when_id_missing_and_missing_header():
    raw = ld(2, ld(1, b"x") + ld(4, vint(5, 7) + ld(8, ld(2, b"LABEL-1"))))
    feed = decode(raw)
    assert feed.timestamp is None
    assert feed.vehicles[0].plate == "LABEL-1" and feed.vehicles[0].ts == 7 and feed.vehicles[0].lat is None


def test_entity_without_vehicle_is_skipped():
    raw = ld(2, ld(1, b"only-an-id")) + message([(101, 28.6, 77.2, 5, "P")])
    assert len(decode(raw).vehicles) == 1


@pytest.mark.parametrize("bad", [b"\x80", b"\x12\x05abc", b"\x0d\x00\x00", b"\x0b", varint(0) + b"\x01"])
def test_garbage_raises_feed_format_error(bad):
    with pytest.raises(FeedFormatError):
        decode(bad)


def test_truncated_message_raises():
    raw = message([(101, 28.6, 77.2, 5, "P")])
    with pytest.raises(FeedFormatError):
        decode(raw[:-5])


def test_empty_is_an_empty_feed():
    feed = decode(b"")
    assert feed.vehicles == [] and feed.timestamp is None
