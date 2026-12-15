# Air Quality and Weather in Polish Cities (2024)

An interactive Streamlit dashboard that shows how air pollution (PM2.5, PM10, NO2)
changed during 2024 in five Polish cities, how the cities compare against the WHO
guidelines, and how pollution relates to the weather.

![Trend tab](docs/screenshots/1_trend.png)

## Project summary

- **Question:** where and when is the air in big Polish cities the worst, and what role
  does the weather play?
- **Data:** hourly air quality and weather for Warsaw, Krakow, Wroclaw, Gdansk and Poznan,
  1 January to 31 December 2024 (43,920 rows).
- **Stack:** Python 3.10+, Streamlit, pandas, Plotly, pytest, Black.

### Key insights (full year, all cities)

| Pollutant | City with most days above WHO 24 h guideline | Share of days |
| --- | --- | --- |
| PM2.5 (15 µg/m³) | Krakow | 58% (214 of 366) |
| PM10 (45 µg/m³) | Krakow | 16% (60 of 366) |
| NO2 (25 µg/m³) | Krakow | 18% (65 of 366) |

1. **Krakow is the most polluted city** for all three pollutants; **Gdansk is the cleanest**
   for particulate matter (PM2.5 above the guideline on 30% of days).
2. **Pollution is seasonal.** Monthly mean PM2.5 in Krakow is 46 µg/m³ in December but only
   about 10 µg/m³ in July. All cities follow the same pattern: high in the heating season
   (October to March), low in summer.
3. **Windy days are cleaner.** Daily PM2.5 is negatively correlated with wind speed
   (Pearson r = -0.37 over the year, -0.72 in winter) and with temperature (r = -0.51).
   The most polluted days are cold and calm. This is a correlation, not a proven cause.

**Recommendations:** check the air quality forecast before outdoor sport on cold, windless
winter days. The winter peaks fit the well-documented role of household heating (coal and
wood stoves) in Polish cities, so this is where city policy can help most; the dataset itself
does not measure emission sources.

## Features

| Requirement | Where |
| --- | --- |
| Interactive elements (6) | Sidebar: city multiselect, date range picker, pollutant dropdown, aggregation radio (daily / weekly / monthly), WHO line checkbox. Relationships tab: weather variable dropdown. |
| Time-series chart | **Trend** tab: line chart per city with optional WHO guideline line (the guideline applies to daily means) |
| Comparison plots | **Comparison** tab: bar chart of days above the WHO guideline, heatmap city x month |
| Distribution / relationship plots | **Relationships** tab: scatter (weather vs pollutant), box plot by season |
| Data story | **Insights** tab: key facts computed for the current selection + recommendations |
| Export | **Data** tab: Download CSV button. Every chart: camera icon in the chart toolbar saves a PNG. |
| Usage metrics | Anonymous events in `logs/usage.log` (see *Ethics and privacy*) |

| Comparison | Relationships |
| --- | --- |
| ![Comparison](docs/screenshots/2_comparison.png) | ![Relationships](docs/screenshots/3_relationships.png) |
| **Insights** | **Data and export** |
| ![Insights](docs/screenshots/4_insights.png) | ![Data](docs/screenshots/5_data.png) |

## Installation and running

Requires Python 3.10 or newer.

```bash
git clone https://github.com/Jonatna/aqdash
cd air-quality-dashboard
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The dashboard opens at <http://localhost:8501>.

The data file is already in the repository. To download it again from the API:

```bash
python -m aqdash.fetch
```

Run the tests and the formatter check:

```bash
pytest
black --check .
```

## Project structure

```
app.py                 Streamlit UI only (layout, widgets, error messages)
aqdash/
  config.py            cities, variables, WHO limits, valid ranges, colours
  fetch.py             downloads raw data from the Open-Meteo API
  pipeline.py          loading, validation, cleaning, filtering, aggregation
  charts.py            Plotly figure builders
  usage_log.py         anonymous usage logging
tests/
  test_pipeline.py     unit tests of the pipeline (15 tests)
  test_integration.py  real data, charts, logging and the Streamlit app (5 tests)
data/raw/              downloaded CSV
docs/screenshots/      images used in this README
```

The UI (`app.py`) only calls functions from `aqdash`; all data logic is plain pandas and is
tested without Streamlit.

## Data source and schema

**Source:** [Open-Meteo](https://open-meteo.com/) free API, no key required.

- Air quality: [Air Quality API](https://open-meteo.com/en/docs/air-quality-api), based on
  the CAMS European air quality model (Copernicus Atmosphere Monitoring Service).
- Weather: [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api),
  ERA5 reanalysis (requested explicitly with `models=era5`).
- Licence: CC BY 4.0, data by Open-Meteo.com, CAMS and ECMWF.
- Downloaded on 12 December 2026 with `python -m aqdash.fetch`.

**File:** `data/raw/air_weather_2024.csv`, one row per city and hour, 8,784 hours
(366 days) per city. Timestamps are stored in UTC; the pipeline converts them to local time
(Europe/Warsaw, including daylight saving time). Pollutant and weather values are hourly
values at `time`; precipitation is the sum for the hour starting at `time`.

| Column | Type | Unit | Description |
| --- | --- | --- | --- |
| `time` | datetime | UTC in the file, local time in the app | start of the hour |
| `city` | text | | Warsaw, Krakow, Wroclaw, Gdansk, Poznan |
| `pm2_5` | float | µg/m³ | particulate matter < 2.5 µm |
| `pm10` | float | µg/m³ | particulate matter < 10 µm |
| `nitrogen_dioxide` | float | µg/m³ | NO2 |
| `temperature_2m` | float | °C | air temperature 2 m above ground |
| `relative_humidity_2m` | float | % | relative humidity 2 m above ground |
| `wind_speed_10m` | float | km/h | wind speed 10 m above ground |
| `precipitation` | float | mm | precipitation during the hour (shifted by one hour at download, because the API reports the preceding hour) |

**Reference values:** WHO global air quality guidelines 2021, 24-hour mean:
PM2.5 15 µg/m³, PM10 45 µg/m³, NO2 25 µg/m³. WHO defines them as the 99th percentile of
daily means in a year (about 3 to 4 days above the value per year are tolerated).

## Data pipeline

`aqdash/pipeline.py`, called once and cached by Streamlit (`st.cache_data`):

1. **Load** the CSV; a clear error is shown if the file is missing.
2. **Validate the schema**: all required columns must exist.
3. **Types**: `time` is parsed as a UTC datetime (unparseable rows are dropped), measurements
   are converted to numbers (text becomes missing).
4. **Cleaning**: values outside physically possible ranges (e.g. negative PM, humidity
   above 100%) are set to missing; duplicated city + hour rows are removed.
5. **Missing values**: gaps of up to 3 hours are filled completely by linear interpolation
   per city; longer gaps stay missing and are ignored by the averages (a period with no
   valid value stays missing). The **Data** tab shows the number of missing values in the
   current selection.
6. **Time zone**: timestamps are converted from UTC to Europe/Warsaw, so days follow the
   local calendar.
7. **Features**: date, month and season (Winter = Dec to Feb, etc.).
8. **Aggregations**: daily / weekly (Monday to Sunday) / monthly means per city, labelled with
   the first day of the period (precipitation is summed; a period cut by the date range
   only averages the selected days); days above the WHO guideline,
   city x month matrix, Pearson correlation.

## Assumptions

- The model value for the city centre coordinates represents the whole city.
- The WHO 24 h guideline is compared with the daily mean of hourly values
  (calendar day in local time). On the weekly and monthly trend chart the line is only a
  visual reference.
- The KPI "City-days above WHO guideline" counts one value per city and day.
- A correlation is only shown when at least 3 daily values (city and day pairs) are selected.

## Known limitations

- **Modelled, not measured data.** CAMS is a model with roughly 10 km resolution, so local
  hot spots (busy streets, single districts) are smoothed out. Values can differ from the
  official GIOŚ monitoring stations.
- One point per city; the data does not show differences inside a city.
- Only one year (2024), so no long-term trend can be concluded.
- Correlation does not mean causation; heating demand and wind are both linked to the season.
- The downloaded 2024 file has no missing values; the missing-value handling is covered by
  unit tests with synthetic data.

## Ethics and privacy

- The dataset contains **no personal data**: only environmental measurements for city
  coordinates.
- Usage logging (`logs/usage.log`, JSON lines) stores only the timestamp, the event name
  (`session_start`, `filters_changed`, `export_csv`) and the selected filter values. No IP
  addresses, user names, cookies or session identifiers are recorded. The log is ignored by Git.
- Streamlit's own usage statistics are turned off in `.streamlit/config.toml`.

## Accessibility

- Dark theme (set in `.streamlit/config.toml`); the accent colour has a contrast of at least
  4.5:1 with white text.
- Colour-blind friendly Okabe-Ito palette; each city has the same colour in every chart.
- The heatmap uses a sequential scale (light yellow to dark red, light means low) with the
  values printed in the cells, so it can be read without colour.
- Every widget has a visible label; every chart has a title, axis titles and units.
- Font size 14 px for chart titles, axes and legends; the WHO line is dashed, not only
  coloured.

## Performance

Data is loaded and cleaned once (about 0.2 s) and cached. Filter changes rerun only
filtering and aggregation on ~44k rows; measured response is about 0.2 s per interaction.

## Future improvements

- Add measured data from the GIOŚ stations and compare it with the model.
- More years to show long-term trends.
- More cities and a map view.
- An air quality index (e.g. European AQI) instead of single pollutants.
- Deploy the app on Streamlit Community Cloud.

## Demo video

See `docs/demo.mp4` (3 to 5 minutes).
