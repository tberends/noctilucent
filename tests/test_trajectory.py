"""Tests for the wind-based trajectory, mostly against cases with a known answer."""

import numpy as np
import pandas as pd
import pytest

from src.sounding_store import MS_TO_KNOTS
from src.trajectory import (
    EARTH_RADIUS_M,
    MISSING,
    TRAJECTORY_FIELDS,
    project_local,
    quantise,
    reconstruct_trajectory,
    resample_trajectory,
    unproject_local,
)

LAT, LON = 53.7123, 7.1519


def make_levels(height_m, speed_m_s, from_deg):
    height_m = np.asarray(height_m, dtype=float)
    return pd.DataFrame(
        {
            "HGHT": height_m,
            "SKNT": np.broadcast_to(speed_m_s, height_m.shape) * MS_TO_KNOTS,
            "DRCT": np.broadcast_to(from_deg, height_m.shape).astype(float),
            "PRES": 1000.0 - height_m / 20.0,
            "TEMP": 15.0 - 0.0065 * height_m,
            "RELH": 50.0,
            "MIXR": 3.0,
            "THTA": 300.0,
        }
    )


def end_km(path):
    last = path.iloc[-1]
    return project_local(last["lat_deg"], last["lon_deg"], LAT, LON)


def test_constant_west_wind_moves_balloon_east():
    # 10 km at 5 m/s takes 2000 s; 10 m/s for 2000 s is 20 km.
    path = reconstruct_trajectory(
        make_levels(np.arange(0, 10001, 500), 10.0, 270.0), LAT, LON
    )
    east, north = end_km(path)
    assert path["elapsed_s"].iloc[-1] == pytest.approx(2000.0)
    assert east == pytest.approx(20.0, abs=0.01)
    # Moving along a parallel leaves a small northward offset: d^2 tan(lat) / 2R = 0.043 km.
    assert north == pytest.approx(0.0, abs=0.05)
    assert path["lat_deg"].iloc[-1] == pytest.approx(LAT)


def test_south_wind_moves_balloon_north_by_exact_distance():
    path = reconstruct_trajectory(make_levels([0, 5000, 10000], 10.0, 180.0), LAT, LON)
    east, north = end_km(path)
    assert east == pytest.approx(0.0, abs=1e-6)
    assert north == pytest.approx(20.0, abs=1e-6)


def test_no_wind_gives_no_displacement():
    path = reconstruct_trajectory(make_levels([0, 5000, 10000], 0.0, 123.0), LAT, LON)
    assert np.allclose(path["lat_deg"], LAT)
    assert np.allclose(path["lon_deg"], LON)


def test_linear_shear_uses_layer_mean_wind():
    # 0 to 20 m/s over 10 km: the mean is 10 m/s, whatever the number of levels.
    for count in (2, 21):
        height = np.linspace(0, 10000, count)
        path = reconstruct_trajectory(
            make_levels(height, height / 500.0, 180.0), LAT, LON
        )
        assert end_km(path)[1] == pytest.approx(20.0, abs=1e-6)


def test_direction_around_north_does_not_flip():
    levels = make_levels([0, 10000], 10.0, [359.0, 1.0])
    east, north = end_km(reconstruct_trajectory(levels, LAT, LON))
    assert east == pytest.approx(0.0, abs=1e-6)
    assert north == pytest.approx(-20.0 * np.cos(np.deg2rad(1.0)), abs=1e-6)
    direction = resample_trajectory(levels, LAT, LON).samples["DRCT"]
    assert ((direction >= 358.9) | (direction <= 1.1)).all()


def test_missing_wind_at_the_top_shortens_the_path():
    levels = make_levels([0, 5000, 10000, 12000], 10.0, 270.0)
    levels.loc[3, ["SKNT", "DRCT"]] = np.nan
    result = resample_trajectory(levels, LAT, LON)
    assert result.top_height_m == 10000.0


def test_missing_wind_in_the_middle_bridges_the_gap():
    levels = make_levels([0, 5000, 10000], 10.0, 180.0)
    levels.loc[1, "DRCT"] = np.nan
    path = reconstruct_trajectory(levels, LAT, LON)
    assert len(path) == 2
    assert end_km(path)[1] == pytest.approx(20.0, abs=1e-6)


def test_unsorted_and_duplicate_levels_do_not_change_the_result():
    levels = make_levels([0, 2500, 5000, 10000], [5, 10, 20, 15], [180, 200, 270, 300])
    shuffled = pd.concat([levels.iloc[[3, 1, 0, 2]], levels.iloc[[1]]])
    pd.testing.assert_frame_equal(
        reconstruct_trajectory(levels, LAT, LON),
        reconstruct_trajectory(shuffled, LAT, LON),
    )


def test_resample_has_fixed_steps_and_stays_below_the_top():
    result = resample_trajectory(make_levels([10, 5000, 10099], 10.0, 270.0), LAT, LON)
    # (10099 - 10) / 150 = 67.3: steps 0 to 67.
    assert len(result.samples) == 68
    assert list(result.samples.columns) == TRAJECTORY_FIELDS
    last_height = result.base_height_m + 67 * 150.0
    assert last_height <= result.top_height_m
    assert result.samples["TEMP"].iloc[-1] == pytest.approx(15.0 - 0.0065 * last_height)
    assert result.samples["east_km"].iloc[0] == pytest.approx(0.0)


def test_resample_keeps_a_top_that_falls_on_a_step():
    result = resample_trajectory(make_levels([0, 5000, 9000], 10.0, 270.0), LAT, LON)
    assert len(result.samples) == 61
    assert result.samples["TEMP"].iloc[-1] == pytest.approx(15.0 - 0.0065 * 9000)


def test_values_are_not_extrapolated():
    levels = make_levels([0, 3000, 6000, 9000], 10.0, 270.0)
    levels.loc[3, "RELH"] = np.nan
    humidity = resample_trajectory(levels, LAT, LON).samples["RELH"].to_numpy()
    assert np.isfinite(humidity[:41]).all()
    assert np.isnan(humidity[41:]).all()


def test_too_few_wind_levels_gives_no_trajectory():
    levels = make_levels([0, 5000], 10.0, 270.0)
    levels.loc[1, "SKNT"] = np.nan
    assert reconstruct_trajectory(levels, LAT, LON).empty
    assert resample_trajectory(levels, LAT, LON) is None


@pytest.mark.parametrize("rate", [0.0, -5.0, float("nan")])
def test_invalid_ascent_rate_raises(rate):
    with pytest.raises(ValueError, match="ascent_rate_m_s"):
        reconstruct_trajectory(make_levels([0, 5000], 10.0, 270.0), LAT, LON, rate)


def test_projection_distance_along_the_meridian():
    east, north = project_local(
        np.array([LAT, LAT + 1.0]), np.array([LON, LON]), LAT, LON
    )
    assert np.allclose(east, 0.0, atol=1e-9)
    assert north == pytest.approx([0.0, np.deg2rad(1.0) * EARTH_RADIUS_M / 1000.0])


def test_unproject_inverts_project():
    east, north = (
        np.array([0.0, 150.0, -90.0, 40.0]),
        np.array([0.0, 100.0, -120.0, 0.0]),
    )
    lat, lon = unproject_local(east, north, LAT, LON)
    assert (lat[0], lon[0]) == pytest.approx((LAT, LON))
    back_east, back_north = project_local(lat, lon, LAT, LON)
    assert back_east == pytest.approx(east, abs=1e-6)
    assert back_north == pytest.approx(north, abs=1e-6)


def test_quantise_rounds_marks_missing_and_refuses_overflow():
    assert quantise(np.array([1.24, -0.26, np.nan]), 0.1).tolist() == [12, -3, MISSING]
    with pytest.raises(ValueError):
        quantise(np.array([400.0]), 0.01)
