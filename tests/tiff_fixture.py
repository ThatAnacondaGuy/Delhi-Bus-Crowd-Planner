"""Write small tiled float32 GeoTIFFs (and a TIFF-flavoured LZW encoder) for the reader and findings tests."""
import struct
import zlib

import numpy as np


def lzw_encode(data: bytes) -> bytes:
    """TIFF LZW: MSB first, early change, clear code first, restart before the table fills."""
    out, bits, nbits = bytearray(), 0, 0

    def emit(code: int, width: int):
        nonlocal bits, nbits
        bits = (bits << width) | code
        nbits += width
        while nbits >= 8:
            out.append((bits >> (nbits - 8)) & 0xFF)
            nbits -= 8
        bits &= (1 << nbits) - 1

    def fresh():
        return {bytes([i]): i for i in range(256)}, 258, 9

    table, nxt, width = fresh()
    emit(256, width)
    w = b""
    for b in data:
        c = bytes([b])
        if w + c in table:
            w += c
            continue
        emit(table[w], width)
        table[w + c] = nxt
        nxt += 1
        if nxt == (1 << width) and width < 12:
            width += 1
        if nxt >= 4093:
            emit(256, width)
            table, nxt, width = fresh()
        w = c
    if w:
        emit(table[w], width)
    emit(257, width)
    if nbits:
        out.append((bits << (8 - nbits)) & 0xFF)
    return bytes(out)


def _fp_predict(tile: np.ndarray) -> bytes:
    h, w = tile.shape
    raw = np.ascontiguousarray(tile.astype("<f4")).view(np.uint8).reshape(h, w, 4)
    planes = raw[:, :, ::-1].transpose(0, 2, 1).reshape(h, 4 * w)          # most significant byte first
    diff = planes.copy()
    diff[:, 1:] = (planes[:, 1:].astype(np.int16) - planes[:, :-1].astype(np.int16)).astype(np.uint8)
    return diff.tobytes()


def write_geotiff(path, arr: np.ndarray, lon0: float, lat0: float, px: float, tile: int = 16,
                  compression: str = "none", predictor: bool = False, nodata: float = -99999.0):
    """arr[row, col], pixel [0, 0] has its north-west corner at (lon0, lat0), square pixels of `px` degrees."""
    h, w = arr.shape
    across, down = -(-w // tile), -(-h // tile)
    blobs = []
    for tr in range(down):
        for tc in range(across):
            t = np.full((tile, tile), nodata, dtype="<f4")
            sub = arr[tr * tile:(tr + 1) * tile, tc * tile:(tc + 1) * tile]
            t[:sub.shape[0], :sub.shape[1]] = sub
            raw = _fp_predict(t) if predictor else t.astype("<f4").tobytes()
            if compression == "lzw":
                raw = lzw_encode(raw)
            elif compression == "deflate":
                raw = zlib.compress(raw)
            blobs.append(raw)
    comp = {"none": 1, "lzw": 5, "deflate": 8}[compression]
    body = bytearray(b"II*\x00\x00\x00\x00\x00")
    offsets, counts = [], []
    for b in blobs:
        offsets.append(len(body))
        counts.append(len(b))
        body += b
    entries = []                                    # (tag, type, count, inline bytes or ("ptr", payload))

    def short(tag, v):
        entries.append((tag, 3, 1, struct.pack("<H", v).ljust(4, b"\x00")))

    short(256, w)
    short(257, h)
    short(258, 32)
    short(259, comp)
    short(277, 1)
    if predictor:
        short(317, 3)
    short(322, tile)
    short(323, tile)
    entries.append((324, 4, len(offsets), ("ptr", struct.pack(f"<{len(offsets)}I", *offsets))))
    entries.append((325, 4, len(counts), ("ptr", struct.pack(f"<{len(counts)}I", *counts))))
    short(339, 3)
    entries.append((33550, 12, 3, ("ptr", struct.pack("<3d", px, px, 0.0))))
    entries.append((33922, 12, 6, ("ptr", struct.pack("<6d", 0, 0, 0, lon0, lat0, 0))))
    nd = f"{nodata:g}".encode() + b"\x00"
    entries.append((42113, 2, len(nd), ("ptr", nd)))
    entries.sort(key=lambda e: e[0])
    dir_off = len(body)
    extra_at = dir_off + 2 + 12 * len(entries) + 4
    ifd, extra = bytearray(struct.pack("<H", len(entries))), bytearray()
    for tag, typ, cnt, val in entries:
        if isinstance(val, tuple):
            val = struct.pack("<I", extra_at + len(extra))
            extra += entries_payload(entries, tag) + b"\x00" * (len(entries_payload(entries, tag)) % 2)
        ifd += struct.pack("<HHI", tag, typ, cnt) + val
    ifd += struct.pack("<I", 0)
    body[4:8] = struct.pack("<I", dir_off)
    with open(path, "wb") as f:
        f.write(bytes(body) + bytes(ifd) + bytes(extra))


def entries_payload(entries, tag):
    return next(e[3][1] for e in entries if e[0] == tag)
