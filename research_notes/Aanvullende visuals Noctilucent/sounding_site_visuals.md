# Sounding site visual patterns

Research notes on visual treatments used by radiosonde / atmospheric sounding websites and dashboards, aimed at complementary ideas for Noctilucent (Norderney 10113). Focus: evidence from real meteorological sites and open-source Skew-T tools, not generic UX advice.

---

## Which visual treatments do University of Wyoming soundings, NOAA, DWD, ECMWF, Skew-T tools, and similar meteorological sites use beyond plain line charts?

### Takeaway
Peer sounding sites almost never stop at bare T/Td lines: they combine thermodynamic diagram conventions (skewed isotherms, adiabats, mixing-ratio lines), wind-barb columns, side wind-speed ribbons/profiles, parcel traces with CAPE/CIN shading, previous-sounding ghost overlays, and dense index legends with conditional color coding.

### Cited Findings
- University of Wyoming’s radiosonde archive offers PNG Skew-T output (plus text/CSV), and the Wyoming upper-air hub also links Upper Air Maps and Balloon Trajectory Forecasts as sibling products to soundings — [Wyoming Radiosonde Archive](http://www.weather.uwyo.edu/upperair/sounding.shtml); [Wyoming Upperair hub](http://www.weather.uwyo.edu/upperair/); [Wyoming Upper Air Maps](http://www.weather.uwyo.edu/upperair/uamap.shtml).
- A Skew-T primer that walks through the same Blacksburg sounding shows Wyoming-style extras beyond T/Td: wind-barb column, a colorful vertical wind-speed ribbon, a parallel wind-speed line plot, and “extra background lines” for stability interpretation (dry/moist adiabats context) — [Understanding the Weather – Basic Skew-T Primer](https://understandingtheweather.org/a-basic-skew-t-primer/).
- NOAA NWS points users to SPC soundings and Wyoming soundings as primary Skew-T viewing destinations — [NWS Skew T Viewing Links](https://www.weather.gov/upperair/SkewTViewing).
- NOAA RUC/GSD interactive soundings historically laid out **Skew-T + hodograph + wind plot** together; mouseover cross-highlights a hodograph segment, wind-speed curve, and wind barb simultaneously, and prints T, Td, θ, pressure, and pressure altitude at the cursor — [rucsoundings.noaa.gov help](https://rucsoundings.noaa.gov/help.html).
- NWS local RAOB image products (documented in detail) use red T / green Td for the latest sounding, dim the prior 00/12-hour profile to ~20% brightness as a ghost overlay, color-code wind barbs by speed breakpoints, shade CAPE orange and CIN cyan/light blue when thresholds are met, emphasize 0°C and selected cold isotherms (−10/−12/−18/−30°C depending on season), draw parcel and DCAPE traces, and print large index blocks with threshold-colored text (CAPE, CIN, PWAT, SCP, STP, etc.) — [NWS UNR RAOB help PDF](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf).
- SPC experimental observed soundings are rendered with NSHARP as large multi-panel graphics (skew-T, hodograph, wind-speed plot, legend/derived parameters); CAPE is commonly described as red-shaded positive area and CIN as blue-shaded negative area on educational NOAA Skew-T material — [SPC Observed Sounding Archive](https://www.spc.noaa.gov/exper/soundings/); [NOAA JetStream Max – Severe Weather](https://www.noaa.gov/jetstream/upperair/severe-weather); [Skew-T source comparison article](http://newlangsyne.com/articles/skewt/comparison.htm).
- DWD hobby/public radiosonde pages use a **T-logP** diagram (not always full Skew-T): solid black T, dashed black Td, black wind barbs/arrows on pressure levels, plus a **narrow right-hand wind-speed curve panel** — [DWD Höhenwettermeldungen Europa](https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html) (example graphic: `hoehe_greifswald.png` linked from that page).
- MetPy gallery/tutorial patterns that dominate open-source Skew-T tooling: red T / green Td, `plot_barbs`, dry/moist adiabats + mixing lines, black parcel path, LCL marker, `shade_cape` / `shade_cin`, cyan dashed 0°C isotherm, and a hodograph (inset or GridSpec side panel) with optional color mapping by height or wind speed — [MetPy Upper Air Sounding Tutorial](https://unidata.github.io/MetPy/latest/tutorials/upperair_soundings.html); [Hodograph Inset](https://unidata.github.io/MetPy/latest/examples/plots/Hodograph_Inset.html); [Skew-T Complex Layout](https://unidata.github.io/MetPy/latest/examples/plots/Skew-T_Layout.html).
- ECMWF public visualization emphasis (OpenCharts / ecCharts) is primarily **horizontal map layers** (winds as arrows at many pressure/height levels, shear products, etc.) rather than a Wyoming-style observed Skew-T archive; third-party model-sounding sites (e.g. metdata.org listing ECMWF/ICON profiles + hodographs + thundeR severe indices) fill that gap for forecast soundings — [ECMWF charts](https://charts.mcp.ecmwf.int/); [ecCharts layer list](https://eccharts.ecmwf.int/tools/layer-list/); [Model Forecast Soundings (metdata.org)](https://metdata.org/model_soundings.html).
- SondeHub’s tracker adds an on-demand Skew-T for selected live/historical radiosondes (not all sonde types supported), tying telemetry maps to thermodynamic plots — [SondeHub Tracker](https://sondehub.org/).

### Inferences
- The “beyond line charts” vocabulary for sounding peers is highly conventional: diagram fiducials, wind column, CAPE/CIN fill, parcel path, prior-sounding ghost, and index strip. Atmospheric mood comes more from these domain-specific glyphs than from generic dashboard chrome.
- European agency public pages (DWD) often stay visually quieter than US severe-weather NSHARP products: black T/Td, barb column, small wind-speed inset — useful reference for a scientific dark theme that wants restraint.
- ECMWF’s public face is map/meteogram-centric; borrowing ECMWF “look” for a single-station radiosonde site means map/field overlays and ensemble-style meteograms more than Skew-T flourishes.

### Gaps
- Direct live fetch of Wyoming pages returned 502 during this research pass; Wyoming features above rely on search snippets, NWS links, and the Understanding-the-Weather walkthrough of Wyoming PNG Skew-T output rather than a freshly scraped Wyoming HTML form.
- metdata.org returned HTTP 500 when fetched; the model+hodograph+index claim is from search indexing of that page and should be re-checked live before citing UI details pixel-for-pixel.
- No strong primary ECMWF page was found that mirrors Wyoming’s observed radiosonde Skew-T archive; ECMWF evidence here is about forecast chart layers, not radiosonde presentation.

---

## What map overlays, trajectory plots, vertical cross-sections, wind barbs, hodographs, or index gauges are common?

### Takeaway
Common complementary visuals are: station-picker maps; pressure-level upper-air analysis maps with observations; balloon trajectory / HYSPLIT path + height–time panels; hodographs with layer coloring and storm-motion markers; wind-barb columns and color-by-speed barbs; and threshold-colored index readouts (sometimes gauge-like). True vertical cross-sections are more NWP/chart products than single-station radiosonde pages; live sonde trackers emphasize GPS ascent/descent trails colored by altitude.

### Cited Findings
- **Wind barbs:** Standard on Skew-T/T-logP plots (Wyoming/DWD/MetPy/SPC/NWS). DWD places black barbs on the T-logP and duplicates speed as a side curve — [DWD Höhenwettermeldungen](https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html). NWS RAOB products color current barbs by speed breakpoints (12.5…122.5 kt) and draw prior-cycle barbs smaller/dimmer — [RAOB help PDF](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf). MetPy `SkewT.plot_barbs` supports optional color mapping array `c` — [MetPy SkewT API](https://unidata.github.io/MetPy/latest/api/generated/metpy.plots.SkewT.html).
- **Hodographs:** Core of SPC/NSHARP and MetPy layouts. SPC: winds as vectors from origin, color-coded ~3 km layers, 1 km height ticks, brown square for LFC–EL mean wind, LM/RM supercell motion crosshairs, dark cyan effective-inflow bounds — [SPC Hodograph help](https://www.spc.noaa.gov/exper/soundings/help/hodoarea.html). NWS local products: magenta/red/green/blue segments for 0–0.5 / 0.5–3 / 3–7 / 7–10 km, 8 kt gray circle at origin, RM/LM markers, bulk shear and SRH indices — [RAOB help PDF](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf). MetPy: separate axes or 40% inset, `add_grid`, `plot_colormapped` by height or speed — [Hodograph Inset](https://unidata.github.io/MetPy/latest/examples/plots/Hodograph_Inset.html).
- **Index “gauges” / legends:** Less literal dial gauges; more **threshold-colored numeric panels**. Examples: SBCAPE/MLCAPE color thresholds (magenta/red/blue/black), PW percentile highlighting, SCP/STP coloring, Bulk3 shear highlighting for QLCS mesovortex risk — [RAOB help PDF](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf). NOAA educational material maps CAPE magnitude to weak/moderate/strong/extreme bins — [JetStream Max](https://www.noaa.gov/jetstream/upperair/severe-weather). SPC mesoanalysis documents sb/mu/ml parcel prefixes and dozens of derived fields — [SPC Mesoanalysis intro](https://www.spc.noaa.gov/exper/mesoanalysis/help/begin.html).
- **Trajectory / balloon path maps:** Wyoming Balloon Trajectory Forecasts take lat/lon, GFS run, burst altitude, optional descent physics; outputs include map list and Google Earth KML — [Wyoming Balloon Trajectory Forecasts](http://www.weather.uwyo.edu/upperair/balloon_traj.html). NOAA READY HYSPLIT trajplot pairs an **x–y map** of the path with a **z–t vertical panel** (height vs time in pressure, m AGL, or theta), optional distance rings, colored trajectories, source symbol, GIS/KMZ export — [HYSPLIT Trajectory Display S230](https://www.ready.noaa.gov/hysplitusersguide/S230.htm); [HYSPLIT graphic options example](https://www.ready.noaa.gov/hypub-bin/trajplot1.pl?proc=1896). READY also exposes an NWS upper-air sounding entry form — [READY NWS Upper-Air Sounding](https://www.ready.noaa.gov/ready2-bin/sonde.pl).
- **Live radiosonde track maps (telemetry):** SondeHub and derivative trackers plot ascent/descent symbols, GPS trails, landing predictions, and often altitude-colored paths; SondeHub adds Skew-T for selected flights — [SondeHub](https://sondehub.org/); [JTWeatherNow Live Radiosonde Tracker](https://jtweathernow.com/radiosondes) (altitude-banded path colors, dashed forecast paths, max-altitude pin, replay); [EarthPane balloon tracker](https://earthpane.com/weather-balloon-tracker); [Sondewatch](https://fractaldoctor.github.io/Sondewatch/) (flown track + predicted landing, altitude/T/Td/wind charts with freezing level and tropopause markers); [Sonde Predict](https://oh2gba.github.io/SondePredict/) (map + 3D + altitude–wind profile, ensemble landing area).
- **Upper-air / station maps:** Wyoming upper-air maps by region and level (observations or analysis; levels from 10–1000 hPa plus thickness, vorticity, Lifted/K indices, precipitable water) — [Wyoming Upper Air Maps](http://www.weather.uwyo.edu/upperair/uamap.shtml). NWS upper-air sounding page uses a station map / SID table to jump to data — [NWS Upper Air Sounding Data](https://www.weather.gov/upperair/sounding).
- **Vertical cross-sections:** Not a staple of single-station observed-sounding pages in the sources above. ECMWF/ecCharts inventory emphasizes horizontal winds, shear, vertical velocity at fixed levels rather than a sounding-page cross-section product — [ecCharts layer list](https://eccharts.ecmwf.int/tools/layer-list/). DWD aviation “Vertikalprofile” are station/model vertical profiles (temps), complementary to meteograms, not synoptic cross-sections — [DWD Vertikalprofile](https://www.dwd.de/DE/fachnutzer/luftfahrt/download/produkte/vertikalprofile/vertikalprofile_download.html). HYSPLIT’s z–t panel is the closest widespread “cross-section-like” companion to a trajectory map.

### Inferences
- For radiosonde peers, the high-ROI extras are **hodograph**, **wind-speed side panel**, **trajectory map (± height–time)**, and **threshold-colored indices** — not full atmospheric cross-sections.
- Map treatments split into two families: (1) synoptic upper-air analysis maps, (2) balloon flight-path / recovery maps. Noctilucent’s existing station map sits closer to (1)/(station context); Norderney flights could borrow (2) without replacing thermodynamic charts.
- “Index gauges” in met practice are usually typographic heatmaps (color of the number), not circular dashboard gauges.

### Gaps
- Limited primary documentation of KNMI public radiosonde Skew-T visuals; KNMI hits were mostly HARMONIE data products and weather maps, not sounding UI.
- Few formal design write-ups of *scientific* sounding dashboards; consumer weather-app case studies dominate “dashboard UI” search results and are only weakly analogous.
- No citable example of a widely used CAPE “needle gauge” on an operational sounding site; color thresholds dominate.

---

## Which of those ideas would fit a static site that already shows temperature/wind/moisture/theta fields, CAPE/K-index time series, a sounding profile, and a station map?

### Takeaway
Best complementary fits for a static single-station site like Noctilucent: enrich the existing sounding profile (barbs, CAPE/CIN shade, 0°C / key isotherms, prior-sounding ghost, wind-speed ribbon), add a compact hodograph, optionally a simple ascent/drift or predicted-trajectory path on the station map, and turn CAPE/K-index panels into threshold-aware readouts — while skipping live chase maps, heavy NSHARP index walls, and NWP cross-sections that need model grids.

### Cited Findings
- Noctilucent already covers multi-field time series, CAPE/K-index series, a sounding profile, and a station map (assignment constraint). Peer sites that add value *around* a core profile typically add: wind barbs + side wind-speed curve ([DWD](https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html)), CAPE/CIN shading + parcel path ([MetPy tutorial](https://unidata.github.io/MetPy/latest/tutorials/upperair_soundings.html); [JetStream](https://www.noaa.gov/jetstream/upperair/severe-weather)), prior-sounding dim overlay ([RAOB help](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf)), and a hodograph inset/side panel ([SPC hodograph](https://www.spc.noaa.gov/exper/soundings/help/hodoarea.html); [MetPy Hodograph Inset](https://unidata.github.io/MetPy/latest/examples/plots/Hodograph_Inset.html)).
- Static PNG/GIF workflows are already the norm for Wyoming, DWD hobby temps, and SPC NSHARP images — so pre-rendered complementary panels fit a static site without needing interactive Java applets like historical rucsoundings — [Wyoming archive](http://www.weather.uwyo.edu/upperair/sounding.shtml); [SPC soundings](https://www.spc.noaa.gov/exper/soundings/); [DWD](https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html).
- Trajectory overlays can be static: Wyoming KML/map forecasts and HYSPLIT trajplot GIF/PDF with map + z–t panel are batch products — [Wyoming balloon traj](http://www.weather.uwyo.edu/upperair/balloon_traj.html); [HYSPLIT S230](https://www.ready.noaa.gov/hysplitusersguide/S230.htm). Live SondeHub-style trackers are richer but are product categories of their own ([SondeHub](https://sondehub.org/)).
- CAPE/K-index **time series** already present can borrow peer **threshold coloring** language (e.g. CAPE weak/moderate/strong bins; PW percentile colors) without new chart types — [JetStream CAPE table](https://www.noaa.gov/jetstream/upperair/severe-weather); [RAOB index coloring](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf).
- Field maps for T/wind/moisture/θ already exist in-product; Wyoming’s pressure-level maps and ECMWF wind/shear layers suggest complementary **level-selector + barb/streamline overlay** language if map enrichment is desired — [Wyoming uamap](http://www.weather.uwyo.edu/upperair/uamap.shtml); [ecCharts layers](https://eccharts.ecmwf.int/tools/layer-list/).

### Inferences
- **High fit (recommend for Noctilucent exploration):**
  1. Wind-barb column and/or wind-speed ribbon beside the existing sounding profile (DWD/MetPy/Wyoming convention).
  2. CAPE/CIN area fill + parcel path on the sounding (MetPy/SPC/NWS).
  3. Compact hodograph (layer-colored, 1 km ticks) — shear storytelling not duplicated by theta/wind field maps.
  4. Ghost overlay of previous 00/12 UTC sounding on the profile.
  5. Emphasized 0°C isotherm (and maybe tropopause / freezing-level markers as Sondewatch-style annotations).
  6. Threshold colors on existing CAPE/K-index series and numeric callouts (not new gauge widgets).
  7. Optional static balloon drift / predicted path polyline on the station map for Norderney launches (Wyoming/HYSPLIT/SondePredict family), if GPS or forecast winds are available offline.
- **Medium fit:** Small index strip (PWAT, LCL, shear 0–6 km) next to the sounding — keep short; SPC’s full NSHARP wall is overkill for a coastal climate/monitoring product.
- **Low fit / skip for now:** Live chase-car maps, ensemble landing ellipses as a primary feature, synoptic vertical cross-sections, supercell RM/LM motion clutter (unless severe-convection storytelling is a goal), ECMWF full-layer GIS stacks.

### Gaps
- This pass did not audit Noctilucent’s current chart implementations in code; “fit” judgments are based on the feature list in the research assignment, not a UI inventory of the live site.
- Availability of per-ascent GPS tracks or burst/descent metadata for Norderney 10113 (needed for true flight-path overlays) was not verified here.

---

## What should be avoided as cliché or clutter for a scientific dark-theme product?

### Takeaway
Avoid consumer-weather dashboard tropes (glassmorphism card grids, neon gauge packs, equal-weight metric walls) and avoid severe-weather NSHARP maximalism (dozens of colored indices, RM/LM storm-motion chrome) on a dark scientific site; prefer sparse domain glyphs, restrained accent color for thresholds, and one clear reading order.

### Cited Findings
- Consumer/weather-dashboard case studies repeatedly warn that **equal visual weight across many metrics creates noise**; they push hierarchy (now → details → next → later), grouped metrics, and consistent repeated patterns — [WeatherFlow dashboard case study](https://matecodestudio.com/weatherflow.html). Dark glassmorphism concepts organize metrics into many glass panels — a consumer look, not an operational sounding diagram — [Contra dark glassmorphism weather dashboard](https://contra.com/community/2H505Rt3-title-weather-dashboard-ui-dark).
- Desktop weather apps such as StormDesk showcase many **animated/circular gauge styles** (Orbit Glass, Neon Trace, Liquid Chrome, etc.) and dense card rows — [StormDesk](https://github.com/d4vid87/stormdesk). That gauge vocabulary is largely absent from Wyoming/DWD/SPC/MetPy primary sounding UIs, which use plots and typed indices instead.
- SPC/NSHARP and local NWS RAOB images are information-dense by design (large multi-panel graphics, long index legends, supercell motion symbology) — powerful for forecasters, easy to feel crowded on a public science site — [SPC soundings](https://www.spc.noaa.gov/exper/soundings/); [Skew-T comparison noting “bigly” SPC graphic](http://newlangsyne.com/articles/skewt/comparison.htm); [RAOB help](https://www.weather.gov/media/unr/soo/RAOBhelp.pdf).
- DWD’s public T-logP presentation is a useful counter-example of restraint: black curves, black barbs, small wind-speed strip, no CAPE neon fills on the hobby page description — [DWD](https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html).
- MetPy’s advanced example shows the canonical scientific flourishes (adiabat grid, CAPE/CIN shade, 0°C line, hodograph) without dashboard chrome — [MetPy tutorial](https://unidata.github.io/MetPy/latest/tutorials/upperair_soundings.html).

### Inferences
- **Avoid as cliché/clutter on a dark scientific Noctilucent:**
  - Glassmorphism / frosted cards, purple neon glows, emoji weather stickers, pill-chip metric strips.
  - Circular “CAPE gauge” / radar-style dials for thermodynamic indices.
  - Full SPC-style index walls (SCP, STP, SSP, BRN, multiple SRH flavors) unless the product’s audience is severe-weather analysis.
  - Supercell RM/LM motion markers and 8 kt “slow storm” circles on a North Sea climate sounding site.
  - Multiple competing map overlays (county borders, chase cars, SIGMETs, receivers) on the station map.
  - Rainbow wind ribbons *and* color-mapped barbs *and* a rainbow hodograph all at once — pick one wind encoding.
  - Decorating every isotherm/adiabat at full opacity on a dark background (fiducial grids need low-contrast treatment).
- **Prefer instead:** one accent for positive buoyancy / exceedances, muted prior-sounding ghost, thin fiducials, typographic indices with 2–3 threshold colors, hodograph as a quiet companion panel, optional single trajectory polyline.

### Gaps
- Almost no peer-reviewed or agency UX guidelines specifically for *dark-theme radiosonde dashboards*; avoidance guidance here is inferred by contrasting operational sounding UIs (Wyoming/DWD/SPC/MetPy) with consumer weather dashboard design case studies.
- Color-accessibility of common red-T / green-Td conventions on dark backgrounds was not empirically tested in this research.

---

## Source index (quick)

| Source | URL |
|--------|-----|
| Wyoming Radiosonde Archive | http://www.weather.uwyo.edu/upperair/sounding.shtml |
| Wyoming Upperair hub | http://www.weather.uwyo.edu/upperair/ |
| Wyoming Balloon Trajectories | http://www.weather.uwyo.edu/upperair/balloon_traj.html |
| Wyoming Upper Air Maps | http://www.weather.uwyo.edu/upperair/uamap.shtml |
| NWS Skew-T links | https://www.weather.gov/upperair/SkewTViewing |
| NWS sounding stations | https://www.weather.gov/upperair/sounding |
| NWS/UNR RAOB+hodograph help | https://www.weather.gov/media/unr/soo/RAOBhelp.pdf |
| SPC observed soundings | https://www.spc.noaa.gov/exper/soundings/ |
| SPC hodograph help | https://www.spc.noaa.gov/exper/soundings/help/hodoarea.html |
| rucsoundings help | https://rucsoundings.noaa.gov/help.html |
| READY sounding form | https://www.ready.noaa.gov/ready2-bin/sonde.pl |
| HYSPLIT traj display | https://www.ready.noaa.gov/hysplitusersguide/S230.htm |
| DWD T-logP Europe | https://www.dwd.de/DE/leistungen/hobbymet_hw_europa/hobbyhoehenwettereuropa.html |
| MetPy sounding tutorial | https://unidata.github.io/MetPy/latest/tutorials/upperair_soundings.html |
| MetPy hodograph inset | https://unidata.github.io/MetPy/latest/examples/plots/Hodograph_Inset.html |
| NOAA JetStream CAPE/CIN | https://www.noaa.gov/jetstream/upperair/severe-weather |
| Skew-T primer (Wyoming walkthrough) | https://understandingtheweather.org/a-basic-skew-t-primer/ |
| SondeHub | https://sondehub.org/ |
| ECMWF charts | https://charts.mcp.ecmwf.int/ |
| WeatherFlow hierarchy case study | https://matecodestudio.com/weatherflow.html |
