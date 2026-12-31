"""Reconstruct balloon trajectories from FM35 wind profiles.

FM35 has no position or time per level. The path is therefore an estimate: the balloon
drifts with the measured wind and rises at a constant rate. It is not a GPS track.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.sounding_plot import _interp_direction, _interp_profile
from src.sounding_store import MS_TO_KNOTS
from src.stations import Station

EARTH_RADIUS_M = 6_371_000.0
ASCENT_RATE_M_S = 5.0
STEP_S = 30.0
YEAR_STEP_S = 90.0  # 450 m, to keep a year of paths small enough to download

# Column order of the exported samples. Height and elapsed time follow from the index:
# elapsed_s = index * step_s and height_m = base_height_m + index * step_s * ascent_rate_m_s.
SCALAR_FIELDS = ["PRES", "TEMP", "RELH", "MIXR", "THTA", "SKNT"]
POSITION_FIELDS = ["east_km", "north_km", "lat_deg", "lon_deg"]
TRAJECTORY_FIELDS = [*POSITION_FIELDS, *SCALAR_FIELDS, "DRCT"]

# The export stores each value as a 16-bit integer times this step, in the unit of the
# field. Latitude and longitude are stored relative to the station.
FIELD_STEPS = {
    "east_km": 0.02,
    "north_km": 0.02,
    "lat_deg": 0.0002,
    "lon_deg": 0.0002,
    "PRES": 0.1,
    "TEMP": 0.01,
    "RELH": 0.01,
    "MIXR": 0.001,
    "THTA": 0.1,
    "SKNT": 0.01,
    "DRCT": 0.1,
}
MISSING = -32768

# Area of the wide ground image, linear in longitude and latitude.
GROUND_LON_DEG = (-1.0, 14.0)
GROUND_LAT_DEG = (48.5, 57.5)
GROUND_MESH_SIZE = 33
# Area of the sharp ground image around each site, linear in projected km. It is shifted
# to the east because the balloons drift that way.
DETAIL_EAST_KM = (-90.0, 190.0)
DETAIL_NORTH_KM = (-150.0, 130.0)


@dataclass(frozen=True)
class Trajectory:
    """One resampled ascent. `samples` has one row per time step and TRAJECTORY_FIELDS as columns."""

    base_height_m: float
    top_height_m: float
    step_s: float
    ascent_rate_m_s: float
    samples: pd.DataFrame


def project_local(
    lat_deg: np.ndarray | float,
    lon_deg: np.ndarray | float,
    lat0_deg: float,
    lon0_deg: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Azimuthal equidistant projection around the launch site, in km east and km north.

    Distance and bearing from the site are exact on a sphere of 6371 km.
    """
    lat, lon = np.deg2rad(lat_deg), np.deg2rad(lon_deg)
    lat0, lon0 = np.deg2rad(lat0_deg), np.deg2rad(lon0_deg)
    dlon = lon - lon0
    cos_c = np.sin(lat0) * np.sin(lat) + np.cos(lat0) * np.cos(lat) * np.cos(dlon)
    c = np.arccos(np.clip(cos_c, -1.0, 1.0))
    # c / sin(c) tends to 1 at the site itself.
    scale = np.where(c < 1e-9, 1.0, c / np.where(c < 1e-9, 1.0, np.sin(c)))
    radius_km = EARTH_RADIUS_M / 1000.0
    east = radius_km * scale * np.cos(lat) * np.sin(dlon)
    north = (
        radius_km
        * scale
        * (np.cos(lat0) * np.sin(lat) - np.sin(lat0) * np.cos(lat) * np.cos(dlon))
    )
    return east, north


def unproject_local(
    east_km: np.ndarray | float,
    north_km: np.ndarray | float,
    lat0_deg: float,
    lon0_deg: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Inverse of project_local: km east and north of the site to latitude and longitude."""
    east, north = np.asarray(east_km, dtype=float), np.asarray(north_km, dtype=float)
    lat0 = np.deg2rad(lat0_deg)
    distance_km = np.hypot(east, north)
    c = distance_km / (EARTH_RADIUS_M / 1000.0)
    safe_km = np.where(distance_km < 1e-9, 1.0, distance_km)
    lat = np.arcsin(
        np.clip(
            np.cos(c) * np.sin(lat0) + north / safe_km * np.sin(c) * np.cos(lat0),
            -1.0,
            1.0,
        )
    )
    dlon = np.arctan2(
        east / safe_km * np.sin(c),
        np.cos(lat0) * np.cos(c) - north / safe_km * np.sin(lat0) * np.sin(c),
    )
    return np.rad2deg(lat), lon0_deg + np.rad2deg(dlon)


def reconstruct_trajectory(
    levels: pd.DataFrame,
    lat_deg: float,
    lon_deg: float,
    ascent_rate_m_s: float = ASCENT_RATE_M_S,
) -> pd.DataFrame:
    """Integrate the wind of one sounding into a path above the launch site.

    `levels` holds FM35 rows with HGHT (geopotential height, m above sea level), SKNT (kt)
    and DRCT (degrees the wind blows from). Each layer uses the mean of the wind components
    at its lower and upper level.

    Levels without height, speed or direction are left out, so the path starts at the lowest
    and ends at the highest level with wind. Geopotential height is used as altitude; at
    30 km it is about 0.14 km below geometric height.

    Returns columns height_m, elapsed_s, lat_deg, lon_deg. Empty when fewer than two levels
    have wind.
    """
    if not ascent_rate_m_s > 0:
        raise ValueError(f"ascent_rate_m_s must be positive, got {ascent_rate_m_s}")
    columns = ["height_m", "elapsed_s", "lat_deg", "lon_deg"]
    wind = levels.dropna(subset=["HGHT", "SKNT", "DRCT"]).sort_values(
        "HGHT", kind="mergesort"
    )
    wind = wind.drop_duplicates(subset="HGHT", keep="first")
    if len(wind) < 2:
        return pd.DataFrame(columns=columns, dtype=float)

    height_m = wind["HGHT"].to_numpy(dtype=float)
    speed_m_s = wind["SKNT"].to_numpy(dtype=float) / MS_TO_KNOTS
    from_rad = np.deg2rad(wind["DRCT"].to_numpy(dtype=float))
    u_m_s = -speed_m_s * np.sin(from_rad)
    v_m_s = -speed_m_s * np.cos(from_rad)

    layer_s = np.diff(height_m) / ascent_rate_m_s
    east_m = (u_m_s[1:] + u_m_s[:-1]) / 2 * layer_s
    north_m = (v_m_s[1:] + v_m_s[:-1]) / 2 * layer_s

    lat_rad = np.deg2rad(lat_deg) + np.concatenate(
        [[0.0], np.cumsum(north_m / EARTH_RADIUS_M)]
    )
    mid_lat_rad = (lat_rad[1:] + lat_rad[:-1]) / 2
    lon_step_rad = east_m / (EARTH_RADIUS_M * np.cos(mid_lat_rad))
    lon_rad = np.deg2rad(lon_deg) + np.concatenate([[0.0], np.cumsum(lon_step_rad)])
    return pd.DataFrame(
        {
            "height_m": height_m,
            "elapsed_s": (height_m - height_m[0]) / ascent_rate_m_s,
            "lat_deg": np.rad2deg(lat_rad),
            "lon_deg": np.rad2deg(lon_rad),
        }
    )


def _within(heights: np.ndarray, values: np.ndarray, target: np.ndarray) -> np.ndarray:
    """True where `target` lies inside the measured range of `values`."""
    valid = heights[np.isfinite(heights) & np.isfinite(values)]
    if len(valid) < 2:
        return np.zeros(len(target), dtype=bool)
    return (target >= valid.min()) & (target <= valid.max())


def resample_trajectory(
    levels: pd.DataFrame,
    lat_deg: float,
    lon_deg: float,
    step_s: float = STEP_S,
    ascent_rate_m_s: float = ASCENT_RATE_M_S,
) -> Trajectory | None:
    """Put path and measured values on a fixed time step, without extrapolation.

    The last sample is the last whole step at or below the highest level with wind, so up to
    one step (150 m by default) of the top is not sampled. Values outside the measured range
    of a variable are NaN. Returns None when there are too few wind levels for a path.
    """
    if not step_s > 0:
        raise ValueError(f"step_s must be positive, got {step_s}")
    path = reconstruct_trajectory(levels, lat_deg, lon_deg, ascent_rate_m_s)
    if path.empty:
        return None
    path_height = path["height_m"].to_numpy()
    base, top = float(path_height[0]), float(path_height[-1])
    # The small tolerance keeps the top itself when it falls exactly on a step.
    count = int(np.floor((top - base) / (step_s * ascent_rate_m_s) + 1e-9)) + 1
    if count < 2:
        return None
    target = np.minimum(base + np.arange(count) * step_s * ascent_rate_m_s, top)

    # The wind is taken as constant within a layer, so the path is linear between levels.
    east_km, north_km = project_local(
        path["lat_deg"], path["lon_deg"], lat_deg, lon_deg
    )
    samples = {
        "east_km": np.interp(target, path_height, east_km),
        "north_km": np.interp(target, path_height, north_km),
        "lat_deg": np.interp(target, path_height, path["lat_deg"]),
        "lon_deg": np.interp(target, path_height, path["lon_deg"]),
    }
    level_height = levels["HGHT"].to_numpy(dtype=float)
    for name in SCALAR_FIELDS:
        values = levels[name].to_numpy(dtype=float)
        filled = _interp_profile(level_height, values, target)
        samples[name] = np.where(_within(level_height, values, target), filled, np.nan)
    direction = levels["DRCT"].to_numpy(dtype=float)
    filled = _interp_direction(level_height, direction, target)
    samples["DRCT"] = np.where(_within(level_height, direction, target), filled, np.nan)
    return Trajectory(
        base_height_m=base,
        top_height_m=top,
        step_s=step_s,
        ascent_rate_m_s=ascent_rate_m_s,
        samples=pd.DataFrame(samples)[TRAJECTORY_FIELDS],
    )


def quantise(values: np.ndarray, step: float) -> np.ndarray:
    """Values as whole multiples of `step` in int16, NaN as MISSING. Raises on overflow."""
    values = np.asarray(values, dtype=float)
    missing = np.isnan(values)
    scaled = np.round(np.where(missing, 0.0, values) / step)
    if np.abs(scaled).max(initial=0.0) > 32767:
        raise ValueError(
            f"Value {np.abs(values[~missing]).max()} does not fit in steps of {step}"
        )
    return np.where(missing, MISSING, scaled).astype("<i2")


def ground_payload(site: Station) -> dict:
    """Image files of the 3D ground with their position in projected km."""
    lon, lat = np.meshgrid(
        np.linspace(*GROUND_LON_DEG, GROUND_MESH_SIZE),
        np.linspace(*reversed(GROUND_LAT_DEG), GROUND_MESH_SIZE),
    )
    east, north = project_local(lat, lon, site.lat, site.lon)

    def files(area: str) -> dict[str, str]:
        return {
            style: f"app/images/ground-{area}-{style}.webp"
            for style in ("relief", "satellite")
        }

    return {
        # Vertices run from west to east, then from north to south.
        "wide": {
            "files": files("wide"),
            "size": GROUND_MESH_SIZE,
            "eastKm": np.round(east.ravel(), 2).tolist(),
            "northKm": np.round(north.ravel(), 2).tolist(),
        },
        "detail": {
            "files": files(site.slug),
            "eastKm": list(DETAIL_EAST_KM),
            "northKm": list(DETAIL_NORTH_KM),
        },
    }


def export_trajectories(
    profiles: pd.DataFrame,
    times: np.ndarray,
    tropopause_m: np.ndarray,
    column_ends: list[int],
    site: Station,
    path: Path,
    step_s: float = STEP_S,
) -> tuple[int, int]:
    """Write the paths of the soundings at `times` to `path` (.bin) and a .json next to it.

    `column_ends` links the soundings to the columns of the chart grid: column i holds the
    soundings from column_ends[i - 1] up to, but not including, column_ends[i].

    The binary file holds one block per sounding with a path; within a block the fields
    follow each other in the order of TRAJECTORY_FIELDS. A sounding with too little wind data
    has count 0. Returns the number of paths and the file size in bytes.
    """
    chosen = profiles[profiles["time"].isin(times)]
    levels = {stamp: group for stamp, group in chosen.groupby("time", sort=False)}
    ascents: dict[str, list] = {"offset": [], "count": [], "baseM": [], "topM": []}
    blocks, offset = [], 0
    for stamp in times:
        ascent = resample_trajectory(
            levels[pd.Timestamp(stamp)], site.lat, site.lon, step_s
        )
        ascents["offset"].append(offset)
        ascents["count"].append(0 if ascent is None else len(ascent.samples))
        ascents["baseM"].append(
            None if ascent is None else round(ascent.base_height_m, 1)
        )
        ascents["topM"].append(
            None if ascent is None else round(ascent.top_height_m, 1)
        )
        if ascent is None:
            continue
        samples = ascent.samples.assign(
            lat_deg=ascent.samples["lat_deg"] - site.lat,
            lon_deg=ascent.samples["lon_deg"] - site.lon,
        )
        block = np.concatenate(
            [quantise(samples[f], FIELD_STEPS[f]) for f in TRAJECTORY_FIELDS]
        )
        blocks.append(block)
        offset += block.size
    blob = np.concatenate(blocks).tobytes() if blocks else b""
    path.write_bytes(blob)
    payload = {
        "slug": site.slug,
        "file": f"app/data/{path.name}",
        "lat": site.lat,
        "lon": site.lon,
        "stepS": step_s,
        "ascentRateMS": ASCENT_RATE_M_S,
        "missing": MISSING,
        "fields": TRAJECTORY_FIELDS,
        "fieldSteps": [FIELD_STEPS[field] for field in TRAJECTORY_FIELDS],
        "times": [
            pd.Timestamp(stamp).strftime("%Y-%m-%dT%H:%M:%SZ") for stamp in times
        ],
        "tropopauseM": [None if np.isnan(v) else round(float(v)) for v in tropopause_m],
        "columnEnds": column_ends,
        **ascents,
        "ground": ground_payload(site),
    }
    path.with_suffix(".json").write_text(
        json.dumps(payload, separators=(",", ":")), encoding="utf-8"
    )
    return len(blocks), len(blob)
