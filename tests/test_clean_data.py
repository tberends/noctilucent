"""Tests for observation-time checks and archive cleaning helpers."""

from datetime import datetime

import pandas as pd
import pytest

from src.clean_data import (
    analyze_timestamps,
    clean_data,
    find_gaps,
    find_not_in_inventory,
    main,
    station_as_records,
)
from src.sounding_store import (
    PROFILE_COLUMNS,
    append_sounding,
    load_station,
    save_frames,
)
from src.stations import get_station
from tests.conftest import make_profile_rows, make_station_row


def _entry(key, observation_time, **extra):
    info = {"Observation time": observation_time}
    info.update(extra)
    return {key: {"station_info": info}}


def _save_archive(stamps, slug="norderney", rows=None):
    profiles = pd.DataFrame(columns=PROFILE_COLUMNS)
    station = pd.DataFrame(columns=["time"])
    for stamp in stamps:
        stamp = pd.Timestamp(stamp)
        row = (rows or {}).get(stamp) or make_station_row(stamp)
        profiles, station = append_sounding(profiles, station, make_profile_rows(stamp), row)
    save_frames(profiles, station, slug)


def test_analyze_timestamps_accepts_fm35_hours_without_warnings():
    data = {}
    for hour in ("00", "06", "12", "18"):
        data.update(_entry(f"2024-06-15 {hour}:00", f"240615/{hour}00"))
    corrupt, valid, issues = analyze_timestamps(data)
    assert corrupt == []
    assert len(valid) == 4
    assert all(entry["warnings"] == [] for entry in valid)
    assert issues == {}


def test_unusual_hour_is_a_warning_not_an_error():
    data = _entry("2024-06-15 03:00", "240615/0300")
    corrupt, valid, issues = analyze_timestamps(data)
    assert corrupt == []
    assert issues == {}
    assert valid[0]["warnings"] == ["Ongebruikelijk uur: 03:00 UTC"]


def test_hard_errors_are_corrupt():
    data = {}
    data.update(_entry("2024-06-15 12:00", "not-a-time"))
    data["missing"] = {"station_info": {"Station number": "10113"}}
    data.update(_entry("2024-06-15 00:00", "240616/0000"))  # disagrees with the stored time
    corrupt, valid, issues = analyze_timestamps(data)
    assert valid == []
    found = {entry["key"]: entry["issue"] for entry in corrupt}
    assert "Kan tijdstempel niet parsen" in found["2024-06-15 12:00"]
    assert found["missing"] == "Missing Observation time"
    assert "wijkt af van opgeslagen tijd" in found["2024-06-15 00:00"]
    assert issues["Afwijkende Observation time"] == ["2024-06-15 00:00"]


def test_key_in_other_format_skips_the_stored_time_check():
    corrupt, valid, _issues = analyze_timestamps(_entry("legacy-key", "240615/1200"))
    assert corrupt == []
    assert len(valid) == 1


def test_find_gaps_reports_a_ten_year_gap_as_one_period():
    valid = [
        {"key": "a", "timestamp": datetime(2014, 11, 3, 0, 0)},
        {"key": "b", "timestamp": datetime(2024, 10, 22, 0, 0)},
        {"key": "c", "timestamp": datetime(2024, 10, 23, 0, 0)},
    ]
    gaps = find_gaps(valid)
    assert len(gaps) == 1
    assert gaps[0]["last_before"] == datetime(2014, 11, 3, 0, 0)
    assert gaps[0]["first_after"] == datetime(2024, 10, 22, 0, 0)
    assert gaps[0]["days"] == pytest.approx(3641.0)


def test_find_gaps_ignores_normal_spacing():
    valid = [
        {"key": "a", "timestamp": datetime(2024, 6, 15, 0, 0)},
        {"key": "b", "timestamp": datetime(2024, 6, 15, 12, 0)},
        {"key": "c", "timestamp": datetime(2024, 6, 21, 0, 0)},
    ]
    assert find_gaps(valid) == []


def test_find_not_in_inventory_flags_unlisted_times_only():
    valid = [
        {"key": "a", "timestamp": datetime(1980, 1, 1, 0, 0)},
        {"key": "b", "timestamp": datetime(1980, 1, 1, 3, 0)},
    ]

    def inventory(year, station_number):
        assert (year, station_number) == (1980, "06260")
        return [datetime(1980, 1, 1, 0, 0)]

    missing, skipped = find_not_in_inventory(valid, get_station("de_bilt"), inventory)
    assert [entry["key"] for entry in missing] == ["b"]
    assert skipped == []


def test_empty_inventory_year_is_skipped_not_removed():
    valid = [{"key": "a", "timestamp": datetime(1980, 1, 1, 0, 0)}]
    missing, skipped = find_not_in_inventory(valid, get_station("de_bilt"), lambda year, number: [])
    assert missing == []
    assert skipped == [1980]


def test_clean_data_dry_run_preserves_input():
    data = _entry("2024-06-15 12:00", "240615/1200")
    data.update(_entry("2024-06-15 03:00", "240615/0300"))
    result = clean_data(data, ["2024-06-15 03:00"], dry_run=True)
    assert result is None
    assert "2024-06-15 03:00" in data


def test_clean_data_removes_keys_when_not_dry_run():
    data = _entry("keep", "240615/1200")
    data.update(_entry("drop", "240615/0300"))
    cleaned = clean_data(data, ["drop"], dry_run=False)
    assert set(cleaned) == {"keep"}


def test_station_as_records_round_trip_keeps_unusual_hour_valid(archive_paths):
    _save_archive(["2024-06-15 12:00", "2024-06-15 03:00"])
    records = station_as_records(load_station())
    assert set(records) == {"2024-06-15 12:00", "2024-06-15 03:00"}
    corrupt, valid, _issues = analyze_timestamps(records)
    assert corrupt == []
    assert {entry["key"] for entry in valid} == set(records)


def test_clean_keeps_gaps_and_unusual_hours_of_de_bilt(archive_paths):
    # Last sounding before the 2014-2024 gap, an 03 UTC launch, and the first after the gap.
    stamps = ["2014-11-03 00:00", "1997-05-01 03:00", "2024-10-22 00:00"]
    _save_archive(stamps, slug="de_bilt")
    main(["--station", "de_bilt", "--clean"])
    assert len(load_station("de_bilt")) == 3
    assert not list(archive_paths["data_dir"].glob("*_backup_*"))  # nothing to remove, no backup


def test_clean_removes_only_hard_errors(archive_paths):
    good = pd.Timestamp("2024-06-15 12:00")
    bad = pd.Timestamp("2024-06-16 00:00")
    rows = {bad: make_station_row(bad, **{"Observation time": "240617/0000"})}
    _save_archive([good, bad], rows=rows)
    main(["--clean"])
    remaining = load_station()
    assert list(remaining["time"]) == [good]
    assert list(archive_paths["data_dir"].glob("norderney_station_backup_*"))
