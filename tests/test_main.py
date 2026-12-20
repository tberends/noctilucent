"""Tests for the top-level scrape-and-export entry point."""

from unittest.mock import patch

import main as entry
from src.stations import STATIONS


def test_main_returns_zero_when_scrape_and_export_succeed():
    with patch.object(entry, "scrape_sounding") as scrape, patch.object(
        entry, "export_site"
    ) as export:
        assert entry.main() == 0
        assert [call.args[0].slug for call in scrape.call_args_list] == list(STATIONS)
        assert [call.args[0].slug for call in export.call_args_list] == list(STATIONS)


def test_main_returns_one_when_scrape_fails():
    with patch.object(entry, "scrape_sounding", side_effect=RuntimeError("offline")):
        with patch.object(entry, "export_site") as export:
            assert entry.main() == 1
            export.assert_not_called()


def test_one_failing_station_does_not_block_the_other():
    def scrape(station):
        if station.slug == "de_bilt":
            raise RuntimeError("HTTP 503")

    with patch.object(entry, "scrape_sounding", side_effect=scrape), patch.object(
        entry, "export_site"
    ) as export:
        assert entry.main() == 1
        assert [call.args[0].slug for call in export.call_args_list] == ["norderney"]
