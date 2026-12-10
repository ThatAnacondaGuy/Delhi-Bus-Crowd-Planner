"""The numpy GeoTIFF reader: LZW, Deflate, the floating-point predictor, windows across tiles, nodata."""
from pathlib import Path

import numpy as np
import pytest

from src.pipeline.geotiff import GeoTiff, lzw_decode
from tests.tiff_fixture import lzw_encode, write_geotiff

REAL = Path(__file__).resolve().parents[1] / "data" / "raw" / "worldpop" / "ind_ppp_2020_1km.tif"


def grid():
    rng = np.random.default_rng(3)
    a = rng.uniform(0, 5000, size=(40, 70)).astype("float32")
    a[5, 6] = -99999.0
    return a


def test_lzw_roundtrip_crosses_every_code_width():
    rng = np.random.default_rng(1)
    data = bytes(rng.integers(0, 40, size=200_000, dtype=np.uint8)) + bytes(range(256)) * 50
    assert lzw_decode(lzw_encode(data), len(data)) == data


@pytest.mark.parametrize("compression", ["none", "deflate", "lzw"])
@pytest.mark.parametrize("predictor", [False, True])
def test_reads_every_supported_flavour(tmp_path, compression, predictor):
    a = grid()
    p = tmp_path / "g.tif"
    write_geotiff(p, a, lon0=77.0, lat0=29.0, px=0.01, compression=compression, predictor=predictor)
    g = GeoTiff.open(p)
    assert (g.width, g.height) == (70, 40) and g.nodata == -99999.0
    got, lon0, lat0 = g.read_bbox(77.0, 28.6, 77.7, 29.0)
    want = a.copy()
    want[want == -99999.0] = np.nan
    assert np.array_equal(got, want, equal_nan=True)
    assert (round(lon0, 6), round(lat0, 6)) == (77.0, 29.0)


def test_window_spans_tiles_and_keeps_its_origin(tmp_path):
    a = grid()
    p = tmp_path / "g.tif"
    write_geotiff(p, a, lon0=77.0, lat0=29.0, px=0.01, compression="lzw", predictor=True)
    g = GeoTiff.open(p)
    # rows 10..29, cols 12..39 straddle tile borders at 16 and 32
    got, lon0, lat0 = g.read_bbox(77.125, 28.705, 77.395, 28.895)
    assert np.isclose(lon0, 77.12) and np.isclose(lat0, 28.90)
    r0, c0 = 10, 12
    assert np.array_equal(got, a[r0:r0 + got.shape[0], c0:c0 + got.shape[1]])


def test_outside_box_and_unsupported_files_are_refused(tmp_path):
    p = tmp_path / "g.tif"
    write_geotiff(p, grid(), lon0=77.0, lat0=29.0, px=0.01)
    with pytest.raises(ValueError):
        GeoTiff.open(p).read_bbox(10, 10, 11, 11)
    bad = tmp_path / "bad.tif"
    bad.write_bytes(b"not a tiff at all")
    with pytest.raises(ValueError):
        GeoTiff.open(bad)


@pytest.mark.skipif(not REAL.exists(), reason="WorldPop raster is not in data/raw/worldpop")
def test_real_worldpop_tile_matches_the_known_delhi_total():
    from src.pipeline.findings import load_boundary, load_cells
    cells, totals = load_cells(REAL, load_boundary())
    assert round(totals["residents_inside_boundary"]) == 19_771_808      # same figure rasterio gave in the open-data study
    assert totals["populated_cells"] == 1969 and len(cells) == 1969
