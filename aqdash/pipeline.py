"""Data pipeline: loading, validation, cleaning, filtering and aggregation.

Everything here is plain pandas and has no Streamlit dependency, so it can be
tested on its own.
"""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from aqdash.config import (
    LOCAL_TZ,
    NUMERIC_COLUMNS,
    REQUIRED_COLUMNS,
    SEASON_ORDER,
    SEASONS,
    VALID_RANGES,
    WHO_DAILY_LIMITS,
)

MAX_INTERPOLATION_GAP = 3

AGGREGATIONS: dict[str, str] = {"Daily": "D", "Weekly": "W-MON", "Monthly": "MS"}


def load_raw(path: Path) -> pd.DataFrame:
    """Read the raw CSV file.

    Raises:
        FileNotFoundError: if the file does not exist (with a hint how to create it).
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Data file not found: {path}. Run `python -m aqdash.fetch` to download it."
        )
    return pd.read_csv(path)


def validate_schema(df: pd.DataFrame) -> None:
    """Check that all required columns are present.

    Raises:
        ValueError: listing the missing columns.
    """
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy of the raw data.

    Steps:
        1. validate the schema,
        2. parse UTC timestamps and drop rows where parsing fails,
        3. convert measurements to numbers (invalid text becomes NaN),
        4. mark physically impossible values as missing,
        5. drop duplicated (city, time) rows,
        6. fill gaps of at most 3 hours by interpolation (longer gaps stay missing),
        7. convert timestamps to local time (Europe/Warsaw).

    Assumes one row per city and hour, as produced by ``aqdash.fetch``.
    """
    validate_schema(df)
    out = df[REQUIRED_COLUMNS].copy()

    out["time"] = pd.to_datetime(out["time"], format="ISO8601", utc=True, errors="coerce")
    out = out.dropna(subset=["time", "city"])
    out["city"] = out["city"].astype(str).str.strip()

    for col in NUMERIC_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")
        low, high = VALID_RANGES[col]
        out.loc[(out[col] < low) | (out[col] > high), col] = float("nan")

    out = out.drop_duplicates(subset=["city", "time"], keep="first")
    out = out.sort_values(["city", "time"]).reset_index(drop=True)

    out[NUMERIC_COLUMNS] = out.groupby("city")[NUMERIC_COLUMNS].transform(fill_short_gaps)
    out["time"] = out["time"].dt.tz_convert(LOCAL_TZ)
    return out


def fill_short_gaps(series: pd.Series, max_gap: int = MAX_INTERPOLATION_GAP) -> pd.Series:
    """Linearly interpolate runs of at most ``max_gap`` missing values.

    Longer runs, and gaps at the start or end of the series, are left missing.
    """
    missing = series.isna()
    run_id = (~missing).cumsum()
    run_length = missing.groupby(run_id).transform("sum")
    filled = series.interpolate(limit_area="inside")
    return filled.where(~missing | (run_length <= max_gap))


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add calendar columns used by the charts (date, month, season)."""
    out = df.copy()
    out["date"] = out["time"].dt.normalize()
    out["month"] = out["time"].dt.month
    out["season"] = pd.Categorical(out["month"].map(SEASONS), categories=SEASON_ORDER, ordered=True)
    return out


def load_clean_data(path: Path) -> pd.DataFrame:
    """Full pipeline: load, clean and add features."""
    return add_features(clean(load_raw(path)))


def missing_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Count and percentage of missing values per numeric column."""
    counts = df[NUMERIC_COLUMNS].isna().sum()
    return pd.DataFrame(
        {"missing": counts, "missing_pct": (counts / max(len(df), 1) * 100).round(2)}
    )


def filter_data(df: pd.DataFrame, cities: list[str], start: date, end: date) -> pd.DataFrame:
    """Keep rows for the selected cities and the inclusive date range.

    Raises:
        ValueError: if the start date is after the end date.
    """
    if start > end:
        raise ValueError("Start date must not be after end date.")
    tz = df["time"].dt.tz
    first = pd.Timestamp(start).tz_localize(tz)
    after_last = pd.Timestamp(end + timedelta(days=1)).tz_localize(tz)
    mask = df["city"].isin(cities) & (df["time"] >= first) & (df["time"] < after_last)
    return df.loc[mask]


def aggregate(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Resample hourly data per city.

    Precipitation is summed, all other variables are averaged. Missing hours are
    ignored; a period without any valid value stays missing (not 0).

    Args:
        df: hourly data with ``time`` and ``city`` columns.
        freq: pandas offset alias, e.g. ``"D"``, ``"W-MON"`` or ``"MS"``. Periods are
            labelled with their first day.
    """
    period = pd.Grouper(key="time", freq=freq, closed="left", label="left")
    grouped = df.groupby(["city", period])
    means = grouped[[col for col in NUMERIC_COLUMNS if col != "precipitation"]].mean()
    precipitation = grouped["precipitation"].sum(min_count=1)
    return means.join(precipitation)[NUMERIC_COLUMNS].reset_index()


def daily_means(df: pd.DataFrame) -> pd.DataFrame:
    """Daily averages per city (used for WHO comparisons)."""
    return aggregate(df, "D")


def exceedance_days(df: pd.DataFrame, pollutant: str) -> pd.DataFrame:
    """Number of days per city where the daily mean exceeds the WHO guideline."""
    limit = WHO_DAILY_LIMITS[pollutant]
    daily = daily_means(df)
    daily["exceeded"] = daily[pollutant] > limit
    result = (
        daily.groupby("city")
        .agg(days=("exceeded", "sum"), total_days=(pollutant, "count"))
        .reset_index()
    )
    result["share_pct"] = (result["days"] / result["total_days"] * 100).round(1)
    return result.sort_values("days", ascending=False).reset_index(drop=True)


def monthly_matrix(df: pd.DataFrame, pollutant: str) -> pd.DataFrame:
    """City x month table of mean pollutant concentration (for a heatmap)."""
    return df.pivot_table(index="city", columns="month", values=pollutant, aggfunc="mean")


def summary_stats(df: pd.DataFrame, pollutant: str) -> dict[str, float | str | None]:
    """Headline numbers for the KPI row and the insights tab."""
    if df.empty or df[pollutant].isna().all():
        return {"mean": None, "max": None, "worst_city": None, "worst_month": None}
    city_means = df.groupby("city")[pollutant].mean()
    month_means = df.groupby(df["time"].dt.month_name())[pollutant].mean().dropna()
    return {
        "mean": float(df[pollutant].mean()),
        "max": float(df[pollutant].max()),
        "worst_city": str(city_means.idxmax()),
        "worst_month": str(month_means.idxmax()) if len(month_means) > 1 else None,
    }


def correlation(df: pd.DataFrame, x: str, y: str, min_points: int = 3) -> float | None:
    """Pearson correlation of two columns, or None if there are too few valid pairs.

    Each row is one observation (here: one city on one day).
    """
    pairs = df[[x, y]].dropna()
    if len(pairs) < min_points or pairs[x].nunique() < 2 or pairs[y].nunique() < 2:
        return None
    return float(pairs[x].corr(pairs[y]))
