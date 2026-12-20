# Example: https://weather.uwyo.edu/wsgi/sounding?datetime=2026-10-09%2012:00:00&id=10113&src=FM35&type=TEXT:LIST

import pickle
import re
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import urllib3

import src.sounding_store as store
from src.sounding_store import (
    MS_TO_KNOTS,
    PROFILE_VALUE_COLUMNS,
    append_sounding,
    frames_from_legacy,
    latest_time,
    load_profiles,
    load_station,
    save_frames,
)
from src.stations import DEFAULT_STATION, STATIONS, Station, get_station

STATION_NUMBER = STATIONS[DEFAULT_STATION].wmo_id
BASE_URL = "https://weather.uwyo.edu/wsgi/sounding"
USER_AGENT = "noctilucent"
COLUMN_WIDTH = 7
SAVE_EVERY = 20
# Pause after each request, per worker, to stay polite towards weather.uwyo.edu.
REQUEST_PAUSE_SECONDS = 0.35
# Historical backfill: concurrent requests. Wyoming answers in 2-30 s, so the
# run is latency bound; a handful of workers multiplies throughput.
DEFAULT_WORKERS = 4
MAX_WORKERS = 8

# KINX matches the historical K index. The other new indices keep their own names.
INDEX_FIELDS = {
    "SLAT": "Station latitude",
    "SLON": "Station longitude",
    "SELV": "Station elevation",
    "SHOW": "Showalter Index",
    "LFVT": "Virtual Lifted Index",
    "SWET": "SWEAT",
    "KINX": "K index",
    "CTOT": "Cross Totals",
    "VTOT": "Vertical Totals",
    "TOTL": "Total Totals",
    "DCAPE": "Downward CAPE",
    "MUCAPE": "Most Unstable CAPE",
    "MUCIN": "Most Unstable CIN",
    "LCLP": "Lifted Condensation Level",
    "LCLT": "Temperature of the Lifted Condensation Level",
    "LCLZ": "Height of the Lifted Condensation Level",
    "CCLP": "Convective Condensation Level",
    "CCLT": "Temperature of the Convective Condensation Level",
    "CCLC": "Convective Temperature",
    "PWAT": "Precipitable Water",
}

INDEX_ROW = re.compile(
    r"<TR>\s*<TD>\s*([A-Z0-9]+)\s*</TD>\s*<TD>([^<]*)</TD>\s*<TD[^>]*>\s*([^<]*)</TD>",
    re.IGNORECASE,
)
INVENTORY_HREF = re.compile(r'href="([^"]+)"', re.IGNORECASE)
INVENTORY_TIME = re.compile(r"datetime=(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")


def sounding_url(when, station_number, product):
    stamp = when.strftime("%Y-%m-%d %H:%M:%S")
    return (
        f"{BASE_URL}?datetime={requests.utils.quote(stamp)}"
        f"&id={station_number}&src=FM35&type={product}"
    )


class FetchError(RuntimeError):
    """The sounding server failed after retries. Try this slot again later."""


# weather.uwyo.edu sometimes serves a chain that Python/certifi rejects.
# After the first SSL failure we retry without verification for this process.
_ssl_verify = True

# Wyoming often answers 503 under load; wait longer between retries than a
# short exponential (1/2/4s) so a daily cron can ride out brief outages.
HTTP_ATTEMPTS = 8
HTTP_BACKOFF_SECONDS = 5
HTTP_BACKOFF_CAP_SECONDS = 60


# Shared backoff for parallel runs. When one worker gets a server error, no worker
# starts a new request until that worker's delay has passed, so the pool backs off
# as a whole instead of each thread hammering the server on its own schedule.
_gate_lock = threading.Lock()
_gate_until = 0.0
_gate_users = 0


@contextmanager
def shared_backoff():
    """Enable the shared backoff gate for requests made inside this block."""
    global _gate_users
    with _gate_lock:
        _gate_users += 1
    try:
        yield
    finally:
        with _gate_lock:
            _gate_users -= 1


def _wait_for_gate():
    while True:
        with _gate_lock:
            if not _gate_users:
                return
            remaining = _gate_until - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(remaining)


def _close_gate(seconds):
    global _gate_until
    with _gate_lock:
        if _gate_users:
            _gate_until = max(_gate_until, time.monotonic() + seconds)


def _retry_delay(attempt, attempts):
    """Seconds to wait before the next try. No sleep after the final attempt."""
    if attempt >= attempts - 1:
        return 0
    return min(HTTP_BACKOFF_CAP_SECONDS, HTTP_BACKOFF_SECONDS * (2 ** attempt))


def http_get(url, timeout=45, attempts=HTTP_ATTEMPTS):
    """GET text. A missing sounding (HTTP 400 or 404) returns None."""
    global _ssl_verify
    last_error = None
    for attempt in range(attempts):
        _wait_for_gate()
        try:
            response = requests.get(
                url,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                verify=_ssl_verify,
            )
            if response.status_code in (400, 404):
                return None
            if response.status_code >= 500:
                raise requests.HTTPError(f"HTTP {response.status_code}")
            response.raise_for_status()
            return response.text
        except requests.exceptions.SSLError as error:
            # SSLError subclasses ConnectionError; handle it before the generic case.
            last_error = error
            if _ssl_verify:
                warnings.warn(
                    "SSL verification failed for sounding server; "
                    "continuing without certificate checks.",
                    RuntimeWarning,
                    stacklevel=2,
                )
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
                _ssl_verify = False
                continue
            delay = _retry_delay(attempt, attempts)
            if delay:
                time.sleep(delay)
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as error:
            last_error = error
            delay = _retry_delay(attempt, attempts)
            if delay:
                _close_gate(delay)
                time.sleep(delay)
    raise FetchError(f"Opvragen mislukt na {attempts} pogingen: {last_error}")


def parse_profile(html):
    """Parse the fixed-width PRE block. Wind is stored as SKNT in knots."""
    match = re.search(r"<PRE>(.*?)</PRE>", html, re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    lines = match.group(1).splitlines()
    header_index = None
    for index, line in enumerate(lines):
        if "PRES" in line and "HGHT" in line and "TEMP" in line:
            header_index = index
            break
    if header_index is None:
        return None

    header_line = lines[header_index]
    column_count = max(1, len(header_line) // COLUMN_WIDTH)
    header = [
        header_line[i * COLUMN_WIDTH:(i + 1) * COLUMN_WIDTH].strip()
        for i in range(column_count)
    ]
    while header and not header[-1]:
        header.pop()
    if not header:
        return None

    rows = []
    for line in lines[header_index + 3:]:
        if not line.strip() or set(line.strip()) <= {"-"}:
            continue
        values = []
        for index in range(len(header)):
            chunk = line[index * COLUMN_WIDTH:(index + 1) * COLUMN_WIDTH].strip()
            values.append(chunk or None)
        rows.append(values)
    if not rows:
        return None

    frame = pd.DataFrame(rows, columns=header)
    if "SPED" in frame.columns:
        frame["SKNT"] = pd.to_numeric(frame["SPED"], errors="coerce") * MS_TO_KNOTS
        frame = frame.drop(columns=["SPED"])
    for column in PROFILE_VALUE_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        else:
            frame[column] = pd.NA
    return frame[PROFILE_VALUE_COLUMNS]


def parse_indices(html):
    fields = {}
    for code, _description, raw_value in INDEX_ROW.findall(html):
        name = INDEX_FIELDS.get(code.strip().upper())
        if name is None:
            continue
        value = raw_value.strip()
        if not value:
            continue
        try:
            fields[name] = float(value)
        except ValueError:
            fields[name] = value
    return fields


def fetch_sounding(when, station_number=STATION_NUMBER):
    """Download one FM35 sounding. `when` is the inventory time, not the launch clock."""
    html = http_get(sounding_url(when, station_number, "TEXT:LIST"))
    if not html:
        return None
    profile = parse_profile(html)
    if profile is None or profile.empty:
        return None
    timestamp = pd.Timestamp(when)
    profile = profile.copy()
    profile.insert(0, "time", timestamp)
    station_row = {
        "time": timestamp,
        "Station number": str(station_number),
        "Observation time": timestamp.strftime("%y%m%d/%H%M"),
    }
    station_row.update(parse_indices(html))
    return profile, station_row


def inventory_times(year, station_number=STATION_NUMBER):
    """Nominal FM35 times for one year. Year-menu links (type=INVENTORY) are skipped."""
    probe = datetime(year, 1, 1, 0, 0)
    html = http_get(sounding_url(probe, station_number, "INVENTORY"))
    if not html:
        return []
    html = html.replace("&amp;", "&")
    found = []
    for href in INVENTORY_HREF.findall(html):
        if "type=TEXT:LIST" not in href:
            continue
        match = INVENTORY_TIME.search(href)
        if not match:
            continue
        when = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S")
        if when.year == year:
            found.append(when)
    return sorted(set(found))


def _stored_times(station):
    if station.empty or "time" not in station.columns:
        return set()
    stamps = pd.to_datetime(station["time"]).dt.floor("s")
    return set(stamps.dt.to_pydatetime())


def _resolve(station: Station | str | None) -> Station:
    if station is None:
        return get_station(DEFAULT_STATION)
    if isinstance(station, Station):
        return station
    return get_station(station)


def ensure_archive(station: Station | str | None = None):
    """Load one station's Parquet archive. Norderney converts the legacy pickle once if needed."""
    site = _resolve(station)
    profiles = load_profiles(site.slug)
    stored = load_station(site.slug)
    if not stored.empty:
        return profiles, stored
    pickle_path = store.PICKLE_PATH
    if site.slug != DEFAULT_STATION or not pickle_path.exists():
        return profiles, stored
    print(f"Parquet ontbreekt, zet {pickle_path} om.")
    with open(pickle_path, "rb") as handle:
        legacy = pickle.load(handle)
    profiles, stored = frames_from_legacy(legacy)
    save_frames(profiles, stored, site.slug)
    print(f"Omgezet: {stored['time'].nunique()} oplatingen, {len(profiles)} niveaus.")
    return load_profiles(site.slug), load_station(site.slug)


def _fetch_and_store(site, wanted, profiles, station, save_interval):
    """Fetch the wanted slots in order. Saves every `save_interval` additions and on FetchError."""
    added = 0
    failed = 0
    try:
        for when in wanted:
            observation = fetch_sounding(when, site.wmo_id)
            if observation is None:
                failed += 1
                print(f"Geen data voor {site.name} {when.strftime('%Y-%m-%d %H:%M')}")
            else:
                profile_rows, station_row = observation
                profiles, station = append_sounding(profiles, station, profile_rows, station_row)
                added += 1
                k_index = station_row.get("K index")
                print(
                    f"Opgehaald {site.name} {station_row['Observation time']}"
                    f" ({len(profile_rows)} niveaus, K index {k_index})",
                    flush=True,
                )
                if added % save_interval == 0:
                    save_frames(profiles, station, site.slug)
                    print(f"  → tussentijds opgeslagen ({station['time'].nunique()} oplatingen)", flush=True)
            time.sleep(REQUEST_PAUSE_SECONDS)
    except FetchError as error:
        if added:
            save_frames(profiles, station, site.slug)
        print(error)
        raise
    if added:
        save_frames(profiles, station, site.slug)
    return profiles, station, added, failed


def scrape_sounding(station: Station | str | None = None) -> None:
    """Fetch FM35 soundings newer than the latest stored observation of one station."""
    site = _resolve(station)
    warnings.filterwarnings("ignore", category=FutureWarning)
    profiles, stored = ensure_archive(site)
    last = latest_time(stored)
    existing = _stored_times(stored)
    if last is None:
        start = datetime.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=33)
        print(f"Geen bestaand archief voor {site.name}, inventaris van de laatste 33 dagen.")
    else:
        start = last
        print(f"Laatste meting {site.name}: {last.strftime('%Y-%m-%d %H:%M')}")

    end = datetime.now(timezone.utc).replace(tzinfo=None)
    floor = start if last is None else last
    wanted = []
    for year in range(floor.year, end.year + 1):
        for when in inventory_times(year, site.wmo_id):
            if when in existing or when > end or when <= floor:
                continue
            wanted.append(when)
    wanted = sorted(set(wanted))

    print("=" * 80)
    print(f"OPHALEN NIEUWE DATA {site.name.upper()} ({site.wmo_id})")
    print("=" * 80)
    print(f"{len(wanted)} ontbrekende FM35-oplatingen tot {end.strftime('%Y-%m-%d %H:%M')}\n")

    profiles, stored, added, failed = _fetch_and_store(site, wanted, profiles, stored, SAVE_EVERY)
    print(f"\n{added} nieuwe metingen toegevoegd, {failed} mislukt.")
    if not stored.empty:
        print(f"Laatste meting: {latest_time(stored).strftime('%Y-%m-%d %H:%M')}")
    print(f"Totaal {0 if stored.empty else stored['time'].nunique()} oplatingen.")


def fetch_single_observation(target_date, station_number=STATION_NUMBER):
    """Helper for older call sites. Returns None when the inventory slot is empty."""
    observation = fetch_sounding(target_date, station_number)
    if observation is None:
        return None
    profile_rows, station_row = observation
    info = {key: value for key, value in station_row.items() if key != "time"}
    return {
        "key": target_date.strftime("%Y-%m-%d %H:%M"),
        "table": profile_rows.drop(columns=["time"]),
        "station_info": info,
    }


def _fetch_parallel(site, wanted, profiles, station, save_interval, workers):
    """Fetch slots on `workers` threads; only the calling thread touches the archive.

    New soundings are buffered and merged into the frames at each save, so the cost
    per sounding does not grow with the archive. A slot that still fails after the
    HTTP retries is skipped and reported; a later run picks it up again because it
    is not stored. On interruption (Ctrl-C) the buffer is saved before stopping.
    """
    added = 0
    failed = 0
    pending_profiles = []
    pending_station = []

    def flush(profiles, station):
        if not pending_station:
            return profiles, station
        parts = [] if profiles.empty else [profiles]
        profiles = pd.concat(parts + pending_profiles, ignore_index=True)
        extra = pd.DataFrame(pending_station)
        station = extra if station.empty else pd.concat([station, extra], ignore_index=True)
        pending_profiles.clear()
        pending_station.clear()
        save_frames(profiles, station, site.slug)
        return profiles, station

    def task(when):
        try:
            return fetch_sounding(when, site.wmo_id)
        finally:
            time.sleep(REQUEST_PAUSE_SECONDS)

    deferred_slots = []
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"fetch-{site.slug}")
    try:
        futures = {pool.submit(task, when): when for when in wanted}
        for done, future in enumerate(as_completed(futures), start=1):
            when = futures[future]
            try:
                observation = future.result()
            except FetchError as error:
                deferred_slots.append(when)
                print(f"Uitgesteld {site.name} {when:%Y-%m-%d %H:%M}: {error}", flush=True)
                continue
            if observation is None:
                failed += 1
                print(f"Geen data voor {site.name} {when:%Y-%m-%d %H:%M}", flush=True)
                continue
            profile_rows, station_row = observation
            pending_profiles.append(profile_rows)
            pending_station.append(station_row)
            added += 1
            print(
                f"Opgehaald {site.name} {station_row['Observation time']}"
                f" ({len(profile_rows)} niveaus, {done}/{len(wanted)})",
                flush=True,
            )
            if added % save_interval == 0:
                profiles, station = flush(profiles, station)
                print(f"  → tussentijds opgeslagen ({station['time'].nunique()} oplatingen)", flush=True)
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        profiles, station = flush(profiles, station)
        raise
    pool.shutdown(wait=True)
    profiles, station = flush(profiles, station)
    return profiles, station, added, failed, sorted(deferred_slots)


def scrape_historical_data(
    station: Station | str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    save_interval: int = SAVE_EVERY,
    workers: int = 1,
) -> None:
    """Fill inventory slots in [start_date, end_date) that are not stored yet.

    Defaults to the station's first Wyoming sounding. Already stored times are skipped,
    so an interrupted run resumes where it stopped. Year inventories and soundings are
    requested on `workers` threads (capped at MAX_WORKERS); progress is saved every
    `save_interval` soundings.
    """
    site = _resolve(station)
    workers = max(1, min(int(workers), MAX_WORKERS))
    warnings.filterwarnings("ignore", category=FutureWarning)
    profiles, stored = ensure_archive(site)
    existing = _stored_times(stored)
    if start_date is None:
        start_date = site.history_start
    if end_date is None:
        end_date = datetime.now(timezone.utc).replace(tzinfo=None)

    print(
        f"Historie {site.name} ({site.wmo_id}) van {start_date:%Y-%m-%d} tot {end_date:%Y-%m-%d}, "
        f"{workers} gelijktijdige verzoeken",
        flush=True,
    )
    years = list(range(start_date.year, end_date.year + 1))
    with shared_backoff(), ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"inventory-{site.slug}") as pool:
        inventories = list(pool.map(lambda year: inventory_times(year, site.wmo_id), years))
    wanted = []
    for year, times in zip(years, inventories):
        missing = [when for when in times if start_date <= when < end_date and when not in existing]
        print(f"{year}: {len(missing)} ontbrekende oplatingen", flush=True)
        wanted.extend(missing)
    wanted.sort()

    with shared_backoff():
        profiles, stored, added, failed, deferred = _fetch_parallel(
            site, wanted, profiles, stored, save_interval, workers
        )
    if deferred:
        print(f"Tweede poging, één tegelijk, voor {len(deferred)} uitgestelde oplatingen", flush=True)
        profiles, stored, retried, retry_failed, deferred = _fetch_parallel(
            site, deferred, profiles, stored, save_interval, 1
        )
        added += retried
        failed += retry_failed
    print(
        f"Nieuw: {added}, geen data: {failed}, uitgesteld na serverfouten: {len(deferred)}, "
        f"totaal: {0 if stored.empty else stored['time'].nunique()}"
    )
    if deferred:
        print("Draai hetzelfde commando opnieuw om de uitgestelde oplatingen alsnog op te halen.")


def _parse_args(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Wyoming FM35-radiosondes ophalen.")
    parser.add_argument("--station", default=DEFAULT_STATION, choices=sorted(STATIONS))
    parser.add_argument("--historical", action="store_true", help="historische gaten vullen")
    parser.add_argument("--start", type=datetime.fromisoformat, help="begindatum, YYYY-MM-DD")
    parser.add_argument("--end", type=datetime.fromisoformat, help="einddatum (exclusief), YYYY-MM-DD")
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"gelijktijdige verzoeken bij --historical (1-{MAX_WORKERS}, standaard {DEFAULT_WORKERS})",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    if args.historical:
        scrape_historical_data(args.station, args.start, args.end, workers=args.workers)
    else:
        scrape_sounding(args.station)
