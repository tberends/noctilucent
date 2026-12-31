"""Tests for the ground image maths. Skipped without Pillow (optional group `ground`)."""

import numpy as np
import pytest

pytest.importorskip("PIL")

from src import ground_texture as ground
from src.trajectory import project_local


def test_terrarium_decoding():
    # 128 * 256 - 32768 = 0 m; one green step is 1 m, one blue step 1/256 m.
    pixels = np.array([[128, 0, 0], [128, 10, 128], [127, 255, 0]], dtype=np.uint8)
    assert ground.decode_terrarium(pixels) == pytest.approx([0.0, 10.5, -1.0])


def test_tile_coordinates_at_the_origin_and_the_mercator_edge():
    assert ground.tile_x(0.0, 7) == pytest.approx(64.0)
    assert ground.tile_y(0.0, 7) == pytest.approx(64.0)
    assert ground.tile_y(85.0511287798, 7) == pytest.approx(0.0, abs=1e-6)


def test_shade_is_neutral_on_flat_land_and_the_same_at_every_resolution():
    assert np.allclose(ground.hillshade(np.full((5, 5), 42.0), 70.0), 1.0)
    # One plane, 5 m per km up to the east, sampled at 400 m and at 100 m.
    coarse = np.tile(np.arange(6) * 2.0, (6, 1))
    fine = np.tile(np.arange(6) * 0.5, (6, 1))
    assert ground.hillshade(coarse, 400.0) == pytest.approx(
        ground.hillshade(fine, 100.0)
    )
    assert (
        ground.hillshade(coarse, 400.0)[0, 0] > 1
    )  # rises away from the light in the west


def test_smoothing_keeps_a_constant_and_the_total():
    assert np.allclose(ground.smooth(np.full((9, 9), 3.0), 1.5), 3.0)
    spike = np.zeros((21, 21))
    spike[10, 10] = 1.0
    blurred = ground.smooth(spike, 1.5)
    assert blurred.sum() == pytest.approx(1.0)
    assert blurred[10, 8] == pytest.approx(blurred[8, 10])


@pytest.mark.parametrize(
    "area", [ground.wide_area(64), ground.detail_area(52.1, 5.18, 64)]
)
def test_resampling_keeps_every_pixel_in_place(area):
    columns, rows = (
        ground.tile_x(area.lon_deg, area.zoom),
        ground.tile_y(area.lat_deg, area.zoom),
    )
    x0, x1, y0, y1 = (int(f(v)) for v in (columns, rows) for f in (np.min, np.max))
    along_x = (np.arange((x1 - x0 + 1) * ground.TILE_PX) + 0.5) / ground.TILE_PX + x0
    along_y = (np.arange((y1 - y0 + 1) * ground.TILE_PX) + 0.5) / ground.TILE_PX + y0
    # A mosaic that stores its own tile coordinate must return that of the output pixel.
    shape = (len(along_y), len(along_x))
    stored_x = np.broadcast_to(along_x[None, :], shape)
    stored_y = np.broadcast_to(along_y[:, None], shape)
    assert ground.resample(stored_x, x0, y0, area) == pytest.approx(columns, abs=1e-3)
    assert ground.resample(stored_y, x0, y0, area) == pytest.approx(rows, abs=1e-3)


def test_detail_pixels_are_linear_in_projected_km():
    area = ground.detail_area(52.1, 5.18, 28)
    east, north = project_local(area.lat_deg, area.lon_deg, 52.1, 5.18)
    assert east[0] == pytest.approx(np.arange(-85, 190, 10), abs=1e-6)
    assert north[:, 0] == pytest.approx(np.arange(125, -150, -10), abs=1e-6)


def _message(number: int, payload: bytes) -> bytes:
    assert len(payload) < 128
    return bytes([number << 3 | 2, len(payload)]) + payload


def test_water_polygon_with_an_island():
    def ring(x: int, y: int, *steps: tuple[int, int]) -> list[int]:
        zigzag = [v * 2 if v >= 0 else -v * 2 - 1 for step in steps for v in step]
        first = [v * 2 if v >= 0 else -v * 2 - 1 for v in (x, y)]
        return [9, *first, 26, *zigzag, 15]

    # Extent 16: water over the left half, with an island of 4 by 4 units inside it.
    outer = ring(0, 0, (8, 0), (0, 16), (-8, 0))
    # The cursor stands at (0, 16) after the outer ring.
    island = ring(2, -10, (0, 4), (4, 0), (0, -4))
    feature = bytes([3 << 3, 3]) + _message(4, bytes(outer + island))
    layer = _message(1, b"water") + _message(2, feature) + bytes([5 << 3, 16])
    share = ground.decode_water(_message(3, layer))
    per_unit = ground.TILE_PX // 16
    assert share[per_unit, per_unit] == 255
    assert share[8 * per_unit, 4 * per_unit] == 0
    assert share[per_unit, 12 * per_unit] == 0
