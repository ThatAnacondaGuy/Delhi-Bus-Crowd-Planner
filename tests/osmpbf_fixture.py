"""Hand-built OpenStreetMap .osm.pbf files for tests (no protobuf library): dense nodes, plain nodes and ways."""
import struct
import zlib

from tests.pbfixture import ld, varint, vint


def zz(n: int) -> int:
    return (n << 1) ^ (n >> 63)


def packed(values, signed=False) -> bytes:
    return b"".join(varint(zz(v) if signed else v) for v in values)


def delta(values):
    out, prev = [], 0
    for v in values:
        out.append(v - prev)
        prev = v
    return out


def blob(kind: bytes, payload: bytes, compress=True) -> bytes:
    body = (ld(3, zlib.compress(payload)) if compress else ld(1, payload)) + vint(2, len(payload))
    head = ld(1, kind) + vint(3, len(body))
    return struct.pack(">I", len(head)) + head + body


def string_table(strings):
    return ld(1, b"".join(ld(1, s.encode()) for s in [""] + strings))


def block(strings, groups, granularity=100, lat_off=0, lon_off=0) -> bytes:
    out = string_table(strings) + b"".join(ld(2, g) for g in groups)
    out += vint(17, granularity)
    if lat_off:
        out += vint(19, lat_off & ((1 << 64) - 1))
    if lon_off:
        out += vint(20, lon_off & ((1 << 64) - 1))
    return out


def dense_group(nodes, strings, granularity=100):
    """nodes: [(id, lat, lon, {tag: value})]; tag strings must appear in `strings` (index + 1 in the table)."""
    idx = {s: i + 1 for i, s in enumerate(strings)}
    kv = []
    for _i, _la, _lo, tags in nodes:
        for k, v in tags.items():
            kv += [idx[k], idx[v]]
        kv.append(0)
    scale = 1e9 / granularity
    dense = (ld(1, packed(delta([n[0] for n in nodes]), True))
             + ld(8, packed(delta([round(n[1] * scale) for n in nodes]), True))
             + ld(9, packed(delta([round(n[2] * scale) for n in nodes]), True)) + ld(10, packed(kv)))
    return ld(2, dense)


def way_group(ways, strings):
    """ways: [(id, [node ids], {tag: value})]."""
    idx = {s: i + 1 for i, s in enumerate(strings)}
    out = b""
    for wid, refs, tags in ways:
        out += ld(3, vint(1, wid) + ld(2, packed([idx[k] for k in tags])) + ld(3, packed([idx[v] for v in tags.values()]))
                  + ld(8, packed(delta(refs), True)))
    return out


def write_pbf(path, nodes, ways=(), plain_nodes=()):
    """A one-block file. `plain_nodes` are written as non-dense Node messages after the dense ones."""
    words = sorted({w for n in nodes for kv in n[3].items() for w in kv} | {w for _i, _r, t in ways for kv in t.items() for w in kv}
                   | {w for p in plain_nodes for kv in p[3].items() for w in kv})
    groups = [dense_group(nodes, words)] if nodes else []
    if plain_nodes:
        idx = {s: i + 1 for i, s in enumerate(words)}
        g = b""
        for nid, la, lo, tags in plain_nodes:
            g += ld(1, vint(1, zz(nid)) + ld(2, packed([idx[k] for k in tags])) + ld(3, packed([idx[v] for v in tags.values()]))
                    + vint(8, zz(round(la * 1e7))) + vint(9, zz(round(lo * 1e7))))
        groups.append(g)
    if ways:
        groups.append(way_group(ways, words))
    data = blob(b"OSMHeader", ld(4, b"OsmSchema-V0.6")) + blob(b"OSMData", block(words, groups))
    with open(path, "wb") as fh:
        fh.write(data)
    return path
