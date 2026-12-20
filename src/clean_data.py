"""Check observation times in a station archive and optionally remove corrupt soundings.

Only hard errors are removable: a missing or unreadable observation time, an impossible
date, or an observation time that disagrees with the stored time. Gaps and unusual
launch hours are reported as warnings and never removed, because every stored time
comes from the Wyoming inventory: a gap or an 03 UTC launch is what the source holds.
With --verify-inventory, stored times that the Wyoming inventory no longer lists are
removable as well.
"""

import shutil
from collections import defaultdict
from datetime import datetime
from itertools import pairwise

import pandas as pd

from src.sounding_store import (
    load_profiles,
    load_station,
    profiles_path,
    save_frames,
    station_path,
)
from src.stations import DEFAULT_STATION, STATIONS, get_station

KEY_FORMAT = "%Y-%m-%d %H:%M"
OBSERVATION_FORMAT = "%y%m%d/%H%M"
# FM35 nominal launch hours. Other hours are real but unusual: a warning, not an error.
EXPECTED_HOURS = (0, 6, 12, 18)
GAP_DAYS = 7


def analyze_timestamps(data):
    """Split station records into hard errors and valid entries.

    Returns (corrupt_entries, valid_entries, timestamp_issues). Only corrupt entries are
    removable. A valid entry at an unusual hour carries a `warnings` list instead.
    """
    corrupt_entries = []
    valid_entries = []
    timestamp_issues = defaultdict(list)

    print("=" * 80)
    print("ANALYSE VAN TIJDSTEMPELS")
    print("=" * 80)
    print()

    for key, item in data.items():
        station_info = item.get("station_info", {})
        if "Observation time" not in station_info:
            corrupt_entries.append({"key": key, "issue": "Missing Observation time", "station_info": station_info})
            timestamp_issues["Missing Observation time"].append(key)
            continue

        obs_time_str = station_info["Observation time"]
        try:
            timestamp = datetime.strptime(obs_time_str, OBSERVATION_FORMAT)
        except (TypeError, ValueError) as error:
            issue = f"Kan tijdstempel niet parsen: {error}"
            corrupt_entries.append(
                {"key": key, "issue": issue, "timestamp_str": obs_time_str, "station_info": station_info}
            )
            timestamp_issues[f"Parse error: {error}"].append(key)
            continue

        issues = {}
        if timestamp.year < 1900 or timestamp.year > 2100:
            issues["Ongeldig jaar"] = f"Ongeldig jaar: {timestamp.year}"
        stored = _key_time(key)
        if stored is not None and stored != timestamp:
            issues["Afwijkende Observation time"] = (
                f"Observation time {timestamp:%Y-%m-%d %H:%M} wijkt af van opgeslagen tijd {stored:%Y-%m-%d %H:%M}"
            )

        if issues:
            corrupt_entries.append({
                "key": key,
                "issue": "; ".join(issues.values()),
                "timestamp": timestamp,
                "timestamp_str": obs_time_str,
                "station_info": station_info,
            })
            for label in issues:
                timestamp_issues[label].append(key)
            continue

        entry = {"key": key, "timestamp": timestamp, "timestamp_str": obs_time_str, "warnings": []}
        if timestamp.hour not in EXPECTED_HOURS or timestamp.minute != 0:
            entry["warnings"].append(f"Ongebruikelijk uur: {timestamp:%H:%M} UTC")
        valid_entries.append(entry)

    return corrupt_entries, valid_entries, timestamp_issues


def _key_time(key):
    """The stored time encoded in a record key, or None for keys in another format."""
    try:
        return datetime.strptime(key, KEY_FORMAT)
    except (TypeError, ValueError):
        return None


def find_gaps(valid_entries, min_days=GAP_DAYS):
    """Periods of at least `min_days` without soundings. Informational: nothing is removable."""
    stamps = sorted(entry["timestamp"] for entry in valid_entries)
    gaps = []
    for previous, current in pairwise(stamps):
        days = (current - previous).total_seconds() / 86400
        if days >= min_days:
            gaps.append({"last_before": previous, "first_after": current, "days": days})
    return gaps


def find_not_in_inventory(valid_entries, station, inventory_times=None):
    """Entries whose time the Wyoming inventory does not list. These are removable.

    A year whose inventory comes back empty while soundings are stored is skipped and
    reported, so a server hiccup can never mark a whole year for removal. A FetchError
    from the server propagates: the check is then incomplete and nothing is removed.
    Returns (missing_entries, skipped_years).
    """
    if inventory_times is None:
        from src.sounding_scraper import inventory_times
    by_year = defaultdict(list)
    for entry in valid_entries:
        by_year[entry["timestamp"].year].append(entry)

    missing = []
    skipped = []
    for year in sorted(by_year):
        listed = set(inventory_times(year, station.wmo_id))
        print(f"Inventaris {year}: {len(listed)} tijden, {len(by_year[year])} opgeslagen", flush=True)
        if not listed:
            skipped.append(year)
            continue
        for entry in by_year[year]:
            if entry["timestamp"] not in listed:
                missing.append({**entry, "issue": "Staat niet (meer) in de Wyoming-inventaris"})
    return missing, skipped


def print_report(corrupt_entries, valid_entries, timestamp_issues, gaps, inventory_missing=()):
    """Print removable errors first, then the informational warnings."""
    unusual = [entry for entry in valid_entries if entry.get("warnings")]
    print(f"Totaal aantal entries: {len(corrupt_entries) + len(valid_entries)}")
    print(f"Geldige entries: {len(valid_entries)}")
    print(f"Fouten (verwijderbaar): {len(corrupt_entries) + len(inventory_missing)}")
    print(f"Waarschuwingen (informatief): {len(unusual)} ongebruikelijke uren, {len(gaps)} gaten")
    print()

    if timestamp_issues:
        print("=" * 80)
        print("FOUTEN PER TYPE")
        print("=" * 80)
        for issue_type, keys in timestamp_issues.items():
            print(f"\n{issue_type}: {len(keys)} entries")
            for key in keys[:5]:
                print(f"  - {key}")
            if len(keys) > 5:
                print(f"  ... en {len(keys) - 5} meer")
        print()

    if corrupt_entries or inventory_missing:
        print("=" * 80)
        print("DETAILS VAN FOUTEN (VERWIJDERBAAR)")
        print("=" * 80)
        for i, entry in enumerate([*corrupt_entries, *inventory_missing], 1):
            print(f"\n{i}. Key: {entry['key']}")
            print(f"   Probleem: {entry['issue']}")
            if "timestamp_str" in entry:
                print(f"   Tijdstempel string: {entry['timestamp_str']}")
            if "station_info" in entry:
                print(f"   Station info: {entry['station_info']}")
        print()

    if unusual or gaps:
        print("=" * 80)
        print("WAARSCHUWINGEN (INFORMATIEF, WORDEN NIET VERWIJDERD)")
        print("=" * 80)
        if unusual:
            hours = defaultdict(int)
            for entry in unusual:
                hours[entry["timestamp"].strftime("%H:%M")] += 1
            summary = ", ".join(f"{hour} UTC: {count}" for hour, count in sorted(hours.items()))
            print(f"\nOngebruikelijke uren (verwacht 00, 06, 12 of 18 UTC): {summary}")
        if gaps:
            print(f"\nGaten van {GAP_DAYS} dagen of langer:")
            for gap in gaps:
                print(
                    f"  - geen oplatingen tussen {gap['last_before']:%Y-%m-%d %H:%M} "
                    f"en {gap['first_after']:%Y-%m-%d %H:%M} ({gap['days']:.0f} dagen)"
                )
        print()


def clean_data(data, corrupt_keys, suspicious_keys=None, dry_run=True):
    """
    Remove corrupt keys from the data dict.

    dry_run=True only prints the keys that would be removed.
    """
    if suspicious_keys is None:
        suspicious_keys = []

    keys_to_remove = set(corrupt_keys + suspicious_keys)

    print("=" * 80)
    if dry_run:
        print("DRY RUN - Geen data wordt daadwerkelijk verwijderd")
    else:
        print("VERWIJDEREN VAN CORRUPTE DATA")
    print("=" * 80)
    print()

    print(f"Entries die verwijderd zouden worden: {len(keys_to_remove)}")
    print()

    for key in sorted(keys_to_remove):
        print(f"  - {key}")

    if not dry_run:
        cleaned_data = {k: v for k, v in data.items() if k not in keys_to_remove}
        print(f"\n{len(keys_to_remove)} entries verwijderd.")
        print(f"Resterende entries: {len(cleaned_data)}")
        return cleaned_data

    return None


def station_as_records(station):
    """Adapt the station table to the dict shape the timestamp checks expect."""
    data = {}
    for _, row in station.iterrows():
        timestamp = pd.Timestamp(row["time"])
        key = timestamp.strftime("%Y-%m-%d %H:%M")
        observation = row["Observation time"] if "Observation time" in row.index else None
        if observation is None or pd.isna(observation):
            observation = timestamp.strftime("%y%m%d/%H%M")
        info = {"Observation time": str(observation)}
        for column, value in row.items():
            if column in ("time", "Observation time") or pd.isna(value):
                continue
            info[column] = value
        data[key] = {"station_info": info}
    return data



def main(argv=None):
    """
    Analyse and optionally clean the Parquet archive of one station.

    Usage: python src/clean_data.py [--station SLUG] [--verify-inventory] [--clean] [--backup]
    --station: station slug (default norderney)
    --verify-inventory: also flag stored times the Wyoming inventory does not list (slow)
    --clean: remove the errors; warnings (gaps, unusual hours) are never removed
    --backup: copy the Parquet files before cleaning
    """
    import sys

    argv = sys.argv[1:] if argv is None else argv
    do_clean = "--clean" in argv
    do_backup = "--backup" in argv or do_clean
    verify = "--verify-inventory" in argv
    slug = DEFAULT_STATION
    if "--station" in argv:
        slug = argv[argv.index("--station") + 1]
        if slug not in STATIONS:
            print(f"Onbekend station '{slug}'. Kies uit: {', '.join(sorted(STATIONS))}")
            return
    profile_file = profiles_path(slug)
    station_file = station_path(slug)

    print(f"Laden van {station_file} en {profile_file}...")
    station = load_station(slug)
    profiles = load_profiles(slug)
    if station.empty:
        print(f"Fout: {station_file} is leeg of ontbreekt.")
        return

    data = station_as_records(station)
    print(f"Data geladen: {len(data)} entries gevonden.\n")

    corrupt_entries, valid_entries, timestamp_issues = analyze_timestamps(data)
    gaps = find_gaps(valid_entries)
    inventory_missing = []
    if verify:
        inventory_missing, skipped = find_not_in_inventory(valid_entries, get_station(slug))
        if skipped:
            years = ", ".join(str(year) for year in skipped)
            print(f"Let op: lege inventaris voor {years}; die jaren zijn niet gecontroleerd.\n")
    print_report(corrupt_entries, valid_entries, timestamp_issues, gaps, inventory_missing)

    remove = sorted({entry["key"] for entry in [*corrupt_entries, *inventory_missing]})
    if not remove:
        print("Geen fouten gevonden. Waarschuwingen hierboven zijn informatief en blijven staan.")
        return

    print("=" * 80)
    print("OPSCHONING")
    print("=" * 80)
    print()
    if not do_clean:
        print("Dit is een DRY RUN. Geen data wordt verwijderd.")
        print("Voeg --clean toe aan het commando om de fouten te verwijderen.")
        print("Voeg --backup toe om automatisch een backup te maken.\n")
        clean_data(data, remove, dry_run=True)
        return

    if do_backup:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        profile_backup = profile_file.with_name(f"{slug}_profiles_backup_{stamp}.parquet")
        station_backup = station_file.with_name(f"{slug}_station_backup_{stamp}.parquet")
        shutil.copy(profile_file, profile_backup)
        shutil.copy(station_file, station_backup)
        print(f"Backup gemaakt: {profile_backup.name}, {station_backup.name}\n")

    keep = ~station["time"].dt.strftime(KEY_FORMAT).isin(remove)
    cleaned_station = station.loc[keep].copy()
    cleaned_profiles = profiles.loc[
        profiles["time"].dt.strftime(KEY_FORMAT).isin(cleaned_station["time"].dt.strftime(KEY_FORMAT))
    ].copy()
    save_frames(cleaned_profiles, cleaned_station, slug)
    print("\nOpgeschoonde data opgeslagen naar de Parquet-bestanden")
    print(f"Origineel had {len(station)} entries, nu {len(cleaned_station)} entries.")


if __name__ == "__main__":
    main()
