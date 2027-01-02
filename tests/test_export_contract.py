"""Contract between Python export and the browser loader in atmosphere.js."""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.seasonal import LEVELS_HPA, SEASONAL_FIELDS
from src.sounding_plot import FIELDS, HEIGHT_COUNT, export_site
from src.sounding_store import PROFILE_COLUMNS, append_sounding, save_frames
from src.stations import STATIONS
from src.trajectory import FIELD_STEPS, MISSING, TRAJECTORY_FIELDS, resample_trajectory
from tests.conftest import make_profile_rows, make_station_row

ATMOSPHERE_JS = (
    Path(__file__).resolve().parents[1] / "app" / "scripts" / "atmosphere.js"
)


def test_field_order_matches_atmosphere_js_field_index():
    source = ATMOSPHERE_JS.read_text(encoding="utf-8")
    match = re.search(r"const FIELD_INDEX = \{([^}]+)\}", source, re.DOTALL)
    assert match, "FIELD_INDEX not found in atmosphere.js"
    pairs = re.findall(r"(\w+)\s*:\s*(\d+)", match.group(1))
    js_fields = [name for name, _index in sorted(pairs, key=lambda item: int(item[1]))]
    assert js_fields == FIELDS


def test_field_count_matches_export_fields():
    source = ATMOSPHERE_JS.read_text(encoding="utf-8")
    match = re.search(r"const FIELD_COUNT = (\d+);", source)
    assert match
    assert int(match.group(1)) == len(FIELDS)


@pytest.mark.parametrize("site", STATIONS.values(), ids=lambda site: site.slug)
def test_sonde_top_matches_the_launch_note_and_the_exported_meta(site):
    path = ATMOSPHERE_JS.parents[1] / "data" / f"{site.slug}-meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    assert f"{site.sonde_top_km} km" in site.launch_note
    assert meta["sondeTopKm"] == site.sonde_top_km


def test_height_count_constant_is_positive():
    assert HEIGHT_COUNT == 80


@pytest.fixture
def exported_paths(archive_paths):
    """Three soundings, the second without wind. Returns the raw profiles and the web files."""
    stamps = pd.to_datetime(
        ["2024-05-01 00:00", "2024-05-01 12:00", "2024-05-02 00:00"]
    )
    profiles, station = (
        pd.DataFrame(columns=PROFILE_COLUMNS),
        pd.DataFrame(columns=["time"]),
    )
    for stamp, levels in zip(stamps, (8, 10, 12)):
        rows = make_profile_rows(stamp, n_levels=levels)
        if levels == 10:
            rows[["SKNT", "DRCT"]] = np.nan
        profiles, station = append_sounding(
            profiles, station, rows, make_station_row(stamp)
        )
    save_frames(profiles, station)
    export_site()
    web = archive_paths["web_dir"]
    paths = json.loads((web / "norderney-traj.json").read_text(encoding="utf-8"))
    meta = json.loads((web / "norderney-meta.json").read_text(encoding="utf-8"))
    return profiles, meta, paths, np.fromfile(web / "norderney-traj.bin", dtype="<i2")


def test_trajectory_index_matches_the_recent_grid_and_the_file_size(exported_paths):
    _profiles, meta, paths, values = exported_paths
    assert paths["times"] == meta["recent"]["times"]
    assert paths["fields"] == TRAJECTORY_FIELDS
    assert paths["columnEnds"] == [1, 2, 3]
    assert paths["count"][1] == 0 and paths["topM"][1] is None
    blocks = np.array(paths["count"]) * len(paths["fields"])
    assert paths["offset"] == [0, *np.cumsum(blocks)[:-1]]
    assert values.size == blocks.sum()


def test_trajectory_values_survive_the_export(exported_paths):
    profiles, _meta, paths, values = exported_paths
    site = STATIONS["norderney"]
    levels = profiles[profiles["time"] == pd.Timestamp("2024-05-02")]
    expected = resample_trajectory(levels, site.lat, site.lon).samples
    count, offset = paths["count"][2], paths["offset"][2]
    for i, (field, step) in enumerate(zip(paths["fields"], paths["fieldSteps"])):
        stored = values[offset + i * count : offset + (i + 1) * count]
        origin = {"lat_deg": site.lat, "lon_deg": site.lon}.get(field, 0.0)
        assert step == FIELD_STEPS[field]
        assert not (stored == MISSING).any()
        assert stored * step + origin == pytest.approx(expected[field], abs=step * 0.51)


def test_ground_images_exist():
    root = ATMOSPHERE_JS.parents[2]
    for area in ("wide", *STATIONS):
        for style in ("relief", "satellite"):
            assert (root / f"app/images/ground-{area}-{style}.webp").exists()


def test_flight_colours_have_data_and_a_chart_scale():
    source = ATMOSPHERE_JS.read_text(encoding="utf-8")
    page = (ATMOSPHERE_JS.parents[2] / "index.html").read_text(encoding="utf-8")
    colours = set(re.findall(r'data-flight-color="(\w+)"', page))
    assert {"plain", "HEIGHT"} < colours
    for field in colours - {"plain", "HEIGHT"}:
        assert field in TRAJECTORY_FIELDS
        assert re.search(rf"^    {field}: \{{", source, re.MULTILINE)


def test_analysis_buttons_match_the_exported_levels_and_fields():
    page = (ATMOSPHERE_JS.parents[2] / "index.html").read_text(encoding="utf-8")
    source = (ATMOSPHERE_JS.parent / "analysis.js").read_text(encoding="utf-8")
    levels = re.findall(r'data-analysis-level="(\d+)"', page)
    fields = re.findall(r'data-analysis-field="(\w+)"', page)
    assert [int(level) for level in levels] == LEVELS_HPA
    assert fields == list(SEASONAL_FIELDS)
    for field in fields:
        assert re.search(rf"^    {field}: \{{", source, re.MULTILINE)
    # The page starts at 10 hPa, in the markup and in the script.
    assert 'data-analysis-level="10" aria-pressed="true"' in page
    assert re.search(r"^let level = 10;", source, re.MULTILINE)


def test_year_paths_follow_the_columns_of_the_year_grid(archive_paths):
    # Two soundings on 1 May, none on 2 May, one on 3 May: three daily columns.
    stamps = pd.to_datetime(
        ["2024-05-01 00:00", "2024-05-01 12:00", "2024-05-03 23:00"]
    )
    profiles, station = (
        pd.DataFrame(columns=PROFILE_COLUMNS),
        pd.DataFrame(columns=["time"]),
    )
    for stamp in stamps:
        profiles, station = append_sounding(
            profiles, station, make_profile_rows(stamp), make_station_row(stamp)
        )
    save_frames(profiles, station)
    export_site()
    web = archive_paths["web_dir"]
    paths = json.loads((web / "norderney-year-traj.json").read_text(encoding="utf-8"))
    meta = json.loads((web / "norderney-meta.json").read_text(encoding="utf-8"))
    assert len(paths["columnEnds"]) == len(meta["year"]["times"]) == 3
    assert paths["columnEnds"] == [2, 2, 3]
    assert paths["times"] == [f"{stamp:%Y-%m-%dT%H:%M:%SZ}" for stamp in stamps]
    # 7000 m at 5 m/s in steps of 90 s: 450 m per step, so 15 whole steps.
    assert paths["stepS"] == 90
    assert paths["count"] == [16, 16, 16]
