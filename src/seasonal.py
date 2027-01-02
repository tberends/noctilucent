"""Annual cycle per pressure level: daily means per year and the spread over all years.

Only levels that are in the FM35 report are used; nothing is interpolated to a level. A day
is a UTC day, labelled by its start, and its value is the mean of the soundings on that day.
Days without a sounding stay NaN.
"""

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src.stations import Station
from src.trajectory import MISSING, quantise

LEVELS_HPA = [1000, 925, 850, 700, 500, 300, 200, 100, 50, 30, 20, 10]

# Exported fields with the step of the 16-bit integers, in the unit of the field.
SEASONAL_FIELDS = {
    "TEMP": 0.1,  # degrees Celsius
    "SKNT": 0.1,  # knots
    "RELH": 0.1,  # percent
    "MIXR": 0.01,  # g/kg
    "THTA": 0.1,  # kelvin
    "HGHT": 2.0,  # geopotential metres; 2 m keeps 10 hPa (about 32 km) inside int16
}
STATISTICS = ["min", "p10", "p25", "p50", "p75", "p90", "max"]
PERCENTILES = {"p10": 10, "p25": 25, "p50": 50, "p75": 75, "p90": 90}

# Every year has 366 slots, 29 February included, so a slot is the same date in each year.
SLOTS = 366
# Wide enough for a smooth band, narrow enough to keep the seasonal trend out of it:
# at 10 hPa the temperature falls about 9 degrees per month in autumn.
WINDOW_DAYS = 15
MIN_YEARS = 5
MIN_VALUES = 30
# Minimum and maximum are left out when fewer dates than this share have MIN_YEARS years,
# because loose fragments of a line say nothing about the extremes.
MIN_EXTREME_SHARE = 0.5

# Outlier rule, in robust standard deviations (1.4826 * MAD) of the calendar month. A value
# beyond the limit is only an error when the soundings around it disagree, because sudden
# stratospheric warmings and storms are extreme too, but last for several soundings.
OUTLIER_LIMITS = {"TEMP": 6.0, "HGHT": 6.0, "SKNT": 7.0}
CERTAIN_OUTLIER = 12.0
NEIGHBOUR_LIMIT = 4.0
NEIGHBOUR_HOURS = 48


def isolated_outliers(times: pd.Series, values: pd.Series, limit: float) -> np.ndarray:
    """True for values far from the monthly median that nearby soundings do not support.

    `times` must be sorted. A value beyond CERTAIN_OUTLIER is rejected without that check.
    """
    month = times.dt.month
    median = values.groupby(month).transform("median")
    spread = 1.4826 * (values - median).abs().groupby(month).transform("median")
    # A spread of zero gives no scale to judge by, so such a month has no outliers.
    score = ((values - median).abs() / spread.where(spread > 0)).to_numpy()
    stamps = times.to_numpy()
    numbers = values.to_numpy(dtype=float)
    scale = spread.to_numpy()
    reach = np.timedelta64(NEIGHBOUR_HOURS, "h")
    rejected = np.zeros(len(numbers), dtype=bool)
    for i in np.flatnonzero(score > limit):
        start = np.searchsorted(stamps, stamps[i] - reach, side="left")
        end = np.searchsorted(stamps, stamps[i] + reach, side="right")
        around = np.concatenate([numbers[start:i], numbers[i + 1 : end]])
        around = around[np.isfinite(around)]
        supported = (
            len(around) > 0
            and abs(numbers[i] - np.median(around)) <= NEIGHBOUR_LIMIT * scale[i]
        )
        rejected[i] = score[i] > CERTAIN_OUTLIER or not supported
    return rejected


def level_table(profiles: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Reported values at LEVELS_HPA without evident errors, and the number of rejections.

    - A wrong temperature or height makes the whole level of that sounding NaN.
    - A wrong wind speed makes only the wind NaN.
    - A relative humidity outside 0-100 % makes humidity and mixing ratio NaN.
    """
    fields = list(SEASONAL_FIELDS)
    table = (
        profiles.loc[profiles["PRES"].isin(LEVELS_HPA), ["time", "PRES", *fields]]
        .drop_duplicates(["time", "PRES"])
        .sort_values(["PRES", "time"])
        .reset_index(drop=True)
    )
    table[fields] = table[fields].astype(float)
    wrong = {name: np.zeros(len(table), dtype=bool) for name in OUTLIER_LIMITS}
    for _level, group in table.groupby("PRES", sort=False):
        for name, limit in OUTLIER_LIMITS.items():
            wrong[name][group.index] = isolated_outliers(
                group["time"], group[name], limit
            )
    wrong_level = wrong["TEMP"] | wrong["HGHT"]
    wrong_wind = wrong["SKNT"] & ~wrong_level
    wrong_humidity = (
        (table["RELH"] < 0) | (table["RELH"] > 100)
    ).to_numpy() & ~wrong_level
    table.loc[wrong_level, fields] = np.nan
    table.loc[wrong_wind, "SKNT"] = np.nan
    table.loc[wrong_humidity, ["RELH", "MIXR"]] = np.nan
    return table, {
        "levels": int(wrong_level.sum()),
        "wind": int(wrong_wind.sum()),
        "humidity": int(wrong_humidity.sum()),
    }


def slot_of_day(days: pd.DatetimeIndex) -> np.ndarray:
    """Position of each date in a leap year: 0 for 1 January, 59 for 29 February, 365 for 31 December."""
    after_february = (~days.is_leap_year) & (days.month > 2)
    return days.day_of_year.to_numpy() - 1 + np.asarray(after_february, dtype=int)


def daily_grid(times: pd.Series, values: pd.Series, years: list[int]) -> np.ndarray:
    """UTC daily means as an array of (year in `years`, slot). Days without data are NaN."""
    grid = np.full((len(years), SLOTS), np.nan)
    means = values.groupby(times.dt.floor("D")).mean().dropna()
    if means.empty:
        return grid
    days = pd.DatetimeIndex(means.index)
    grid[days.year.to_numpy() - years[0], slot_of_day(days)] = means.to_numpy()
    return grid


def spread_over_years(grid: np.ndarray) -> np.ndarray:
    """STATISTICS per slot, as an array of (statistic, slot), from a (year, slot) grid.

    The percentiles use all daily means within WINDOW_DAYS around the date, in all years; the
    window continues from December into January. They need MIN_YEARS years and MIN_VALUES days.
    Minimum and maximum are those of the date itself and need MIN_YEARS years, on at least
    MIN_EXTREME_SHARE of the dates.
    """
    half = WINDOW_DAYS // 2
    window = np.stack(
        [np.roll(grid, shift, axis=1) for shift in range(-half, half + 1)]
    )
    present = np.isfinite(window)
    enough = (present.any(axis=0).sum(axis=0) >= MIN_YEARS) & (
        present.sum(axis=(0, 1)) >= MIN_VALUES
    )
    pooled = window.reshape(-1, SLOTS)
    result = np.full((len(STATISTICS), SLOTS), np.nan)
    if enough.any():
        rows = [STATISTICS.index(name) for name in PERCENTILES]
        result[np.ix_(rows, np.flatnonzero(enough))] = np.nanpercentile(
            pooled[:, enough], list(PERCENTILES.values()), axis=0
        )
    measured = np.isfinite(grid).sum(axis=0) >= MIN_YEARS
    if measured.mean() < MIN_EXTREME_SHARE:
        measured[:] = False
    with warnings.catch_warnings():
        # Slots without any value are all-NaN; they stay NaN through `measured`.
        warnings.simplefilter("ignore", RuntimeWarning)
        result[STATISTICS.index("min")] = np.where(
            measured, np.nanmin(grid, axis=0), np.nan
        )
        result[STATISTICS.index("max")] = np.where(
            measured, np.nanmax(grid, axis=0), np.nan
        )
    return result


def _reach_percent(table: pd.DataFrame, sounding_times: pd.Series) -> dict[str, list]:
    """Share of the soundings with a temperature at each level: all year, winter and summer."""
    month = sounding_times.dt.month
    seasons = {
        "year": range(1, 13),
        "winter": (12, 1, 2),
        "summer": (6, 7, 8),
    }
    valid = table[table["TEMP"].notna()]
    shares = {}
    for name, months in seasons.items():
        launched = int(month.isin(months).sum())
        reached = valid[valid["time"].dt.month.isin(months)].groupby("PRES").size()
        shares[name] = [
            round(100 * int(reached.get(level, 0)) / launched) if launched else None
            for level in LEVELS_HPA
        ]
    return shares


def export_seasonal(
    profiles: pd.DataFrame, site: Station, path: Path
) -> tuple[int, dict[str, int]]:
    """Write the annual cycles to `path` (.bin) and a .json next to it.

    The binary file holds int16 values (times the step of the field, MISSING for no data):
    first the spread as [level][field][statistic][slot], then the daily means as
    [level][field][year][slot]. Returns the file size in bytes and the number of rejected values.
    """
    table, rejected = level_table(profiles)
    sounding_times = profiles["time"].drop_duplicates()
    years = list(
        range(int(sounding_times.dt.year.min()), int(sounding_times.dt.year.max()) + 1)
    )
    spreads, grids = [], []
    for level in LEVELS_HPA:
        rows = table[table["PRES"] == level]
        for field, step in SEASONAL_FIELDS.items():
            grid = daily_grid(rows["time"], rows[field], years)
            grids.append(quantise(grid, step).ravel())
            spreads.append(quantise(spread_over_years(grid), step).ravel())
    blob = np.concatenate(spreads + grids).tobytes()
    path.write_bytes(blob)
    payload = {
        "slug": site.slug,
        "file": f"app/data/{path.name}",
        "missing": MISSING,
        "levelsHpa": LEVELS_HPA,
        "fields": list(SEASONAL_FIELDS),
        "fieldSteps": list(SEASONAL_FIELDS.values()),
        "statistics": STATISTICS,
        "slots": SLOTS,
        "years": years,
        "windowDays": WINDOW_DAYS,
        "minYears": MIN_YEARS,
        "reachPercent": _reach_percent(table, sounding_times),
        "rejected": rejected,
    }
    path.with_suffix(".json").write_text(
        json.dumps(payload, separators=(",", ":")), encoding="utf-8"
    )
    return len(blob), rejected
