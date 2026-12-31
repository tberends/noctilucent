"""Build the ground images of the 3D view. Run by hand, not by the daily job.

    python -m src.ground_texture --cache <directory>

Two styles (relief and satellite), each with one wide image for the whole area and one
sharp image around every station. Both styles share the same grid, so switching between
them does not move the ground.

Sources: Mapterhorn elevation and Sentinel-2 tiles (contains modified Copernicus Sentinel
data) and water outlines from OpenStreetMap through OpenFreeMap. Needs the optional
dependency group `ground`.
"""

import argparse
import io
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw

from src.stations import STATIONS
from src.trajectory import (
    DETAIL_EAST_KM,
    DETAIL_NORTH_KM,
    GROUND_LAT_DEG,
    GROUND_LON_DEG,
    unproject_local,
)

OUTPUT_DIR = Path("app/images")
WIDE_SIZE, WIDE_ZOOM = 2560, 7
DETAIL_SIZE, DETAIL_ZOOM = 4096, 10
TILE_PX = 512
MAX_WORKERS = 4
TIMEOUT_S = 60
HEADERS = {"User-Agent": "ground-texture-builder/1.0"}

ELEVATION_URL = "https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"
IMAGERY_URL = "https://tiles.mapterhorn.com/imagery/{z}/{x}/{y}.webp"
WATER_TILEJSON_URL = "https://tiles.openfreemap.org/planet"

SEA_RELIEF = np.array([0.050, 0.095, 0.165])
SEA_SATELLITE = np.array([0.055, 0.110, 0.205])
LAND_LOW = np.array([0.12, 0.19, 0.29])
LAND_HIGH = np.array([0.34, 0.45, 0.58])
# Slopes are exaggerated for the shading, otherwise the lowlands look empty.
SHADE_EXAGGERATION = 10.0
SATELLITE_BRIGHTNESS = 0.25


@dataclass(frozen=True)
class Area:
    """Pixel centres of one output image in degrees, with the pixel size in m."""

    lon_deg: np.ndarray
    lat_deg: np.ndarray
    pixel_m: float
    zoom: int


def wide_area(size: int = WIDE_SIZE) -> Area:
    """The whole region, linear in longitude and latitude."""
    share = (np.arange(size) + 0.5) / size
    lon = GROUND_LON_DEG[0] + share * (GROUND_LON_DEG[1] - GROUND_LON_DEG[0])
    lat = GROUND_LAT_DEG[1] - share * (GROUND_LAT_DEG[1] - GROUND_LAT_DEG[0])
    lon_grid, lat_grid = np.meshgrid(lon, lat)
    pixel_m = (GROUND_LAT_DEG[1] - GROUND_LAT_DEG[0]) / size * 111_195
    return Area(lon_grid, lat_grid, pixel_m, WIDE_ZOOM)


def detail_area(lat0_deg: float, lon0_deg: float, size: int = DETAIL_SIZE) -> Area:
    """The surroundings of one site, linear in projected km."""
    share = (np.arange(size) + 0.5) / size
    east = DETAIL_EAST_KM[0] + share * (DETAIL_EAST_KM[1] - DETAIL_EAST_KM[0])
    north = DETAIL_NORTH_KM[1] - share * (DETAIL_NORTH_KM[1] - DETAIL_NORTH_KM[0])
    lat, lon = unproject_local(*np.meshgrid(east, north), lat0_deg, lon0_deg)
    pixel_m = (DETAIL_NORTH_KM[1] - DETAIL_NORTH_KM[0]) / size * 1000
    return Area(lon, lat, pixel_m, DETAIL_ZOOM)


def tile_x(lon_deg: np.ndarray | float, zoom: int) -> np.ndarray:
    """Fractional Web Mercator column."""
    return (np.asarray(lon_deg) + 180.0) / 360.0 * 2**zoom


def tile_y(lat_deg: np.ndarray | float, zoom: int) -> np.ndarray:
    """Fractional Web Mercator row."""
    return (1 - np.arcsinh(np.tan(np.deg2rad(lat_deg))) / np.pi) / 2 * 2**zoom


def fetch(url: str, path: Path, missing_ok: bool = False) -> bytes | None:
    """Download once into the cache. A 404 returns None when `missing_ok`; other errors raise."""
    if path.exists():
        return path.read_bytes()
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT_S)
    if response.status_code == 404 and missing_ok:
        return None
    response.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    return response.content


def decode_terrarium(rgb: np.ndarray) -> np.ndarray:
    """Terrarium colours to elevation in m."""
    values = rgb.astype(np.float32)
    return values[..., 0] * 256 + values[..., 1] + values[..., 2] / 256 - 32768


def decode_rgb(blob: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(blob)).convert("RGB"))


def _varint(data: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7


def _fields(data: bytes) -> Iterator[tuple[int, int | bytes]]:
    """Field number and value of every entry in a protobuf message."""
    at = 0
    while at < len(data):
        key, at = _varint(data, at)
        kind = key & 7
        if kind == 0:
            value, at = _varint(data, at)
        elif kind == 2:
            length, at = _varint(data, at)
            value, at = data[at : at + length], at + length
        elif kind in (1, 5):
            length = 8 if kind == 1 else 4
            value, at = data[at : at + length], at + length
        else:
            raise ValueError(f"Onbekend protobuf-type {kind}")
        yield key >> 3, value


def _rings(geometry: bytes) -> Iterator[list[tuple[int, int]]]:
    """Closed rings of a vector tile polygon, in tile units."""
    at = x = y = 0
    ring: list[tuple[int, int]] = []
    while at < len(geometry):
        command, at = _varint(geometry, at)
        action, repeat = command & 7, command >> 3
        if action == 7:
            yield ring
            continue
        for _ in range(repeat):
            dx, at = _varint(geometry, at)
            dy, at = _varint(geometry, at)
            x += (dx >> 1) ^ -(dx & 1)
            y += (dy >> 1) ^ -(dy & 1)
            if action == 1:
                ring = []
            ring.append((x, y))


def decode_water(blob: bytes) -> np.ndarray:
    """Share of water (0 to 255) per pixel, from the `water` layer of a vector tile."""
    scale = 2
    canvas = Image.new("L", (TILE_PX * scale, TILE_PX * scale), 0)
    draw = ImageDraw.Draw(canvas)
    for number, layer in _fields(blob):
        if number != 3:
            continue
        entries = list(_fields(layer))
        if next(value for key, value in entries if key == 1) != b"water":
            continue
        extent = next((value for key, value in entries if key == 5), 4096)
        factor = TILE_PX * scale / extent
        for key, feature in entries:
            if key != 2:
                continue
            parts = dict(_fields(feature))
            if parts.get(3) != 3:  # only polygons
                continue
            for ring in _rings(parts[4]):
                points = np.asarray(ring, dtype=float)
                following = np.roll(points, -1, axis=0)
                area = np.sum(
                    points[:, 0] * following[:, 1] - following[:, 0] * points[:, 1]
                )
                # Outer rings have a positive area in tile units, holes (islands) a negative one.
                draw.polygon(
                    [tuple(p) for p in points * factor], fill=255 if area > 0 else 0
                )
    return np.asarray(canvas.resize((TILE_PX, TILE_PX), Image.Resampling.BOX))


def load_mosaic(
    url: str,
    name: str,
    area: Area,
    cache: Path,
    decode,
    empty: np.ndarray | int,
    missing_ok: bool,
) -> tuple[np.ndarray, int, int]:
    """Tiles covering the area as one array, plus the column and row of the first tile."""
    zoom = area.zoom
    columns, rows = tile_x(area.lon_deg, zoom), tile_y(area.lat_deg, zoom)
    x0, x1 = int(columns.min()), int(columns.max())
    y0, y1 = int(rows.min()), int(rows.max())
    empty = np.asarray(empty, dtype=np.uint8)
    shape = ((y1 - y0 + 1) * TILE_PX, (x1 - x0 + 1) * TILE_PX, *empty.shape)
    mosaic = np.empty(shape, dtype=np.uint8)
    mosaic[:] = empty
    tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

    def load(tile: tuple[int, int]) -> bytes | None:
        x, y = tile
        return fetch(
            url.format(z=zoom, x=x, y=y), cache / name / f"{zoom}-{x}-{y}", missing_ok
        )

    missing = 0
    with ThreadPoolExecutor(MAX_WORKERS) as pool:
        for (x, y), blob in zip(tiles, pool.map(load, tiles)):
            if blob is None:
                missing += 1
                continue
            tile = decode(blob)
            if tile.shape != (TILE_PX, TILE_PX, *empty.shape):
                raise ValueError(f"Onverwacht tegelformaat {tile.shape} in {name}")
            row, column = (y - y0) * TILE_PX, (x - x0) * TILE_PX
            mosaic[row : row + TILE_PX, column : column + TILE_PX] = tile
    print(f"{name} z{zoom}: {len(tiles)} tegels, {missing} zonder data")
    return mosaic, x0, y0


def resample(mosaic: np.ndarray, x0: int, y0: int, area: Area) -> np.ndarray:
    """Bilinear resampling from Web Mercator pixels to the pixels of the area."""
    result = np.empty((*area.lon_deg.shape, *mosaic.shape[2:]), dtype=np.float32)
    # In blocks of rows, to keep memory use low.
    for start in range(0, len(result), 256):
        block = slice(start, start + 256)
        x = (tile_x(area.lon_deg[block], area.zoom) - x0) * TILE_PX - 0.5
        y = (tile_y(area.lat_deg[block], area.zoom) - y0) * TILE_PX - 0.5
        x = np.clip(x, 0, mosaic.shape[1] - 1.001)
        y = np.clip(y, 0, mosaic.shape[0] - 1.001)
        column, row = x.astype(int), y.astype(int)
        fx, fy = (x - column).astype(np.float32), (y - row).astype(np.float32)
        if mosaic.ndim == 3:
            fx, fy = fx[..., None], fy[..., None]
        upper = mosaic[row, column] * (1 - fx) + mosaic[row, column + 1] * fx
        lower = mosaic[row + 1, column] * (1 - fx) + mosaic[row + 1, column + 1] * fx
        result[block] = upper * (1 - fy) + lower * fy
    return result


def hillshade(elevation_m: np.ndarray, pixel_m: float) -> np.ndarray:
    """Relative brightness, 1 on flat land, lit from the north-west."""
    down, right = np.gradient(elevation_m, pixel_m / SHADE_EXAGGERATION)
    shade = (right + down + 1) / np.sqrt(right**2 + down**2 + 1)
    return np.clip(shade, 0.4, 1.7)


def smooth(values: np.ndarray, sigma_px: float) -> np.ndarray:
    """Gaussian blur; the edges repeat the outermost pixel. A sigma of 0 changes nothing."""
    if sigma_px <= 0:
        return values
    reach = int(np.ceil(3 * sigma_px))
    weights = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma_px) ** 2)
    weights /= weights.sum()
    for axis in (0, 1):
        padding = [(reach, reach) if a == axis else (0, 0) for a in (0, 1)]
        padded = np.pad(values, padding, mode="edge")
        size = values.shape[axis]
        values = sum(
            weight * np.take(padded, np.arange(i, i + size), axis=axis)
            for i, weight in enumerate(weights)
        ).astype(np.float32)
    return values


def save(image: np.ndarray, path: Path, quality: int) -> None:
    pixels = (np.clip(image, 0, 1) * 255).round().astype(np.uint8)
    Image.fromarray(pixels).save(path, quality=quality, method=6)
    print(f"{path}: {path.stat().st_size / 1e6:.2f} MB")


def build_area(
    area: Area, name: str, cache: Path, output: Path, water_url: str, gain: float | None
) -> float:
    """Write both styles for one area. Returns the brightness gain of the satellite image."""
    # Terrarium (128, 0, 0) is 0 m: elevation tiles are missing over open sea.
    raw, x0, y0 = load_mosaic(
        ELEVATION_URL,
        "elevation",
        area,
        cache,
        decode_rgb,
        np.array([128, 0, 0]),
        missing_ok=True,
    )
    # Decode before resampling: interpolated Terrarium colours are not valid heights.
    elevation_m = resample(decode_terrarium(raw), x0, y0, area)
    raw, x0, y0 = load_mosaic(
        IMAGERY_URL,
        "imagery",
        area,
        cache,
        decode_rgb,
        np.array([0, 0, 0]),
        missing_ok=False,
    )
    imagery = resample(raw, x0, y0, area) / 255
    raw, x0, y0 = load_mosaic(
        water_url, "water", area, cache, decode_water, 0, missing_ok=False
    )
    water = (resample(raw, x0, y0, area) / 255)[..., None]

    # Shade forms of about 150 m and up. Smaller ones are trees and buildings.
    shade = hillshade(
        smooth(elevation_m, max(0.0, 150 / area.pixel_m - 0.4)), area.pixel_m
    )
    shade = shade[..., None]
    height_share = (np.clip(elevation_m / 600, 0, 1) ** 0.6)[..., None]
    relief = (LAND_LOW * (1 - height_share) + LAND_HIGH * height_share) * shade**1.3
    save(
        relief * (1 - water) + SEA_RELIEF * water,
        output / f"ground-{name}-relief.webp",
        78,
    )

    # Desaturate and fix the median land brightness, so the track stays the brightest element.
    grey = imagery.mean(axis=2, keepdims=True)
    muted = (grey + (imagery - grey) * 0.72) * np.array([0.92, 1.0, 1.10])
    if gain is None:
        gain = SATELLITE_BRIGHTNESS / float(
            np.median(muted.mean(axis=2)[water[..., 0] < 0.1])
        )
    satellite = muted * gain * shade**0.7
    save(
        satellite * (1 - water) + SEA_SATELLITE * water,
        output / f"ground-{name}-satellite.webp",
        74,
    )
    return gain


def build(cache: Path, output: Path = OUTPUT_DIR) -> None:
    """Write the wide images and the sharp images of every station."""
    response = requests.get(WATER_TILEJSON_URL, headers=HEADERS, timeout=TIMEOUT_S)
    response.raise_for_status()
    water_url = response.json()["tiles"][0]
    gain = build_area(wide_area(), "wide", cache, output, water_url, None)
    for station in STATIONS.values():
        area = detail_area(station.lat, station.lon)
        build_area(area, station.slug, cache, output, water_url, gain)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--cache", type=Path, required=True, help="map voor gedownloade tegels"
    )
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR)
    arguments = parser.parse_args()
    build(arguments.cache, arguments.output)
