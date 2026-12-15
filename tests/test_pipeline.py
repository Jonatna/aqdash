"""Unit tests for the data pipeline."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from aqdash.config import NUMERIC_COLUMNS
from aqdash.pipeline import (
    add_features,
    aggregate,
    clean,
    correlation,
    exceedance_days,
    filter_data,
    load_raw,
    missing_summary,
    validate_schema,
)


def make_raw(hours: int = 48, city: str = "Krakow") -> pd.DataFrame:
    """Small synthetic raw dataset in the same format as the downloaded CSV.

    Timestamps are UTC; 2023-12-31 23:00 UTC is midnight on 1 January in Warsaw.
    """
    times = pd.date_range("2023-12-31 23:00", periods=hours, freq="h")
    data = {"time": times.strftime("%Y-%m-%dT%H:%MZ"), "city": city}
    for col in NUMERIC_COLUMNS:
        data[col] = 10.0
    return pd.DataFrame(data)


def test_load_raw_missing_file_gives_helpful_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="aqdash.fetch"):
        load_raw(tmp_path / "does_not_exist.csv")


def test_validate_schema_reports_missing_columns():
    df = make_raw().drop(columns=["pm10", "city"])
    with pytest.raises(ValueError, match="pm10"):
        validate_schema(df)


def test_clean_converts_types_and_drops_bad_rows():
    df = make_raw(hours=4)
    df.loc[0, "time"] = "not a date"
    df["pm2_5"] = df["pm2_5"].astype(object)
    df.loc[1, "pm2_5"] = "abc"  # text in a numeric column
    df = pd.concat([df, df.iloc[[2]]])  # duplicated row

    result = clean(df)

    assert pd.api.types.is_datetime64_any_dtype(result["time"])
    assert pd.api.types.is_float_dtype(result["pm2_5"])
    assert len(result) == 3  # invalid timestamp and duplicate removed
    assert not result.duplicated(["city", "time"]).any()


def test_clean_marks_impossible_values_and_interpolates_short_gaps():
    df = make_raw(hours=10)
    df["pm2_5"] = np.arange(10, dtype=float)
    df.loc[3, "pm2_5"] = -5.0  # impossible -> missing -> interpolated
    df.loc[5, "relative_humidity_2m"] = 150.0  # impossible -> missing -> interpolated

    result = clean(df)

    assert result.loc[3, "pm2_5"] == pytest.approx(3.0)
    assert result.loc[5, "relative_humidity_2m"] == pytest.approx(10.0)


def test_clean_keeps_long_gaps_missing():
    df = make_raw(hours=12)
    df.loc[2:8, "pm10"] = np.nan  # 7 missing hours, longer than the 3 h limit

    result = clean(df)

    assert result["pm10"].isna().sum() == 7
    assert missing_summary(result).loc["pm10", "missing"] == result["pm10"].isna().sum()


def test_clean_fills_three_hour_gap_completely():
    df = make_raw(hours=8)
    df["pm10"] = np.arange(8, dtype=float)
    df.loc[2:4, "pm10"] = np.nan  # exactly 3 missing hours

    result = clean(df)

    assert result["pm10"].tolist() == pytest.approx([0, 1, 2, 3, 4, 5, 6, 7])


def test_clean_converts_utc_to_local_time():
    df = make_raw(hours=1)
    df.loc[0, "time"] = "2024-07-01T22:00Z"  # summer time: UTC+2

    result = clean(df)

    assert result.loc[0, "time"] == pd.Timestamp("2024-07-02 00:00", tz="Europe/Warsaw")


def test_aggregate_weekly_labels_monday_start():
    df = clean(make_raw(hours=24 * 14))  # 1 to 14 January 2024, Monday to Sunday

    weekly = aggregate(df, "W-MON")

    assert weekly["time"].dt.strftime("%Y-%m-%d").tolist() == ["2024-01-01", "2024-01-08"]


def test_filter_data_by_city_and_inclusive_dates():
    df = add_features(clean(pd.concat([make_raw(72, "Krakow"), make_raw(72, "Gdansk")])))

    result = filter_data(df, ["Krakow"], date(2024, 1, 2), date(2024, 1, 2))

    assert set(result["city"]) == {"Krakow"}
    assert len(result) == 24  # one full day of hourly rows


def test_filter_data_rejects_reversed_range():
    df = clean(make_raw())
    with pytest.raises(ValueError, match="Start date"):
        filter_data(df, ["Krakow"], date(2024, 2, 1), date(2024, 1, 1))


def test_aggregate_daily_means_and_precipitation_sum():
    df = make_raw(hours=48)
    df["precipitation"] = 0.5
    df.loc[:23, "pm2_5"] = 20.0
    df.loc[24:, "pm2_5"] = 40.0

    daily = aggregate(clean(df), "D")

    assert len(daily) == 2
    assert daily["pm2_5"].tolist() == [20.0, 40.0]
    assert daily["precipitation"].tolist() == [12.0, 12.0]


def test_exceedance_days_counts_days_above_who_limit():
    df = make_raw(hours=72)
    df.loc[:23, "pm2_5"] = 30.0  # day 1 above the 15 µg/m³ guideline
    df.loc[24:, "pm2_5"] = 5.0

    result = exceedance_days(clean(df), "pm2_5")

    row = result.iloc[0]
    assert row["days"] == 1
    assert row["total_days"] == 3
    assert row["share_pct"] == pytest.approx(33.3)


def test_add_features_assigns_seasons():
    df = pd.DataFrame({"time": pd.to_datetime(["2024-01-15", "2024-07-15", "2024-10-15"])})
    result = add_features(df)
    assert result["season"].tolist() == ["Winter", "Summer", "Autumn"]


def test_correlation_needs_enough_points():
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0], "b": [2.0, 4.0, 6.0, 8.0]})
    assert correlation(df, "a", "b") == pytest.approx(1.0)
    assert correlation(df.head(2), "a", "b") is None


def test_aggregate_keeps_period_without_precipitation_missing():
    df = make_raw(hours=48)
    df.loc[24:, "precipitation"] = np.nan  # no precipitation data on day 2

    daily = aggregate(clean(df), "D")

    assert daily["precipitation"].iloc[0] == pytest.approx(240.0)
    assert np.isnan(daily["precipitation"].iloc[1])
