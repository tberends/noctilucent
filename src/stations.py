"""Radiosonde stations served by the site. All come from the Wyoming FM35 product."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Station:
    """One launch site. `slug` is used in file names and in the site URL."""

    slug: str
    wmo_id: str
    name: str
    country: str
    operator: str
    lat: float
    lon: float
    history_start: datetime
    launch_note: str
    # Usual top of the current profiles; launch_note mentions the same height.
    sonde_top_km: int


STATIONS: dict[str, Station] = {
    "norderney": Station(
        slug="norderney",
        wmo_id="10113",
        name="Norderney",
        country="Duitsland",
        operator="DWD",
        # DWD CDC station list and NOAA IGRA2 GMM00010113.
        lat=53.7123,
        lon=7.1519,
        # First FM35 sounding in the Wyoming inventory.
        history_start=datetime(2011, 6, 21),
        launch_note=(
            "De ballonnen vertrekken van DWD-station 10113 op Norderney, om 00:00 en 12:00 UTC, "
            "en af en toe om 06:00 of 18:00. Een oplating geeft temperatuur, vocht en wind "
            "van het oppervlak tot de top van de sonde, meestal rond 30 km."
        ),
        sonde_top_km=30,
    ),
    "de_bilt": Station(
        slug="de_bilt",
        wmo_id="06260",
        name="De Bilt",
        country="Nederland",
        operator="KNMI",
        # NOAA IGRA2 NLM00006260.
        lat=52.1000,
        lon=5.1833,
        # The Wyoming inventory starts in 1973.
        history_start=datetime(1973, 1, 1),
        launch_note=(
            "De ballonnen vertrekken van KNMI-station 06260 in De Bilt, sinds 2013 meestal "
            "één keer per dag rond 00:00 UTC. Tussen november 2014 en oktober 2024 staan er "
            "geen FM35-berichten van De Bilt in de bron. Sinds oktober 2024 loopt het profiel "
            "tot 100 hPa, ongeveer 16 km; oudere oplatingen reiken tot 23 à 27 km."
        ),
        sonde_top_km=16,
    ),
}

DEFAULT_STATION = "norderney"


def get_station(slug: str) -> Station:
    """Return the station for `slug`. Raises KeyError with the known slugs."""
    try:
        return STATIONS[slug]
    except KeyError:
        known = ", ".join(sorted(STATIONS))
        raise KeyError(f"Onbekend station '{slug}'. Kies uit: {known}") from None
