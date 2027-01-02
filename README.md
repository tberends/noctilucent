<p align="center">
  <img src="app/images/icon-192.png" alt="Noctilucent" width="96" height="96">
</p>

# Noctilucent

Statische site met radiosondes van DWD-station Norderney (10113) en KNMI-station De Bilt (06260). De pagina toont temperatuur, wind, vocht, potentiële temperatuur, K-index, CAPE en lifted index tegen hoogte en tijd. Bovenaan kies je de locatie; Norderney is de standaard, `?station=de_bilt` opent direct De Bilt. De pagina heeft de secties Trajectorie, Metingen, Analyse en Toelichting. Trajectorie laat zien hoe de ballon tijdens een oplating met de wind meedreef, Analyse vergelijkt jaren op één drukniveau.

Bron voor beide stations: University of Wyoming Atmospheric Soundings, product FM35.

## Vereisten

- Python 3.13 (zoals in de GitHub Actions-workflows)
- Afhankelijkheden staan in `pyproject.toml`

```bash
git clone https://github.com/tberends/noctilucent.git
cd noctilucent
pip install -e .
```

Voor ontwikkeling (pytest en HTTP-mocks):

```bash
pip install -e ".[dev]"
```

Het archief staat per locatie in `data/<station>_profiles.parquet` (niveaus) en `data/<station>_station.parquet` (indices per oplating), met `<station>` = `norderney` of `de_bilt`. De stations zelf staan in `src/stations.py`.

## Gebruik

Nieuwe oplatingen voor alle stations ophalen en de pagina vernieuwen (een fout bij het ene station blokkeert het andere niet):

```bash
python main.py
```

Alleen de exportbestanden voor één station schrijven:

```bash
python -c "from src.sounding_plot import export_site; export_site('de_bilt')"
```

Per station levert dat `app/data/<station>-meta.json`, `<station>-recent.bin` (laatste 60 dagen, losse oplatingen), `<station>-year.bin` (laatste 400 dagen, daggemiddelden) en `<station>-archive.bin` (hele reeks in maximaal 1.200 gelijke tijdvakken; een vak zonder oplating blijft leeg, zodat gaten zichtbaar blijven). De trajecten staan in `<station>-traj.json` en `.bin` (laatste 60 dagen) en in `<station>-year-traj.json` en `.bin` (laatste 400 dagen). Het jaarverloop per drukniveau staat in `<station>-seasonal.json` en `.bin`. De browser tekent die bestanden in `index.html`.

Historie ophalen of gaten vullen. Standaard begint dit bij de eerste oplating van het station in de Wyoming-inventaris; bestaande tijden worden overgeslagen en er wordt elke 20 oplatingen opgeslagen, dus een onderbroken run kan gewoon opnieuw worden gestart:

```bash
python -m src.sounding_scraper --station de_bilt --historical
python -m src.sounding_scraper --station norderney --historical --start 2011-06-01 --end 2015-01-01
```

Met `--historical` gaan de jaarinventarissen en de oplatingen over meerdere gelijktijdige verzoeken (`--workers`, standaard 4, maximaal 8). Alleen de hoofdthread schrijft het archief; nieuwe oplatingen worden gebufferd en elke 20 stuks weggeschreven, en bij Ctrl-C wordt de buffer eerst opgeslagen. Een oplating die na alle HTTP-pogingen nog faalt, wordt overgeslagen en gemeld; draai hetzelfde commando opnieuw om die alsnog op te halen. Houd het aantal workers bescheiden: weather.uwyo.edu is een universiteitsserver en antwoordt bij drukte met HTTP 503.

De volledige De Bilt-historie is ongeveer 46.000 oplatingen. Draai dit lokaal, niet in GitHub Actions.

Tijdstempels controleren of corrupte oplatingen verwijderen:

```bash
python -m src.clean_data --station de_bilt
python -m src.clean_data --station norderney --clean --backup
python -m src.clean_data --station de_bilt --verify-inventory
```

De controle maakt onderscheid tussen fouten en waarschuwingen. Alleen fouten worden met `--clean` verwijderd: een ontbrekende of onleesbare `Observation time`, of een `Observation time` die afwijkt van de opgeslagen tijd. Met `--verify-inventory` komen daar oplatingen bij die niet (meer) in de Wyoming-inventaris staan; dat kost ongeveer 50 seconden per jaar. Een jaar waarvoor de inventaris leeg terugkomt, wordt overgeslagen in plaats van leeggemaakt.

Gaten van een week of langer en oplatingen op andere uren dan 00, 06, 12 of 18 UTC zijn waarschuwingen. Ze komen in het rapport, maar worden nooit verwijderd: elke opgeslagen tijd komt uit de inventaris, dus een gat (zoals De Bilt 2014–2024) of een oplating om 03 UTC is wat de bron bevat.

## Trajectorie

Het paneel staat boven de grafieken en laadt Three.js en de ondergrond zodra het bijna in beeld is. De cursor in de grafieken kiest de oplating en de hoogte van de ballon. Met de slider of de afspeelknop doorloop je de vlucht, en de hoogte van de ballon staat als gele stippellijn in de hoogtegrafieken.

Het spoor is standaard geel. Je kunt het ook kleuren op hoogte, temperatuur, wind, relatieve vochtigheid, mengverhouding of potentiële temperatuur, met dezelfde kleurschalen als in de grafieken en het hodogram. "Hele periode" toont alle oplatingen in beeld tegelijk. Bij "Een jaar" tonen de grafieken daggemiddelden en laat het 3D-beeld de laatste oplating van de gekozen dag zien. Bij "Alles" is er geen traject, omdat die periode gemiddelden over meerdere oplatingen bevat.

Three.js 0.188.0 (MIT-licentie) staat ongewijzigd in `app/vendor/three/`, met alleen de onderdelen die het paneel gebruikt. Neem bij een nieuwe versie alle bestanden in die map uit dezelfde release over.

### Berekening

FM35 bevat geen positie of tijd per niveau. `src/trajectory.py` reconstrueert het traject daarom uit de wind:

- De ballon stijgt met 5 m/s en drijft in elke laag mee met het gemiddelde van de wind onder en boven in die laag.
- Het traject begint bij het laagste en eindigt bij het hoogste niveau met wind. Voor De Bilt is dat ongeveer 16 km.
- De export bevat elke 30 seconden (150 m) een punt, en voor het jaar elke 90 seconden (450 m). Meetwaarden buiten het gemeten bereik blijven leeg.

De kaart onder "Toelichting" gebruikt dezelfde trajecten, behalve bij "Alles".

De positie en de vluchttijd zijn dus schattingen. Voor 7 oplatingen uit november en december 2026 zijn ze vergeleken met de GPS-posities in BUFR. De horizontale afwijking was 0,2 tot 9,0 km bij een drift van 5 tot 112 km, en de afwijking in tijd was maximaal 7,6 minuten. De daling na het knappen van de ballon ontbreekt.

### Ondergrond

De ondergrond heeft twee stijlen, reliëf en satelliet. Elke stijl bestaat uit een beeld van het hele gebied (ongeveer 390 m per pixel) en een scherper beeld van 280 bij 280 km rond elk station (ongeveer 70 m per pixel). De beelden staan als `ground-*.webp` in `app/images/` en horen niet bij de dagelijkse update. Opnieuw maken is alleen nodig bij een nieuw station of een andere stijl:

```bash
pip install -e ".[ground]"
python -m src.ground_texture --cache <map voor gedownloade tegels>
```

Hoogte en satellietbeeld komen van [Mapterhorn](https://mapterhorn.com/attribution/) en bevatten gewijzigde Copernicus Sentinel-gegevens. Het water komt van [OpenFreeMap](https://openfreemap.org/), © [OpenMapTiles](https://www.openmaptiles.org/), met data van [OpenStreetMap](https://www.openstreetmap.org/copyright).

## Analyse

De sectie toont één grootheid op één drukniveau (standaard temperatuur op 10 hPa) van januari tot en met december. Maximaal vier gekozen jaren staan als lijn over de pluim van alle jaren. `src/seasonal.py` berekent alles; de browser tekent alleen.

- Alleen niveaus die in het FM35-bericht staan tellen mee, er wordt niet naar een drukniveau geïnterpoleerd. Een dagwaarde is het gemiddelde van de oplatingen op die UTC-dag.
- De mediaan en de banden (25–75% en 10–90%) gebruiken alle daggemiddelden in een venster van 15 dagen rond de datum, uit alle jaren en inclusief het getoonde jaar. Nodig zijn minstens 5 jaren en 30 dagwaarden.
- Minimum en maximum gelden voor de datum zelf, bij minstens 5 jaren. Ze vervallen als minder dan de helft van de datums dat haalt.
- Niet elke ballon haalt de hoogste niveaus. Op Norderney heeft 58% van de oplatingen een meting op 10 hPa, in De Bilt 3% en geen enkele na 2014. De pluim kan daar vertekend zijn.

Evidente fouten worden alleen in deze export weggelaten; het Parquet-archief blijft ongewijzigd. Een temperatuur of hoogte vervalt bij meer dan 6 robuuste standaardafwijkingen van de maandmediaan (wind: 7), maar alleen als de oplatingen binnen 48 uur die waarde niet ondersteunen. Zo blijven stratosferische opwarmingen en stormen staan. Boven 12 standaardafwijkingen vervalt een waarde altijd, net als een relatieve vochtigheid buiten 0–100%. Voor De Bilt zijn dat 134 niveaus, 14 windwaarden en 58 vochtwaarden, voor Norderney geen enkele.

De weergave volgt de jaargrafieken van [NASA Ozone Watch](https://ozonewatch.gsfc.nasa.gov/meteorology/) en [NSIDC Charctic](https://nsidc.org/sea-ice-today/sea-ice-tools/charctic-interactive-sea-ice-graph).

## Testen

De suite onder `tests/` dekt de parsers, het Parquet-archief, de WMO-tropopauzebepaling, de trajectberekening, het jaarverloop, de ondergrond, de export naar `app/data` en het veldcontract met `atmosphere.js` en `analysis.js`. De tests van de ondergrond worden overgeslagen als Pillow ontbreekt (groep `ground`). HTTP-aanroepen naar Wyoming worden gemockt; er is geen live netwerk nodig.

```bash
pip install -e ".[dev]"
pytest
```

Fixtures staan in `tests/fixtures/` (ingekorte FM35-HTML van station 10113). `.github/workflows/tests.yml` draait dezelfde suite op Python 3.13 bij elke push naar `main` en bij pull requests.

## Automatische update

`.github/workflows/python-cron.yml` draait dagelijks om 17:00 UTC (GitHub start de run vaak later) en kan handmatig worden gestart. De job roept `main.py` aan, commit gewijzigde Parquet- en `app/data`-bestanden en pusht naar `main`.

`scrape_sounding` begint per station bij de laatste opgeslagen oplating en haalt alle latere FM35-tijdstippen uit de Wyoming-inventaris. Als een eerdere run faalde (bijvoorbeeld HTTP 503), vult de volgende geslaagde run die achterstand in één keer aan.

## Projectstructuur

```
noctilucent/
├── main.py                 # scrape + export
├── index.html              # GitHub Pages-ingang
├── src/
│   ├── stations.py         # Norderney en De Bilt: id, coördinaten, beginjaar
│   ├── sounding_scraper.py # Wyoming FM35 ophalen
│   ├── sounding_store.py   # Parquet lezen en schrijven
│   ├── sounding_plot.py    # export naar app/data
│   ├── trajectory.py       # traject uit de wind, export voor 3D en kaart
│   ├── seasonal.py         # jaarverloop per drukniveau voor de sectie Analyse
│   ├── ground_texture.py   # ondergrond van het 3D-beeld, handmatig
│   └── clean_data.py       # tijdstempelcontrole
├── data/
│   ├── norderney_profiles.parquet
│   ├── norderney_station.parquet
│   ├── de_bilt_profiles.parquet
│   └── de_bilt_station.parquet
├── app/
│   ├── data/               # <station>-meta.json, -recent/-year/-archive.bin, -traj, -year-traj en -seasonal (.json/.bin)
│   ├── scripts/            # grafieken, kaart, 3D-paneel (flight-panel.js, trajectory-3d.js), jaarverloop (analysis.js)
│   ├── styles/
│   ├── vendor/three/       # Three.js 0.188.0 met licentie
│   └── images/
├── tests/                  # pytest-suite en fixtures
├── pyproject.toml
└── .github/workflows/
    ├── python-cron.yml
    └── tests.yml
```

Paden in `index.html` zijn relatief, zodat de site zowel op de root als onder `/noctilucent/` werkt.

## Tropopauze

`find_tropopause` volgt de WMO-definitie: het laagste niveau boven 5.000 m waar de temperatuurgradiënt groter is dan −2 °C/km, en waar het gemiddelde over de volgende 2 km ook boven −2 °C/km blijft.

## Data

Beschikbaarheid in de Wyoming-inventaris (FM35), gecontroleerd in december 2026:

| | Norderney (DWD 10113) | De Bilt (KNMI 06260) |
|---|---|---|
| Eerste oplating | 21 juni 2011 | 1 januari 1973 |
| Gaten | geen grote | 4 november 2014 t/m 21 oktober 2024 |
| Frequentie | 00:00 en 12:00 UTC (soms 06:00 of 18:00) | 1973–74 2×, 1975–2001 4×, 2003–2012 2× per dag; sinds 2013 meestal 1× (00:00 UTC) |
| Profiel | oppervlak tot ongeveer 30 km | tot 23–27 km; sinds oktober 2024 tot 100 hPa (ongeveer 16 km) |
| Indices | K-index, MUCAPE, (virtuele) lifted index | idem |

Voor De Bilt staat sinds 2018 ook een BUFR-product met profielen tot circa 30 km in de bron. Dat wordt bewust niet gebruikt: de site houdt beide stations op hetzelfde FM35-product.

Klimatologie en anomalieën worden per station over de volledige reeks berekend. Voor De Bilt is dat 1973–heden (met de trend erin), en boven 16 km alleen 1973–2014.

De oudere oppervlakte-CAPE en lifted index lopen tot 26 juni 2026. Daarna volgen MUCAPE en de virtuele lifted index uit de FM35-interface.
