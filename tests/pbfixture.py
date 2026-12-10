"""Hand-built GTFS-realtime VehiclePositions messages for tests (no protobuf library)."""
import struct


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def ld(field: int, payload: bytes) -> bytes:
    return varint(field << 3 | 2) + varint(len(payload)) + payload


def vint(field: int, n: int) -> bytes:
    return varint(field << 3) + varint(n)


def f32(field: int, x: float) -> bytes:
    return varint(field << 3 | 5) + struct.pack("<f", x)


def vehicle_entity(i: int, route_id, lat, lon, ts, plate, label=None, extra=True) -> bytes:
    trip = ld(1, f"{route_id}_08_30".encode()) + ld(3, b"20261209") + vint(4, 1) + ld(5, str(route_id).encode())
    pos = f32(1, lat) + f32(2, lon) + f32(5, 0.0)                    # latitude, longitude, speed
    desc = ld(1, plate.encode()) + (ld(2, (label or plate).encode()) if label is not False else b"")
    vp = ld(1, trip) + ld(2, pos) + vint(5, ts) + ld(8, desc)
    if extra:
        vp += vint(4, 2) + ld(99, b"unknown")                        # fields we skip
    return ld(2, ld(1, str(i).encode()) + ld(4, vp))


def message(vehicles: list[tuple], header_ts: int | None = 1_765_000_000) -> bytes:
    """vehicles: (route_id, lat, lon, ts, plate)."""
    header = ld(1, ld(1, b"2.0") + vint(2, 0) + (vint(3, header_ts) if header_ts else b""))
    return header + b"".join(vehicle_entity(i, *v) for i, v in enumerate(vehicles))
