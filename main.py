#!/usr/bin/env python3
"""Fetch new radiosondes for every station and write the static site data files."""

import logging
import sys

from src.sounding_plot import export_site
from src.sounding_scraper import scrape_sounding
from src.stations import STATIONS

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def main():
    """Scrape and export each station on its own. Returns 0 if all succeed, 1 if any fails."""
    failed = []
    for station in STATIONS.values():
        try:
            logger.info(f"Start met het verzamelen van sounding data voor {station.name}...")
            scrape_sounding(station)

            logger.info(f"Start met het exporteren van de meetpagina voor {station.name}...")
            export_site(station)
        except Exception as e:
            logger.error(f"Er is een fout opgetreden bij {station.name}: {e!s}")
            failed.append(station.name)

    if failed:
        logger.error(f"Mislukt voor: {', '.join(failed)}")
        return 1
    logger.info("Script succesvol uitgevoerd!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
