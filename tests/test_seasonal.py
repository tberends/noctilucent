"""Annual cycles: outlier rule, daily means, percentiles and the exported file."""

import json

import numpy as np
import pandas as pd
import pytest

from src.seasonal import (
    LEVELS_HPA,
    MIN_YEARS,
    SEASONAL_FIELDS,
    SLOTS,
    STATISTICS,
    daily_grid,
    export_seasonal,
    isolated_outliers,
    level_table,
    slot_of_day,
    spread_over_years,
)
from src.stations import STATIONS
from src.trajectory import MISSING


def stat(result, name):
    return result[STATISTICS.index(name)]


def make_levels(times, temp, level=10.0):
    """One reported level per sounding."""
    return pd.DataFrame(
        {
            "time": pd.to_datetime(times),
            "PRES": level,
            "HGHT": 31000.0,
            "TEMP": temp,
            "RELH": 2.0,
            "MIXR": 0.01,
            "SKNT": 20.0,
            "THTA": 850.0,
        }
    )


def test_slots_are_the_same_date_in_leap_and_common_years():
    days = pd.DatetimeIndex(
        [
            "2023-01-01",
            "2023-02-28",
            "2024-02-29",
            "2023-03-01",
            "2024-03-01",
            "2023-12-31",
            "2024-12-31",
        ]
    )
    assert slot_of_day(days).tolist() == [0, 58, 59, 60, 60, 365, 365]


def test_daily_grid_averages_per_utc_day_and_keeps_gaps():
    times = pd.Series(
        pd.to_datetime(
            [
                "2023-01-01 00:00",
                "2023-01-01 12:00",
                "2024-01-01 23:59",
                "2024-01-03 00:00",
            ]
        )
    )
    grid = daily_grid(times, pd.Series([1.0, 3.0, 5.0, np.nan]), [2023, 2024])
    assert grid[0, 0] == 2.0
    assert grid[1, 0] == 5.0
    assert np.isfinite(grid).sum() == 2


def test_percentiles_of_known_years():
    # Eleven constant years 0..10, each 15 times in the window: 165 sorted values, so the
    # 25th percentile is number 41 (year value 2) and the 75th is number 123 (value 8).
    grid = np.repeat(np.arange(11.0)[:, None], SLOTS, axis=1)
    result = spread_over_years(grid)
    for name, expected in zip(STATISTICS, (0, 1, 2, 5, 8, 9, 10)):
        assert stat(result, name) == pytest.approx(np.full(SLOTS, expected))


def test_window_runs_from_december_into_january():
    # Only the last week of December has data. 1 to 7 January lie within seven days of it.
    grid = np.full((6, SLOTS), np.nan)
    grid[:, -7:] = 4.0
    median = stat(spread_over_years(grid), "p50")
    assert median[0] == 4.0
    assert np.isnan(median[7])
    assert np.isnan(stat(spread_over_years(grid), "max")[0])


def test_no_band_with_too_few_years():
    grid = np.full((MIN_YEARS - 1, SLOTS), 1.0)
    assert np.isnan(spread_over_years(grid)).all()
    assert np.isfinite(spread_over_years(np.full((MIN_YEARS, SLOTS), 1.0))).all()


def test_extremes_are_left_out_when_few_dates_have_enough_years():
    grid = np.full((6, SLOTS), np.nan)
    grid[:, ::3] = 1.0  # every third date: enough for the band, not for the extremes
    result = spread_over_years(grid)
    assert (stat(result, "p50") == 1.0).all()
    assert np.isnan(stat(result, "min")).all() and np.isnan(stat(result, "max")).all()


def test_isolated_outlier_is_rejected_but_an_event_is_kept():
    times = pd.Series(pd.date_range("2024-01-01", periods=60, freq="12h"))
    values = pd.Series(np.tile([-60.0, -58.0, -62.0], 20))
    values[20] = -30.0  # single sounding
    values[40:46] = -42.0  # three days of warming, about six to seven deviations
    rejected = isolated_outliers(times, values, 6.0)
    assert np.flatnonzero(rejected).tolist() == [20]


def test_level_table_rejects_impossible_humidity_only():
    frame = make_levels(pd.date_range("2024-01-01", periods=10), -50.0)
    frame.loc[3, "RELH"] = 1491630.0
    table, rejected = level_table(frame)
    assert rejected == {"levels": 0, "wind": 0, "humidity": 1}
    assert np.isnan(table.loc[3, ["RELH", "MIXR"]].astype(float)).all()
    assert table.loc[3, "TEMP"] == -50.0


def test_export_round_trip(tmp_path):
    days = pd.DatetimeIndex(
        [
            f"{year}-{month:02d}-{day:02d}"
            for year in range(2018, 2024)
            for month in range(1, 13)
            for day in range(1, 29)
        ]
    )
    frame = make_levels(days, -50.0 + (days.year - 2018))
    path = tmp_path / "norderney-seasonal.bin"
    size, _rejected = export_seasonal(frame, STATIONS["norderney"], path)
    spec = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    values = np.fromfile(path, dtype="<i2")
    shape = (len(LEVELS_HPA), len(SEASONAL_FIELDS))
    split = int(np.prod(shape)) * len(STATISTICS) * SLOTS
    assert size == values.nbytes
    spread = values[:split].reshape(*shape, len(STATISTICS), SLOTS)
    daily = values[split:].reshape(*shape, len(spec["years"]), SLOTS)
    level = spec["levelsHpa"].index(10)
    temp = spec["fields"].index("TEMP")
    assert spec["years"] == list(range(2018, 2024))
    assert daily[level, temp, :, 0] * spec["fieldSteps"][temp] == pytest.approx(
        [-50, -49, -48, -47, -46, -45]
    )
    assert spread[level, temp, STATISTICS.index("p50"), 100] * 0.1 == pytest.approx(
        -47.5
    )
    assert daily[level, temp, 0, 59] == MISSING  # no 29 February in 2018
    assert (daily[spec["levelsHpa"].index(500)] == MISSING).all()
    assert spec["reachPercent"]["year"][level] == 100
    assert spec["reachPercent"]["winter"][0] == 0
