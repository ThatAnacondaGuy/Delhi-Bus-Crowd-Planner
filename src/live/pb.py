"""Dependency-free reader for the GTFS-realtime VehiclePositions feed.

Reads only the fields the app uses (protobuf field numbers from gtfs-realtime.proto):
  FeedMessage       1 header, 2 entity*
  FeedHeader        3 timestamp
  FeedEntity        4 vehicle
  VehiclePosition   1 trip, 2 position, 5 timestamp, 8 vehicle
  TripDescriptor    5 route_id
  Position          1 latitude, 2 longitude
  VehicleDescriptor 1 id, 2 label
Every other field is skipped by wire type. Bad input raises FeedFormatError (never IndexError or struct.error).
The vehicle id is a number plate; `Vehicle.plate` is kept out of repr so it cannot reach a log by accident.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field


class FeedFormatError(ValueError):
    """The bytes are not a GTFS-realtime feed we can read."""


@dataclass
class Vehicle:
    route_id: str | None = None
    lat: float | None = None
    lon: float | None = None
    ts: int | None = None
    plate: str | None = field(default=None, repr=False)


@dataclass
class Feed:
    timestamp: int | None
    vehicles: list[Vehicle]


def _varint(b: bytes, i: int) -> tuple[int, int]:
    r = s = 0
    while True:
        if i >= len(b) or s > 63:
            raise FeedFormatError("truncated varint")
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        if c < 0x80:
            return r, i
        s += 7


def _fields(b: bytes):
    """Yield (field_number, wire_type, value): int for varints, float for fixed, bytes for length-delimited."""
    i, n = 0, len(b)
    while i < n:
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if f == 0:
            raise FeedFormatError("field number 0")
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            ln, i = _varint(b, i)
            if i + ln > n:
                raise FeedFormatError("length runs past the end")
            v, i = b[i:i + ln], i + ln
        elif w == 5:
            if i + 4 > n:
                raise FeedFormatError("truncated fixed32")
            v, i = struct.unpack_from("<f", b, i)[0], i + 4
        elif w == 1:
            if i + 8 > n:
                raise FeedFormatError("truncated fixed64")
            v, i = struct.unpack_from("<d", b, i)[0], i + 8
        else:
            raise FeedFormatError(f"unsupported wire type {w}")
        yield f, w, v


def _text(v) -> str | None:
    if not isinstance(v, (bytes, bytearray)):
        return None
    try:
        return bytes(v).decode("utf-8")
    except UnicodeDecodeError:
        return None


def _vehicle(b: bytes) -> Vehicle:
    out = Vehicle()
    for f, _w, v in _fields(b):
        if f == 1 and isinstance(v, bytes):                     # trip
            for tf, _tw, tv in _fields(v):
                if tf == 5:
                    out.route_id = _text(tv)
        elif f == 2 and isinstance(v, bytes):                   # position
            for pf, _pw, pv in _fields(v):
                if pf == 1 and isinstance(pv, float):
                    out.lat = pv
                elif pf == 2 and isinstance(pv, float):
                    out.lon = pv
        elif f == 5 and isinstance(v, int):
            out.ts = v
        elif f == 8 and isinstance(v, bytes):                   # vehicle descriptor: id, else label
            plate = label = None
            for xf, _xw, xv in _fields(v):
                if xf == 1:
                    plate = _text(xv)
                elif xf == 2:
                    label = _text(xv)
            out.plate = plate or label
    return out


def decode(buf: bytes) -> Feed:
    """Parse a VehiclePositions message. Entities without a vehicle are skipped."""
    ts = None
    vehicles: list[Vehicle] = []
    try:
        for f, _w, v in _fields(bytes(buf)):
            if f == 1 and isinstance(v, bytes):
                for hf, _hw, hv in _fields(v):
                    if hf == 3 and isinstance(hv, int):
                        ts = hv
            elif f == 2 and isinstance(v, bytes):
                for ef, _ew, ev in _fields(v):
                    if ef == 4 and isinstance(ev, bytes):
                        vehicles.append(_vehicle(ev))
    except FeedFormatError:
        raise
    except (struct.error, IndexError, ValueError) as e:      # defensive: never leak a library error
        raise FeedFormatError(type(e).__name__) from None
    return Feed(ts, vehicles)
