"""Minimal GeoTIFF window reader (numpy only), enough for the WorldPop 1 km country grids.

Supports a tiled, single-band, 32-bit float TIFF with no compression, Deflate or LZW, optionally with the floating
point predictor (3), which is how WorldPop ships its rasters. Anything else raises ValueError rather than guessing.
Only the tiles that touch the requested window are decoded.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

import numpy as np

_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 16: 8}
_TYPE_FMT = {1: "B", 2: "c", 3: "H", 4: "I", 6: "b", 7: "B", 8: "h", 9: "i", 11: "f", 12: "d", 16: "Q"}


def lzw_decode(data: bytes, expected: int) -> bytes:
    """TIFF LZW (MSB first, early change, codes 9 to 12 bits)."""
    out = bytearray()
    table: list[bytes] = []

    def reset():
        nonlocal table
        table = [bytes([i]) for i in range(256)] + [b"", b""]

    reset()
    bits, nbits, width, prev = 0, 0, 9, None
    pos, n = 0, len(data)
    while len(out) < expected:
        while nbits < width and pos < n:
            bits = (bits << 8) | data[pos]
            pos += 1
            nbits += 8
        if nbits < width:
            break
        code = (bits >> (nbits - width)) & ((1 << width) - 1)
        nbits -= width
        bits &= (1 << nbits) - 1
        if code == 257:
            break
        if code == 256:
            reset()
            width, prev = 9, None
            continue
        if prev is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        else:
            entry = prev + prev[:1]
            table.append(entry)
        out += entry
        prev = entry
        size = len(table)
        width = 9 if size < 511 else 10 if size < 1023 else 11 if size < 2047 else 12
    return bytes(out)


@dataclass
class GeoTiff:
    path: str
    width: int
    height: int
    tile_w: int
    tile_h: int
    compression: int
    predictor: int
    offsets: list
    counts: list
    x0: float          # west edge of the top-left pixel
    y0: float          # north edge of the top-left pixel
    dx: float          # pixel width (degrees)
    dy: float          # pixel height (degrees, positive)
    nodata: float | None

    @classmethod
    def open(cls, path) -> "GeoTiff":
        with open(path, "rb") as f:
            head = f.read(8)
            bo = "<" if head[:2] == b"II" else ">" if head[:2] == b"MM" else None
            if bo is None or struct.unpack(bo + "H", head[2:4])[0] != 42:
                raise ValueError(f"{path}: not a classic TIFF")
            f.seek(struct.unpack(bo + "I", head[4:8])[0])
            n = struct.unpack(bo + "H", f.read(2))[0]
            tags = {}
            for _ in range(n):
                tag, typ, cnt, val = struct.unpack(bo + "HHI4s", f.read(12))
                size = _TYPE_SIZE.get(typ, 1) * cnt
                here = f.tell()
                if size <= 4:
                    raw = val[:size]
                else:
                    f.seek(struct.unpack(bo + "I", val)[0])
                    raw = f.read(size)
                    f.seek(here)
                tags[tag] = raw if typ == 2 else struct.unpack(bo + _TYPE_FMT.get(typ, "B") * cnt, raw)
        for need in (256, 257, 258, 259, 322, 323, 324, 325, 33550, 33922):
            if need not in tags:
                raise ValueError(f"{path}: missing TIFF tag {need} (a tiled, georeferenced file is required)")
        if tags[258][0] != 32 or tags.get(339, (3,))[0] != 3 or tags.get(277, (1,))[0] != 1:
            raise ValueError(f"{path}: only single-band float32 rasters are supported")
        comp, pred = tags[259][0], tags.get(317, (1,))[0]
        if comp not in (1, 5, 8, 32946) or pred not in (1, 3):
            raise ValueError(f"{path}: unsupported compression {comp} / predictor {pred}")
        sx, sy, _ = tags[33550]
        i, j, _, x, y, _ = tags[33922]
        nd = tags.get(42113)
        try:
            nodata = float(nd.rstrip(b"\x00").decode()) if nd else None
        except ValueError:
            nodata = None
        return cls(str(path), tags[256][0], tags[257][0], tags[322][0], tags[323][0], comp, pred,
                   list(tags[324]), list(tags[325]), x - i * sx, y + j * sy, sx, sy, nodata)

    def _tile(self, f, ti: int) -> np.ndarray:
        f.seek(self.offsets[ti])
        raw = f.read(self.counts[ti])
        want = self.tile_w * self.tile_h * 4
        if self.compression == 5:
            raw = lzw_decode(raw, want)
        elif self.compression in (8, 32946):
            raw = zlib.decompress(raw)
        if len(raw) != want:
            raise ValueError(f"{self.path}: tile {ti} decoded to {len(raw)} bytes, expected {want}")
        if self.predictor == 3:
            rows = np.frombuffer(raw, dtype=np.uint8).reshape(self.tile_h, self.tile_w * 4)
            rows = np.cumsum(rows, axis=1, dtype=np.uint64).astype(np.uint8)       # byte-wise running sum
            planes = rows.reshape(self.tile_h, 4, self.tile_w)                      # most significant byte first
            raw = np.ascontiguousarray(planes[:, ::-1, :].transpose(0, 2, 1)).tobytes()
        return np.frombuffer(raw, dtype="<f4").reshape(self.tile_h, self.tile_w)

    def read_bbox(self, west: float, south: float, east: float, north: float):
        """Pixels covering the box as (array, lon0, lat0) with lon0/lat0 the west/north edge of the array's [0, 0]
        pixel. Nodata becomes NaN."""
        c0 = max(0, int(np.floor((west - self.x0) / self.dx)))
        c1 = min(self.width, int(np.ceil((east - self.x0) / self.dx)))
        r0 = max(0, int(np.floor((self.y0 - north) / self.dy)))
        r1 = min(self.height, int(np.ceil((self.y0 - south) / self.dy)))
        if c1 <= c0 or r1 <= r0:
            raise ValueError("bounding box is outside the raster")
        out = np.full((r1 - r0, c1 - c0), np.nan, dtype=np.float32)
        across = -(-self.width // self.tile_w)
        with open(self.path, "rb") as f:
            for tr in range(r0 // self.tile_h, (r1 - 1) // self.tile_h + 1):
                for tc in range(c0 // self.tile_w, (c1 - 1) // self.tile_w + 1):
                    tile = self._tile(f, tr * across + tc)
                    ra, ca = tr * self.tile_h, tc * self.tile_w
                    a0, a1 = max(r0, ra), min(r1, ra + self.tile_h)
                    b0, b1 = max(c0, ca), min(c1, ca + self.tile_w)
                    out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = tile[a0 - ra:a1 - ra, b0 - ca:b1 - ca]
        if self.nodata is not None:
            out[out == np.float32(self.nodata)] = np.nan
        return out, self.x0 + c0 * self.dx, self.y0 - r0 * self.dy
