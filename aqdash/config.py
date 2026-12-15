"""Static configuration: cities, variables and reference thresholds."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "air_weather_2024.csv"
LOG_PATH = PROJECT_ROOT / "logs" / "usage.log"

START_DATE = "2024-01-01"
END_DATE = "2024-12-31"
LOCAL_TZ = "Europe/Warsaw"

WEATHER_MODEL = "era5"

CITIES: dict[str, tuple[float, float]] = {
    "Warsaw": (52.2297, 21.0122),
    "Krakow": (50.0647, 19.9450),
    "Wroclaw": (51.1079, 17.0385),
    "Gdansk": (54.3520, 18.6466),
    "Poznan": (52.4064, 16.9252),
}

POLLUTANTS: dict[str, str] = {
    "pm2_5": "PM2.5",
    "pm10": "PM10",
    "nitrogen_dioxide": "NO2",
}

WEATHER: dict[str, str] = {
    "temperature_2m": "Temperature (°C)",
    "relative_humidity_2m": "Relative humidity (%)",
    "wind_speed_10m": "Wind speed (km/h)",
    "precipitation": "Precipitation (mm)",
}

WHO_DAILY_LIMITS: dict[str, float] = {
    "pm2_5": 15.0,
    "pm10": 45.0,
    "nitrogen_dioxide": 25.0,
}

NUMERIC_COLUMNS: list[str] = list(POLLUTANTS) + list(WEATHER)
REQUIRED_COLUMNS: list[str] = ["time", "city", *NUMERIC_COLUMNS]

VALID_RANGES: dict[str, tuple[float, float]] = {
    "pm2_5": (0, 1000),
    "pm10": (0, 1000),
    "nitrogen_dioxide": (0, 1000),
    "temperature_2m": (-50, 50),
    "relative_humidity_2m": (0, 100),
    "wind_speed_10m": (0, 250),
    "precipitation": (0, 200),
}

SEASONS: dict[int, str] = {
    12: "Winter",
    1: "Winter",
    2: "Winter",
    3: "Spring",
    4: "Spring",
    5: "Spring",
    6: "Summer",
    7: "Summer",
    8: "Summer",
    9: "Autumn",
    10: "Autumn",
    11: "Autumn",
}
SEASON_ORDER: list[str] = ["Winter", "Spring", "Summer", "Autumn"]

CITY_COLORS: dict[str, str] = {
    "Warsaw": "#0072B2",
    "Krakow": "#D55E00",
    "Wroclaw": "#009E73",
    "Gdansk": "#CC79A7",
    "Poznan": "#E69F00",
}
