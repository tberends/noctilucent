"""Tests for Wyoming FM35 fetch helpers and HTML parsers."""

from datetime import datetime
from unittest.mock import patch

import pandas as pd
import pytest
import requests
import responses

import src.sounding_scraper as sounding_scraper
from src.sounding_scraper import (
    FetchError,
    fetch_sounding,
    http_get,
    inventory_times,
    parse_indices,
    parse_profile,
    sounding_url,
)
from src.sounding_store import MS_TO_KNOTS, PROFILE_VALUE_COLUMNS


@pytest.fixture(autouse=True)
def reset_ssl_verify():
    sounding_scraper._ssl_verify = True
    sounding_scraper._gate_until = 0.0
    yield
    sounding_scraper._ssl_verify = True
    sounding_scraper._gate_until = 0.0


def test_sounding_url_encodes_datetime_and_product():
    when = datetime(2024, 6, 15, 12, 0, 0)
    url = sounding_url(when, "10113", "TEXT:LIST")
    assert "id=10113" in url
    assert "src=FM35" in url
    assert "type=TEXT:LIST" in url
    assert "datetime=2024-06-15%2012%3A00%3A00" in url


def test_parse_profile_reads_fixed_width_and_converts_sped_to_knots(fm35_html):
    frame = parse_profile(fm35_html)
    assert frame is not None
    assert list(frame.columns) == PROFILE_VALUE_COLUMNS
    assert frame.iloc[0]["PRES"] == pytest.approx(999.0)
    assert frame.iloc[0]["HGHT"] == pytest.approx(11.0)
    assert frame.iloc[0]["TEMP"] == pytest.approx(14.6)
    # First row SPED is 7.0 m/s in the fixture.
    assert frame.iloc[0]["SKNT"] == pytest.approx(7.0 * MS_TO_KNOTS)
    assert frame["SKNT"].notna().sum() >= 20


def test_parse_profile_returns_none_without_pre_block():
    assert parse_profile("<html><body>no sounding</body></html>") is None


def test_parse_profile_returns_none_without_pres_header():
    html = "<html><pre>\nnot a table\n</pre></html>"
    assert parse_profile(html) is None


def test_parse_indices_maps_known_codes(fm35_html):
    fields = parse_indices(fm35_html)
    assert fields["Station latitude"] == pytest.approx(53.71)
    assert fields["K index"] == pytest.approx(30.3)
    assert fields["Most Unstable CAPE"] == pytest.approx(90.2)
    assert fields["Virtual Lifted Index"] == pytest.approx(-1.6)
    assert "Unknown" not in fields


def test_parse_indices_skips_unknown_and_empty_values():
    html = """
    <TR><TD>KINX</TD><TD>K Index</TD><TD>12.5</TD></TR>
    <TR><TD>ZZZZ</TD><TD>Unknown</TD><TD>9</TD></TR>
    <TR><TD>SHOW</TD><TD>Showalter</TD><TD></TD></TR>
    """
    fields = parse_indices(html)
    assert fields == {"K index": 12.5}


@responses.activate
def test_http_get_returns_none_on_missing_sounding():
    url = "https://weather.uwyo.edu/wsgi/sounding?missing=1"
    responses.add(responses.GET, url, status=404)
    assert http_get(url, attempts=1) is None


@responses.activate
def test_http_get_returns_body_on_success():
    url = "https://weather.uwyo.edu/wsgi/sounding?ok=1"
    responses.add(responses.GET, url, body="payload", status=200)
    assert http_get(url, attempts=1) == "payload"
    assert responses.calls[0].request.headers["User-Agent"] == "noctilucent"


@responses.activate
def test_http_get_retries_server_errors_then_raises():
    url = "https://weather.uwyo.edu/wsgi/sounding?busy=1"
    responses.add(responses.GET, url, status=503)
    responses.add(responses.GET, url, status=503)
    with patch("src.sounding_scraper.time.sleep") as sleep:
        with pytest.raises(FetchError):
            http_get(url, attempts=2)
        sleep.assert_called_once_with(5)


@responses.activate
def test_http_get_recovers_after_transient_503():
    url = "https://weather.uwyo.edu/wsgi/sounding?flaky=1"
    responses.add(responses.GET, url, status=503)
    responses.add(responses.GET, url, status=503)
    responses.add(responses.GET, url, body="payload", status=200)
    with patch("src.sounding_scraper.time.sleep") as sleep:
        assert http_get(url, attempts=4) == "payload"
    assert sleep.call_args_list == [
        ((5,),),
        ((10,),),
    ]


def test_retry_delay_caps_and_skips_final_wait():
    assert sounding_scraper._retry_delay(0, 8) == 5
    assert sounding_scraper._retry_delay(4, 8) == 60
    assert sounding_scraper._retry_delay(7, 8) == 0


def test_http_get_falls_back_when_ssl_verify_fails():
    url = "https://weather.uwyo.edu/wsgi/sounding?ssl=1"
    ok = requests.Response()
    ok.status_code = 200
    ok._content = b"payload"

    def fake_get(request_url, timeout=45, headers=None, verify=True):
        assert request_url == url
        if verify:
            raise requests.exceptions.SSLError("certificate verify failed")
        return ok

    with patch("src.sounding_scraper.requests.get", side_effect=fake_get):
        with pytest.warns(RuntimeWarning, match="SSL verification failed"):
            assert http_get(url, attempts=2) == "payload"
    assert sounding_scraper._ssl_verify is False


@responses.activate
def test_inventory_times_keeps_text_list_links_for_requested_year(inventory_html):
    url = sounding_url(datetime(2024, 1, 1, 0, 0), "10113", "INVENTORY")
    responses.add(responses.GET, url, body=inventory_html, status=200)
    found = inventory_times(2024, "10113")
    assert found == [
        datetime(2024, 6, 15, 0, 0),
        datetime(2024, 6, 15, 12, 0),
        datetime(2024, 6, 16, 0, 0),
    ]


@responses.activate
def test_fetch_sounding_builds_profile_and_station_row(fm35_html):
    when = datetime(2024, 6, 15, 12, 0)
    url = sounding_url(when, "10113", "TEXT:LIST")
    responses.add(responses.GET, url, body=fm35_html, status=200)
    profile, station_row = fetch_sounding(when)
    assert "time" in profile.columns
    assert profile["time"].iloc[0] == pd.Timestamp(when)
    assert station_row["Station number"] == "10113"
    assert station_row["Observation time"] == "240615/1200"
    assert station_row["K index"] == pytest.approx(30.3)


@responses.activate
def test_fetch_sounding_returns_none_when_server_has_no_slot():
    when = datetime(2024, 6, 15, 6, 0)
    url = sounding_url(when, "10113", "TEXT:LIST")
    responses.add(responses.GET, url, status=400)
    assert fetch_sounding(when) is None


def test_historical_scrape_starts_at_station_history_and_skips_stored(archive_paths):
    from src.stations import get_station
    from tests.conftest import make_profile_rows, make_station_row

    site = get_station("de_bilt")
    stored = datetime(1973, 1, 1, 12, 0)
    sounding_scraper.save_frames(
        make_profile_rows(pd.Timestamp(stored)),
        pd.DataFrame([make_station_row(pd.Timestamp(stored), **{"Station number": "06260"})]),
        site.slug,
    )
    years = []

    def fake_inventory(year, station_number):
        assert station_number == "06260"
        years.append(year)
        return [stored, datetime(year, 1, 2, 0, 0)] if year == 1973 else []

    def fake_fetch(when, station_number):
        stamp = pd.Timestamp(when)
        return make_profile_rows(stamp), make_station_row(stamp, **{"Station number": station_number})

    with patch.object(sounding_scraper, "inventory_times", side_effect=fake_inventory), patch.object(
        sounding_scraper, "fetch_sounding", side_effect=fake_fetch
    ) as fetch, patch("src.sounding_scraper.time.sleep"):
        sounding_scraper.scrape_historical_data(site, end_date=datetime(1975, 1, 1))

    assert years == [1973, 1974, 1975]
    fetch.assert_called_once_with(datetime(1973, 1, 2, 0, 0), "06260")
    saved = sounding_scraper.load_station("de_bilt")
    assert len(saved) == 2
    assert not archive_paths["station"].exists()  # Norderney untouched


def test_cli_accepts_station_and_start():
    args = sounding_scraper._parse_args(["--station", "de_bilt", "--historical", "--start", "2026-12-01"])
    assert args.station == "de_bilt"
    assert args.historical
    assert args.start == datetime(2026, 12, 1)


def test_parallel_backfill_stores_results_and_defers_server_failures(archive_paths):
    from src.stations import get_station
    from tests.conftest import make_profile_rows, make_station_row

    site = get_station("de_bilt")
    slots = [datetime(1980, 1, day, 0, 0) for day in range(1, 11)]
    broken = slots[3]
    empty = slots[7]

    def fake_inventory(year, station_number):
        return slots if year == 1980 else []

    def fake_fetch(when, station_number):
        if when == broken:
            raise FetchError("HTTP 503")
        if when == empty:
            return None
        stamp = pd.Timestamp(when)
        return make_profile_rows(stamp), make_station_row(stamp, **{"Station number": station_number})

    saves = []
    real_save = sounding_scraper.save_frames

    def counting_save(profiles, station, slug):
        saves.append(len(station))
        real_save(profiles, station, slug)

    with patch.object(sounding_scraper, "inventory_times", side_effect=fake_inventory), patch.object(
        sounding_scraper, "fetch_sounding", side_effect=fake_fetch
    ), patch.object(sounding_scraper, "save_frames", side_effect=counting_save), patch(
        "src.sounding_scraper.time.sleep"
    ):
        sounding_scraper.scrape_historical_data(
            site, datetime(1980, 1, 1), datetime(1981, 1, 1), save_interval=3, workers=3
        )

    stored = sounding_scraper.load_station("de_bilt")
    assert sorted(stored["time"].dt.to_pydatetime()) == [s for s in slots if s not in (broken, empty)]
    assert saves[:2] == [3, 6]  # intermediate saves every 3 soundings, buffered in between
    assert saves[-1] == 8
    assert not archive_paths["station"].exists()


def test_parallel_backfill_resumes_with_only_missing_slots(archive_paths):
    from src.stations import get_station
    from tests.conftest import make_profile_rows, make_station_row

    site = get_station("de_bilt")
    slots = [datetime(1980, 1, day, 0, 0) for day in range(1, 5)]
    first = pd.Timestamp(slots[0])
    sounding_scraper.save_frames(make_profile_rows(first), pd.DataFrame([make_station_row(first)]), site.slug)

    def fake_fetch(when, station_number):
        stamp = pd.Timestamp(when)
        return make_profile_rows(stamp), make_station_row(stamp)

    with patch.object(sounding_scraper, "inventory_times", return_value=slots), patch.object(
        sounding_scraper, "fetch_sounding", side_effect=fake_fetch
    ) as fetch, patch("src.sounding_scraper.time.sleep"):
        sounding_scraper.scrape_historical_data(site, datetime(1980, 1, 1), datetime(1980, 12, 31), workers=4)

    assert sorted(call.args[0] for call in fetch.call_args_list) == slots[1:]
    assert len(sounding_scraper.load_station("de_bilt")) == 4


def test_cli_workers_default_and_override():
    assert sounding_scraper._parse_args([]).workers == sounding_scraper.DEFAULT_WORKERS
    assert sounding_scraper._parse_args(["--workers", "6"]).workers == 6


@responses.activate
def test_shared_backoff_holds_other_requests_after_a_server_error():
    url = "https://weather.uwyo.edu/wsgi/sounding?gate=1"
    responses.add(responses.GET, url, status=503)
    responses.add(responses.GET, url, body="payload", status=200)
    clock = {"now": 100.0}
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock["now"] += seconds

    with patch("src.sounding_scraper.time.monotonic", side_effect=lambda: clock["now"]), patch(
        "src.sounding_scraper.time.sleep", side_effect=fake_sleep
    ):
        with sounding_scraper.shared_backoff():
            assert http_get(url, attempts=2) == "payload"
            # The failing request closed the gate for 5 s and waited it out itself,
            # so the retry found the gate open again.
            assert sleeps == [5]
            sounding_scraper._close_gate(7)
            sounding_scraper._wait_for_gate()
            assert sleeps == [5, 7]
    # Outside a parallel run the gate is inert.
    sounding_scraper._close_gate(30)
    sounding_scraper._wait_for_gate()


def test_deferred_slots_get_one_sequential_retry(archive_paths):
    from src.stations import get_station
    from tests.conftest import make_profile_rows, make_station_row

    site = get_station("de_bilt")
    slots = [datetime(1980, 1, day, 0, 0) for day in range(1, 5)]
    calls = {}

    def flaky_fetch(when, station_number):
        calls[when] = calls.get(when, 0) + 1
        if when == slots[2] and calls[when] == 1:
            raise FetchError("HTTP 503")
        stamp = pd.Timestamp(when)
        return make_profile_rows(stamp), make_station_row(stamp)

    with patch.object(sounding_scraper, "inventory_times", return_value=slots), patch.object(
        sounding_scraper, "fetch_sounding", side_effect=flaky_fetch
    ), patch("src.sounding_scraper.time.sleep"):
        sounding_scraper.scrape_historical_data(site, datetime(1980, 1, 1), datetime(1980, 12, 31), workers=2)

    assert calls[slots[2]] == 2
    assert len(sounding_scraper.load_station("de_bilt")) == 4
