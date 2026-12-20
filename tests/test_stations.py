"""Tests for the station configuration."""

from datetime import datetime

import pytest

from src.stations import DEFAULT_STATION, STATIONS, get_station


def test_default_station_is_norderney():
    assert DEFAULT_STATION == "norderney"
    assert get_station(DEFAULT_STATION).wmo_id == "10113"


def test_de_bilt_uses_wmo_06260_from_1973():
    station = get_station("de_bilt")
    assert station.wmo_id == "06260"
    assert station.name == "De Bilt"
    assert station.history_start == datetime(1973, 1, 1)


def test_slugs_are_file_safe_and_match_keys():
    for slug, station in STATIONS.items():
        assert station.slug == slug
        assert slug.replace("_", "").isalnum() and slug.islower()


def test_unknown_station_lists_known_slugs():
    with pytest.raises(KeyError, match="de_bilt"):
        get_station("utrecht")
