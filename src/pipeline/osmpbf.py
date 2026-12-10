"""A small, dependency-free reader for OpenStreetMap .osm.pbf extracts (nodes and ways only).

Only what `context.py` needs: every node or way whose tags a caller's `wanted(tags)` accepts, with a position
(a node's own, or the centre of a way's bounding box). Relations are skipped, so a campus mapped only as a
multipolygon relation is not counted.

Format (https://wiki.openstreetmap.org/wiki/PBF_Format): a file is a series of [4-byte big-endian length][BlobHeader]
[Blob]. A Blob holds a zlib-compressed PrimitiveBlock with a string table and groups of nodes (plain or dense),
ways and relations. Coordinates are 1e-9 degree * (offset + granularity * value). Bad input raises PbfError.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Callable, Iterator

import numpy as np

# tag keys we keep for matching (everything else is dropped as soon as the string table is read)
KEEP_KEYS = frozenset({"amenity", "shop", "office", "building", "railway", "station", "subway", "network",
                       "operator", "public_transport", "name", "name:en", "light_rail", "train", "landuse"})


class PbfError(ValueError):
    """The bytes are not an OSM PBF file we can read."""


def _varint(b: bytes, i: int) -> tuple[int, int]:
    r = s = 0
    n = len(b)
    while True:
        if i >= n or s > 70:
            raise PbfError("truncated varint")
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        if c < 0x80:
            return r, i
        s += 7


def _fields(b: bytes) -> Iterator[tuple[int, int, object]]:
    i, n = 0, len(b)
    while i < n:
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            ln, i = _varint(b, i)
            if i + ln > n:
                raise PbfError("length runs past the end")
            v, i = b[i:i + ln], i + ln
        elif w == 1:
            if i + 8 > n:
                raise PbfError("truncated fixed64")
            v, i = b[i:i + 8], i + 8
        elif w == 5:
            if i + 4 > n:
                raise PbfError("truncated fixed32")
            v, i = b[i:i + 4], i + 4
        else:
            raise PbfError(f"unsupported wire type {w}")
        yield f, w, v


def _packed(b: bytes, signed: bool) -> list[int]:
    out: list[int] = []
    i, n = 0, len(b)
    while i < n:
        r = s = 0
        while True:
            if i >= n:
                raise PbfError("truncated packed varint")
            c = b[i]
            i += 1
            r |= (c & 0x7F) << s
            if c < 0x80:
                break
            s += 7
        out.append((r >> 1) ^ -(r & 1) if signed else r)
    return out


def _zz(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def _s64(v: int) -> int:
    """A plain (not zigzag) protobuf int64: two's complement in a varint."""
    return v - (1 << 64) if v >= 1 << 63 else v


def _blobs(path: Path) -> Iterator[tuple[str, bytes]]:
    with open(path, "rb") as fh:
        while True:
            head = fh.read(4)
            if not head:
                return
            if len(head) < 4:
                raise PbfError("truncated file")
            (hl,) = struct.unpack(">I", head)
            if hl > 1 << 20:
                raise PbfError("implausible header length")
            hdr = fh.read(hl)
            kind, size = "", 0
            for f, _w, v in _fields(hdr):
                if f == 1:
                    kind = bytes(v).decode("utf-8", "replace")
                elif f == 3:
                    size = int(v)
            data = fh.read(size)
            if len(data) < size:
                raise PbfError("truncated blob")
            raw, z = None, None
            for f, _w, v in _fields(data):
                if f == 1:
                    raw = bytes(v)
                elif f == 3:
                    z = bytes(v)
            if raw is None:
                if z is None:
                    raise PbfError("blob has no data (only raw and zlib are supported)")
                try:
                    raw = zlib.decompress(z)
                except zlib.error as e:
                    raise PbfError(f"bad zlib data: {e}") from None
            yield kind, raw


def _decode_block(raw: bytes, wanted: Callable[[dict], bool], coords: list, tagged: list, ways: list) -> None:
    strings: list[str] = []
    groups: list[bytes] = []
    gran, lat_off, lon_off = 100, 0, 0
    for f, _w, v in _fields(raw):
        if f == 1:
            strings = [bytes(s).decode("utf-8", "replace") for ff, _ww, s in _fields(bytes(v)) if ff == 1]
        elif f == 2:
            groups.append(bytes(v))
        elif f == 17:
            gran = int(v)
        elif f == 19:
            lat_off = _s64(int(v))
        elif f == 20:
            lon_off = _s64(int(v))
    keep = [s in KEEP_KEYS for s in strings]

    def tags_of(keys, vals) -> dict:
        t = {}
        for k, v in zip(keys, vals):
            if k < len(strings) and keep[k] and v < len(strings):
                t[strings[k]] = strings[v]
        return t

    scale = 1e-9
    for g in groups:
        for f, _w, v in _fields(g):
            if f == 2:                                                    # DenseNodes
                ids = lats = lons = kv = None
                for ff, _ww, vv in _fields(bytes(v)):
                    if ff == 1:
                        ids = _packed(bytes(vv), True)
                    elif ff == 8:
                        lats = _packed(bytes(vv), True)
                    elif ff == 9:
                        lons = _packed(bytes(vv), True)
                    elif ff == 10:
                        kv = _packed(bytes(vv), False)
                if ids is None or lats is None or lons is None:
                    raise PbfError("dense nodes without ids or coordinates")
                i_id = i_la = i_lo = 0
                pos = 0
                a_id, a_la, a_lo = [], [], []
                for n in range(len(ids)):
                    i_id += ids[n]
                    i_la += lats[n]
                    i_lo += lons[n]
                    a_id.append(i_id)
                    a_la.append(i_la)
                    a_lo.append(i_lo)
                    if kv:
                        ks, vs = [], []
                        while pos < len(kv) and kv[pos] != 0:
                            ks.append(kv[pos])
                            vs.append(kv[pos + 1])
                            pos += 2
                        pos += 1
                        if ks:
                            tags = tags_of(ks, vs)
                            if tags and wanted(tags):
                                tagged.append((i_id, scale * (lat_off + gran * i_la),
                                               scale * (lon_off + gran * i_lo), tags))
                coords.append((np.asarray(a_id, dtype=np.int64),
                               scale * (lat_off + gran * np.asarray(a_la, dtype=np.float64)),
                               scale * (lon_off + gran * np.asarray(a_lo, dtype=np.float64))))
            elif f == 1:                                                  # plain Node
                nid = lat = lon = 0
                ks, vs = [], []
                for ff, _ww, vv in _fields(bytes(v)):
                    if ff == 1:
                        nid = _zz(int(vv))
                    elif ff == 2:
                        ks = _packed(bytes(vv), False)
                    elif ff == 3:
                        vs = _packed(bytes(vv), False)
                    elif ff == 8:
                        lat = _zz(int(vv))
                    elif ff == 9:
                        lon = _zz(int(vv))
                coords.append((np.asarray([nid], dtype=np.int64),
                               np.asarray([scale * (lat_off + gran * lat)]),
                               np.asarray([scale * (lon_off + gran * lon)])))
                tags = tags_of(ks, vs) if ks else None
                if tags and wanted(tags):
                    tagged.append((nid, scale * (lat_off + gran * lat), scale * (lon_off + gran * lon), tags))
            elif f == 3:                                                  # Way
                wid, ks, vs, refs = 0, [], [], b""
                for ff, _ww, vv in _fields(bytes(v)):
                    if ff == 1:
                        wid = int(vv)
                    elif ff == 2:
                        ks = _packed(bytes(vv), False)
                    elif ff == 3:
                        vs = _packed(bytes(vv), False)
                    elif ff == 8:
                        refs = bytes(vv)
                if not ks:
                    continue
                tags = tags_of(ks, vs)
                if tags and wanted(tags):
                    ids, acc = [], 0
                    for d in _packed(refs, True):
                        acc += d
                        ids.append(acc)
                    ways.append((wid, ids, tags))


def read_features(path: Path, wanted: Callable[[dict], bool]) -> list[dict]:
    """[{"osm": "node/123", "lat", "lon", "tags"}] for every node and way whose kept tags `wanted` accepts."""
    coords: list = []
    tagged: list = []
    ways: list = []
    seen_header = False
    for kind, raw in _blobs(Path(path)):
        if kind == "OSMHeader":
            seen_header = True
        elif kind == "OSMData":
            _decode_block(raw, wanted, coords, tagged, ways)
    if not seen_header:
        raise PbfError("no OSMHeader block: not an OSM PBF file")
    out = [{"osm": f"node/{i}", "lat": la, "lon": lo, "tags": t} for i, la, lo, t in tagged]
    if ways and coords:
        ids = np.concatenate([c[0] for c in coords])
        lat = np.concatenate([c[1] for c in coords])
        lon = np.concatenate([c[2] for c in coords])
        order = np.argsort(ids, kind="stable")
        ids, lat, lon = ids[order], lat[order], lon[order]
        for wid, refs, tags in ways:
            r = np.asarray(refs, dtype=np.int64)
            j = np.searchsorted(ids, r)
            ok = (j < len(ids)) & (ids[np.minimum(j, len(ids) - 1)] == r)
            if not ok.any():
                continue
            la, lo = lat[j[ok]], lon[j[ok]]
            out.append({"osm": f"way/{wid}", "lat": float((la.min() + la.max()) / 2),
                        "lon": float((lo.min() + lo.max()) / 2), "tags": tags})
    return out
