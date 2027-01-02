"""Export the sounding archive as compact files for the static site."""

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src.sounding_store import load_profiles, load_station
from src.stations import DEFAULT_STATION, Station, get_station

WEB_DIR = Path("app/data")
HEIGHT_COUNT = 80
RECENT_DAYS = 60
YEAR_DAYS = 400
ARCHIVE_COLUMNS = 1200
MIN_BIN = np.timedelta64(1, "D")
FIELDS = [
    "TEMP",
    "SKNT",
    "DRCT",
    "RELH",
    "MIXR",
    "THTA",
    "TEMP_ANOM",
    "SKNT_ANOM",
    "THTA_ANOM",
]
CORE_FIELDS = ["TEMP", "SKNT", "DRCT", "RELH", "MIXR", "THTA"]
ANOMALY_SOURCES = {"TEMP_ANOM": "TEMP", "SKNT_ANOM": "SKNT", "THTA_ANOM": "THTA"}


def find_tropopause(heights, temps):
    """Lowest WMO tropopause: lapse rate above -2 C/km, and the same mean over the next 2 km."""
    if len(heights) < 2 or len(temps) < 2:
        return None

    sort_idx = np.argsort(heights)
    heights = heights[sort_idx]
    temps = temps[sort_idx]

    gradients = np.zeros(len(heights) - 1)
    for i in range(len(heights) - 1):
        height_diff = (heights[i + 1] - heights[i]) / 1000.0
        if height_diff > 0:
            gradients[i] = (temps[i + 1] - temps[i]) / height_diff

    for i in range(len(gradients)):
        if heights[i] > 5000 and gradients[i] > -2.0:
            next_levels = [j for j in range(i + 1, len(heights)) if heights[j] < heights[i] + 2000]
            if len(next_levels) > 0:
                mean_gradient = np.mean(
                    [gradients[j] for j in range(i, min(i + len(next_levels), len(gradients)))]
                )
                if mean_gradient > -2.0:
                    return float(heights[i])
    return None


def _interp_profile(heights, values, unique_heights):
    """Interpolate one sounding onto the height grid. Folded profiles are sorted first."""
    mask = np.isfinite(heights) & np.isfinite(values)
    if mask.sum() < 2:
        return np.full(len(unique_heights), np.nan)
    order = np.argsort(heights[mask], kind="mergesort")
    xp = heights[mask][order]
    fp = values[mask][order]
    unique_xp, unique_index = np.unique(xp, return_index=True)
    if len(unique_xp) < 2:
        return np.full(len(unique_heights), np.nan)
    return np.interp(unique_heights, unique_xp, fp[unique_index])


def _interp_direction(heights, directions, unique_heights):
    """Interpolate wind direction through sine and cosine so 359 and 1 stay neighbours."""
    mask = np.isfinite(heights) & np.isfinite(directions)
    if mask.sum() < 2:
        return np.full(len(unique_heights), np.nan)
    radians = np.deg2rad(directions[mask])
    sine = _interp_profile(heights[mask], np.sin(radians), unique_heights)
    cosine = _interp_profile(heights[mask], np.cos(radians), unique_heights)
    angle = np.rad2deg(np.arctan2(sine, cosine)) % 360
    angle[~np.isfinite(sine) | ~np.isfinite(cosine)] = np.nan
    return angle


def _dewpoint_c(temp_c, relative_humidity):
    """Magnus dewpoint. Returns None when humidity is missing or not positive."""
    if not np.isfinite(temp_c) or not np.isfinite(relative_humidity) or relative_humidity <= 0:
        return None
    humidity = min(float(relative_humidity), 100.0)
    a, b = 17.625, 243.04
    gamma = np.log(humidity / 100.0) + (a * temp_c) / (b + temp_c)
    return float((b * gamma) / (a - gamma))


def _epoch_ms(stamp):
    return int(np.datetime64(stamp, "ms").astype(np.int64))


def _iso_z(stamp):
    return pd.Timestamp(stamp).strftime("%Y-%m-%dT%H:%M:%SZ")


def _finite_or_none(value, digits):
    if value is None or not np.isfinite(value):
        return None
    return round(float(value), digits)


def _series_list(values, digits):
    return [_finite_or_none(value, digits) for value in values]


def _build_grids(frame, times, heights):
    n_h = len(heights)
    n_t = len(times)
    grids = {name: np.full((n_h, n_t), np.nan, dtype=np.float32) for name in CORE_FIELDS}
    tropopause = np.full(n_t, np.nan, dtype=np.float64)
    index = {np.datetime64(stamp, "ns"): i for i, stamp in enumerate(times)}

    for stamp, group in frame.groupby("time", sort=False):
        column = index.get(np.datetime64(stamp, "ns"))
        if column is None:
            continue
        level_heights = group["HGHT"].to_numpy(dtype=float)
        temperature = group["TEMP"].to_numpy(dtype=float)
        grids["TEMP"][:, column] = _interp_profile(level_heights, temperature, heights)
        grids["SKNT"][:, column] = _interp_profile(
            level_heights, group["SKNT"].to_numpy(dtype=float), heights
        )
        grids["DRCT"][:, column] = _interp_direction(
            level_heights, group["DRCT"].to_numpy(dtype=float), heights
        )
        grids["RELH"][:, column] = _interp_profile(
            level_heights, group["RELH"].to_numpy(dtype=float), heights
        )
        grids["MIXR"][:, column] = _interp_profile(
            level_heights, group["MIXR"].to_numpy(dtype=float), heights
        )
        grids["THTA"][:, column] = _interp_profile(
            level_heights, group["THTA"].to_numpy(dtype=float), heights
        )
        finite = np.isfinite(level_heights) & np.isfinite(temperature)
        found = find_tropopause(level_heights[finite], temperature[finite])
        if found is not None:
            tropopause[column] = found
    return grids, tropopause


def _monthly_climate(grid, times):
    """Mean profile per calendar month over the full series. Shape (12, n_h)."""
    n_h = grid.shape[0]
    climate = np.full((12, n_h), np.nan, dtype=np.float32)
    months = pd.to_datetime(times).month.to_numpy(dtype=int)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for month in range(1, 13):
            columns = months == month
            if not columns.any():
                continue
            climate[month - 1] = np.nanmean(grid[:, columns], axis=1)
    return climate


def _field_anomaly(grid, times, climate):
    """Field minus the climatological monthly mean at each height."""
    months = pd.to_datetime(times).month.to_numpy(dtype=int)
    anomaly = np.full(grid.shape, np.nan, dtype=np.float32)
    for column, month in enumerate(months):
        profile = climate[month - 1]
        values = grid[:, column]
        valid = np.isfinite(values) & np.isfinite(profile)
        anomaly[valid, column] = values[valid] - profile[valid]
    return anomaly


def _bin_edges(count, bins):
    edges = np.linspace(0, count, bins + 1).astype(int)
    pairs = []
    for start, end in zip(edges[:-1], edges[1:]):
        if end > start:
            pairs.append((int(start), int(end)))
    return pairs


def _nanmean_bins(values, edges):
    columns = []
    for start, end in edges:
        with np.errstate(invalid="ignore", divide="ignore"):
            block = values[:, start:end]
            if not np.isfinite(block).any():
                columns.append(np.full(values.shape[0], np.nan))
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    columns.append(np.nanmean(block, axis=1))
    return np.stack(columns, axis=1).astype(np.float32)


def _circular_mean_bins(degrees, edges):
    columns = []
    for start, end in edges:
        block = degrees[:, start:end]
        if not np.isfinite(block).any():
            columns.append(np.full(degrees.shape[0], np.nan))
            continue
        radians = np.deg2rad(block)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            sine = np.nanmean(np.sin(radians), axis=1)
            cosine = np.nanmean(np.cos(radians), axis=1)
        angle = np.rad2deg(np.arctan2(sine, cosine)) % 360
        angle[~np.isfinite(sine) | ~np.isfinite(cosine)] = np.nan
        columns.append(angle)
    return np.stack(columns, axis=1).astype(np.float32)


def _median_bins(values, edges):
    columns = []
    for start, end in edges:
        block = values[start:end]
        if not np.isfinite(block).any():
            columns.append(np.nan)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                columns.append(np.nanmedian(block))
    return np.asarray(columns, dtype=np.float64)


def _time_bin_edges(times, limit, min_bin=MIN_BIN):
    """Equal-width time bins over the series: at most `limit`, each at least `min_bin` wide.

    Returns (index ranges into the sorted `times`, bin end stamps). A bin without
    soundings gets an empty range, so a data gap stays a gap on the time axis.
    """
    times = np.asarray(times, dtype="datetime64[ns]")
    first = times[0]
    span = (times[-1] - first).astype(np.int64)
    hour = int(np.timedelta64(1, "h").astype("timedelta64[ns]").astype(np.int64))
    # Whole hours keep the bin labels readable; never narrower than `min_bin`.
    width = max(
        int(np.ceil(span / limit / hour)) * hour,
        int(min_bin.astype("timedelta64[ns]").astype(np.int64)),
    )
    count = max(1, int(np.ceil(span / width)))
    boundaries = first + np.arange(count + 1, dtype=np.int64) * np.timedelta64(width, "ns")
    starts = np.searchsorted(times, boundaries[:-1], side="left")
    ends = np.searchsorted(times, boundaries[1:], side="left")
    ends[-1] = len(times)  # the last bin includes the final sounding
    labels = np.minimum(boundaries[1:], times[-1])
    return [(int(a), int(b)) for a, b in zip(starts, ends)], labels


def _downsample(times, grids, tropopause, limit, min_bin=MIN_BIN):
    """Average soundings into equal time bins (label = bin end, UTC). Empty bins are NaN.

    The site draws one column per bin, so equal widths keep the time axis linear
    even when the launch rate changes (De Bilt: 4, 2 and 1 per day) or data is missing.
    """
    edges, labels = _time_bin_edges(times, limit, min_bin)
    reduced = {}
    for name, values in grids.items():
        if name == "DRCT":
            reduced[name] = _circular_mean_bins(values, edges)
        else:
            reduced[name] = _nanmean_bins(values, edges)
    return labels.astype("datetime64[ns]"), reduced, _median_bins(tropopause, edges)


def _write_grid(path, grids):
    parts = [np.ascontiguousarray(grids[name], dtype="<f4").ravel(order="C") for name in FIELDS]
    blob = np.concatenate(parts)
    path.write_bytes(blob.tobytes())
    return blob.nbytes


def _index_payload(station):
    ordered = station.sort_values("time")
    times = ordered["time"].to_numpy(dtype="datetime64[ns]")

    def column(name, digits):
        if name not in ordered.columns:
            return [None] * len(ordered)
        values = pd.to_numeric(ordered[name], errors="coerce").to_numpy(dtype=float)
        return _series_list(values, digits)

    return {
        "times": [_epoch_ms(stamp) for stamp in times],
        "k": column("K index", 1),
        "cape": column("Convective Available Potential Energy", 0),
        "mucape": column("Most Unstable CAPE", 0),
        "lifted": column("Lifted index", 1),
        "virtualLifted": column("Virtual Lifted Index", 1),
    }


def _climate_payload(climate):
    """Serialize 12 monthly mean profiles for meta.json."""
    rows = []
    for month in range(12):
        rows.append([_finite_or_none(value, 2) for value in climate[month]])
    return rows


def _latest_summary(times, grids, tropopause, station):
    stamp = times[-1]
    temp = float(grids["TEMP"][0, -1])
    humidity = float(grids["RELH"][0, -1])
    row = station.loc[station["time"] == pd.Timestamp(stamp)]
    k_index = None
    mucape = None
    if not row.empty:
        if "K index" in row.columns:
            k_index = _finite_or_none(pd.to_numeric(row["K index"], errors="coerce").iloc[-1], 1)
        if "Most Unstable CAPE" in row.columns:
            mucape = _finite_or_none(
                pd.to_numeric(row["Most Unstable CAPE"], errors="coerce").iloc[-1], 0
            )
    return {
        "time": _iso_z(stamp),
        "temp": _finite_or_none(temp, 1),
        "dewpoint": _finite_or_none(_dewpoint_c(temp, humidity), 1),
        "windSpeed": _finite_or_none(grids["SKNT"][0, -1], 0),
        "windDir": _finite_or_none(grids["DRCT"][0, -1], 0),
        "tropopause": _finite_or_none(tropopause[-1], 0),
        "kIndex": k_index,
        "mucape": mucape,
    }


def _pack_view(times, grids, tropopause):
    return {
        "times": [_iso_z(stamp) for stamp in times],
        "tropopause": _series_list(tropopause, 0),
    }


def site_files(slug: str) -> dict[str, str]:
    """File names under app/data for one station, e.g. de_bilt-meta.json."""
    grids = {key: f"{slug}-{key}.bin" for key in ("recent", "year", "archive")}
    return {"meta": f"{slug}-meta.json", **grids, "traj": f"{slug}-traj.bin", "year-traj": f"{slug}-year-traj.bin", "seasonal": f"{slug}-seasonal.bin"}


def export_site(station: Station | str | None = None) -> None:
    """Write the site files of one station: meta, the three grids, trajectories and annual cycles."""
    # Imported here because src.trajectory uses the interpolation functions of this module.
    from src.seasonal import export_seasonal
    from src.trajectory import YEAR_STEP_S, export_trajectories

    if station is None:
        station = DEFAULT_STATION
    site = station if isinstance(station, Station) else get_station(station)
    profiles = load_profiles(site.slug)
    station = load_station(site.slug)
    if profiles.empty:
        raise FileNotFoundError(f"Geen profieldata voor {site.name} in data/{site.slug}_profiles.parquet")

    valid = profiles["HGHT"].notna() & profiles["TEMP"].notna()
    frame = profiles.loc[valid].sort_values(["time", "HGHT"])
    times = np.sort(frame["time"].unique().astype("datetime64[ns]"))
    observed = frame.loc[frame["HGHT"] >= 0, "HGHT"].to_numpy(dtype=float)
    low = float(np.nanmin(observed))
    high = float(np.nanmax(observed))
    heights = np.linspace(low, high, HEIGHT_COUNT)

    grids, tropopause = _build_grids(frame, times, heights)
    climates = {}
    for anomaly_name, source_name in ANOMALY_SOURCES.items():
        climates[source_name] = _monthly_climate(grids[source_name], times)
        grids[anomaly_name] = _field_anomaly(grids[source_name], times, climates[source_name])
    climate = climates["TEMP"]

    cutoff = times[-1] - np.timedelta64(RECENT_DAYS, "D")
    recent_index = np.flatnonzero(times >= cutoff)
    if len(recent_index) == 0:
        recent_index = np.arange(len(times))
    recent_slice = slice(int(recent_index[0]), int(recent_index[-1]) + 1)
    recent_times = times[recent_slice]
    recent_grids = {name: values[:, recent_slice] for name, values in grids.items()}
    recent_tropopause = tropopause[recent_slice]

    year_start = int(np.searchsorted(times, times[-1] - np.timedelta64(YEAR_DAYS, "D"), side="left"))
    year_slice = slice(year_start, len(times))
    year_times, year_grids, year_tropopause = _downsample(
        times[year_slice],
        {name: values[:, year_slice] for name, values in grids.items()},
        tropopause[year_slice],
        YEAR_DAYS,
    )

    archive_times, archive_grids, archive_tropopause = _downsample(
        times, grids, tropopause, ARCHIVE_COLUMNS
    )

    files = site_files(site.slug)
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    recent_bytes = _write_grid(WEB_DIR / files["recent"], recent_grids)
    year_bytes = _write_grid(WEB_DIR / files["year"], year_grids)
    archive_bytes = _write_grid(WEB_DIR / files["archive"], archive_grids)
    path_count, path_bytes = export_trajectories(
        profiles,
        recent_times,
        recent_tropopause,
        list(range(1, len(recent_times) + 1)),
        site,
        WEB_DIR / files["traj"],
    )
    # The same bins as the year grid, so every column knows its own soundings.
    year_edges, _labels = _time_bin_edges(times[year_slice], YEAR_DAYS)
    year_count, year_path_bytes = export_trajectories(
        profiles,
        times[year_slice],
        tropopause[year_slice],
        [end for _start, end in year_edges],
        site,
        WEB_DIR / files["year-traj"],
        YEAR_STEP_S,
    )
    seasonal_bytes, rejected = export_seasonal(profiles, site, WEB_DIR / files["seasonal"])

    meta = {
        "slug": site.slug,
        "station": site.wmo_id,
        "place": site.name,
        "country": site.country,
        "operator": site.operator,
        "lat": site.lat,
        "lon": site.lon,
        "launchNote": site.launch_note,
        "sondeTopKm": site.sonde_top_km,
        "heights": [round(float(height), 1) for height in heights],
        "fields": FIELDS,
        "tempClimate": _climate_payload(climate),
        "latest": _latest_summary(recent_times, recent_grids, recent_tropopause, station),
        "recent": {
            "file": f"app/data/{files['recent']}",
            **_pack_view(recent_times, recent_grids, recent_tropopause),
        },
        "year": {
            "file": f"app/data/{files['year']}",
            **_pack_view(year_times, year_grids, year_tropopause),
        },
        "archive": {
            "file": f"app/data/{files['archive']}",
            **_pack_view(archive_times, archive_grids, archive_tropopause),
        },
        "indices": _index_payload(station),
    }
    (WEB_DIR / files["meta"]).write_text(json.dumps(meta, separators=(",", ":")), encoding="utf-8")
    print(
        f"Export {site.name}: recent {len(recent_times)} oplatingen ({recent_bytes} bytes), "
        f"jaar {len(year_times)} dagen ({year_bytes} bytes), "
        f"archief {len(archive_times)} kolommen ({archive_bytes} bytes), "
        f"{path_count} trajecten ({path_bytes} bytes), "
        f"{year_count} trajecten in het jaar ({year_path_bytes} bytes), "
        f"jaarverloop ({seasonal_bytes} bytes; afgekeurd: {rejected['levels']} niveaus, "
        f"{rejected['wind']} windwaarden, {rejected['humidity']} vochtwaarden)."
    )


if __name__ == "__main__":
    export_site()
