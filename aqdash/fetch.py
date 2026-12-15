"""Download hourly air quality and weather data from Open-Meteo.

Run once to (re)create the raw CSV that the dashboard reads:

    python -m aqdash.fetch

The CSV stores timestamps in UTC (``...Z``). Every value refers to the hour that
starts at ``time``; the pipeline converts the timestamps to local time.
"""

import logging

import pandas as pd
import requests

from aqdash.config import (
    CITIES,
    END_DATE,
    LOCAL_TZ,
    POLLUTANTS,
    RAW_DATA_PATH,
    START_DATE,
    WEATHER,
    WEATHER_MODEL,
)

AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"

logger = logging.getLogger(__name__)

PERIOD_START_UTC = pd.Timestamp(START_DATE, tz=LOCAL_TZ).tz_convert("UTC")
PERIOD_END_UTC = (pd.Timestamp(END_DATE, tz=LOCAL_TZ) + pd.DateOffset(days=1)).tz_convert("UTC")


def fetch_hourly(
    url: str, lat: float, lon: float, variables: list[str], extra: dict | None = None
) -> pd.DataFrame:
    """Fetch hourly variables (UTC timestamps) for one location as a DataFrame."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": (PERIOD_START_UTC - pd.DateOffset(days=1)).strftime("%Y-%m-%d"),
        "end_date": (PERIOD_END_UTC + pd.DateOffset(days=1)).strftime("%Y-%m-%d"),
        "hourly": ",".join(variables),
        "timezone": "GMT",
        **(extra or {}),
    }
    response = requests.get(url, params=params, timeout=60)
    response.raise_for_status()
    data = pd.DataFrame(response.json()["hourly"])
    data["time"] = pd.to_datetime(data["time"], utc=True)
    return data


def fetch_city(city: str, lat: float, lon: float) -> pd.DataFrame:
    """Fetch and join air quality and weather data for one city."""
    air = fetch_hourly(AIR_URL, lat, lon, list(POLLUTANTS))
    weather = fetch_hourly(WEATHER_URL, lat, lon, list(WEATHER), {"models": WEATHER_MODEL})

    precipitation = weather[["time", "precipitation"]].copy()
    precipitation["time"] = precipitation["time"] - pd.offsets.Hour(1)
    weather = weather.drop(columns="precipitation").merge(precipitation, on="time", how="left")

    merged = air.merge(weather, on="time", how="outer").sort_values("time")

    in_period = (merged["time"] >= PERIOD_START_UTC) & (merged["time"] < PERIOD_END_UTC)
    merged = merged.loc[in_period].copy()
    merged["time"] = merged["time"].dt.strftime("%Y-%m-%dT%H:%MZ")
    merged.insert(1, "city", city)
    return merged


def main() -> None:
    """Download data for all configured cities and save one combined CSV."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    frames = []
    for city, (lat, lon) in CITIES.items():
        logger.info("Downloading %s", city)
        frames.append(fetch_city(city, lat, lon))
    data = pd.concat(frames, ignore_index=True)
    RAW_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(RAW_DATA_PATH, index=False)
    logger.info("Saved %d rows to %s", len(data), RAW_DATA_PATH)


if __name__ == "__main__":
    main()
