from typing import Any

import pandas as pd
import streamlit as st

from aqdash import charts
from aqdash.config import CITIES, POLLUTANTS, RAW_DATA_PATH, WEATHER, WHO_DAILY_LIMITS
from aqdash.pipeline import (
    AGGREGATIONS,
    add_features,
    aggregate,
    correlation,
    daily_means,
    exceedance_days,
    filter_data,
    load_clean_data,
    missing_summary,
    monthly_matrix,
    summary_stats,
)
from aqdash.usage_log import log_event

PLOT_CONFIG = {"toImageButtonOptions": {"format": "png", "scale": 2}, "displaylogo": False}

st.set_page_config(page_title="Air Quality", page_icon="🌫️", layout="wide")


@st.cache_data(show_spinner="Loading data...")
def get_data() -> pd.DataFrame:
    """Load and clean the dataset once per server process."""
    return load_clean_data(RAW_DATA_PATH)


def sidebar_filters(df: pd.DataFrame) -> dict[str, Any]:
    """Render the sidebar controls and return the selected values."""
    st.sidebar.header("Filters")
    cities = st.sidebar.multiselect(
        "Cities", options=list(CITIES), default=list(CITIES), help="Select one or more cities."
    )
    min_date, max_date = df["time"].min().date(), df["time"].max().date()
    dates = st.sidebar.date_input(
        "Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date
    )
    pollutant = st.sidebar.selectbox(
        "Pollutant", options=list(POLLUTANTS), format_func=POLLUTANTS.get
    )
    period = st.sidebar.radio("Aggregation", options=list(AGGREGATIONS), index=1, horizontal=True)
    show_limit = st.sidebar.checkbox("Show WHO guideline on trend chart", value=True)
    st.sidebar.caption("WHO 2021 guidelines (24 h mean): PM2.5 15, PM10 45, NO2 25 µg/m³.")
    return {
        "cities": cities,
        "dates": dates,
        "pollutant": pollutant,
        "period": period,
        "show_limit": show_limit,
    }


def log_filter_changes(filters: dict[str, Any]) -> None:
    """Log a session start and every change of the filter set (no personal data)."""
    if "session_logged" not in st.session_state:
        st.session_state.session_logged = True
        log_event("session_start")
    snapshot = repr(filters)
    if st.session_state.get("last_filters") != snapshot:
        st.session_state.last_filters = snapshot
        log_event("filters_changed", filters)


def kpi_row(daily: pd.DataFrame, hourly: pd.DataFrame, pollutant: str) -> None:
    """Headline metrics for the current selection."""
    stats = summary_stats(hourly, pollutant)
    limit = WHO_DAILY_LIMITS[pollutant]
    valid = daily[pollutant].dropna()
    share = (valid > limit).mean() * 100
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(f"Mean {POLLUTANTS[pollutant]}", f"{stats['mean']:.1f} µg/m³")
    col2.metric("Highest hourly value", f"{stats['max']:.1f} µg/m³")
    col3.metric(
        "City-days above WHO guideline",
        f"{share:.0f}%",
        help="Share of daily means (one per city and day) above the WHO 24 h guideline.",
    )
    col4.metric("Most polluted city", stats["worst_city"])


def _fmt_corr(value: float | None) -> str:
    """Format a correlation coefficient, or explain why it is missing."""
    return "n/a (needs at least 3 daily values that vary)" if value is None else f"{value:.2f}"


def insights_tab(hourly: pd.DataFrame, daily: pd.DataFrame, pollutant: str) -> None:
    """Short data story computed from the current selection."""
    name = POLLUTANTS[pollutant]
    stats = summary_stats(hourly, pollutant)
    exceed = exceedance_days(hourly, pollutant)
    wind_corr = _fmt_corr(correlation(daily, pollutant, "wind_speed_10m"))
    temp_corr = _fmt_corr(correlation(daily, pollutant, "temperature_2m"))

    most_days = int(exceed["days"].max())
    if most_days == 0:
        exceed_text = "No city has a day above the WHO guideline in this selection."
    else:
        leaders = exceed.loc[exceed["days"] == most_days]
        leader_text = ", ".join(
            f"**{row.city}** ({most_days} of {row.total_days} day{'s' if row.total_days != 1 else ''})"
            for row in leaders.itertuples()
        )
        exceed_text = f"Most days above the WHO guideline: {leader_text}."
    month_text = (
        f"The most polluted month in the selection is **{stats['worst_month']}**."
        if stats["worst_month"]
        else "Select a range of several months to compare months."
    )

    st.subheader("Key insights")
    st.markdown(
        f"""
- Highest mean {name}: **{stats['worst_city']}**. {exceed_text}
- {month_text} Over the full year 2024, concentrations are highest in the heating season
  (October to March) and lowest in summer.
- Correlation (Pearson r) of daily {name} with **wind speed: {wind_corr}** and with
  **temperature: {temp_corr}**. A negative value means higher concentrations on calmer or
  colder days. Correlation does not prove cause and effect.
"""
    )
    st.subheader("Recommendations")
    st.markdown(
        """
- Check air quality forecasts before outdoor activity on cold, windless winter days.
- The winter peaks fit the well-documented role of household heating (coal and wood
  stoves) in Polish cities; this dataset does not measure emission sources directly.
- Treat the values as indicative: the data is modelled (CAMS), not measured at a station.
"""
    )


def data_tab(hourly: pd.DataFrame, aggregated: pd.DataFrame, period: str) -> None:
    """Data quality summary, the aggregated table and CSV export."""
    st.subheader("Data quality (hourly rows in selection)")
    st.dataframe(missing_summary(hourly), width="content")
    st.subheader(f"{period} aggregated data")
    table = aggregated.assign(time=aggregated["time"].dt.tz_localize(None))
    st.dataframe(
        table.round(2),
        hide_index=True,
        column_config={"time": st.column_config.DateColumn("period start")},
    )
    st.download_button(
        "Download CSV",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name=f"air_quality_{period.lower()}.csv",
        mime="text/csv",
        on_click=log_event,
        args=("export_csv", {"period": period, "rows": len(aggregated)}),
    )


def main() -> None:
    """Build the page."""
    st.title("Air Quality and Weather in Polish Cities (2024)")
    st.caption(
        "Hourly data from Open-Meteo (CAMS air quality model, ERA5 weather reanalysis) "
        "for five Polish cities. Use the filters in the sidebar."
    )

    try:
        df = get_data()
    except (FileNotFoundError, ValueError) as err:
        st.error(f"Could not load data: {err}")
        st.stop()

    filters = sidebar_filters(df)
    log_filter_changes(filters)

    if not filters["cities"]:
        st.warning("Select at least one city in the sidebar.")
        st.stop()
    if not isinstance(filters["dates"], tuple) or len(filters["dates"]) != 2:
        st.info("Pick an end date to complete the date range.")
        st.stop()

    start, end = filters["dates"]
    try:
        hourly = filter_data(df, filters["cities"], start, end)
    except ValueError as err:
        st.error(str(err))
        st.stop()
    pollutant = filters["pollutant"]
    if hourly.empty or hourly[pollutant].isna().all():
        st.warning("No data for this selection. Try a wider date range.")
        st.stop()

    period = filters["period"]
    daily = add_features(daily_means(hourly))
    aggregated = aggregate(hourly, AGGREGATIONS[period])

    kpi_row(daily, hourly, pollutant)

    trend, compare, relation, insights, data = st.tabs(
        ["Trend", "Comparison", "Relationships", "Insights", "Data"]
    )
    with trend:
        st.plotly_chart(
            charts.time_series_chart(aggregated, pollutant, period, filters["show_limit"]),
            config=PLOT_CONFIG,
        )
        st.caption("Tip: use the camera icon in the chart toolbar to save any chart as PNG.")
    with compare:
        left, right = st.columns(2)
        left.plotly_chart(
            charts.exceedance_bar_chart(exceedance_days(hourly, pollutant), pollutant),
            config=PLOT_CONFIG,
        )
        right.plotly_chart(
            charts.monthly_heatmap(monthly_matrix(hourly, pollutant), pollutant),
            config=PLOT_CONFIG,
        )
    with relation:
        weather_var = st.selectbox(
            "Weather variable", options=list(WEATHER), format_func=WEATHER.get, index=2
        )
        left, right = st.columns(2)
        left.plotly_chart(
            charts.weather_scatter(daily, pollutant, weather_var),
            config=PLOT_CONFIG,
        )
        right.plotly_chart(
            charts.season_box_plot(daily, pollutant),
            config=PLOT_CONFIG,
        )
    with insights:
        insights_tab(hourly, daily, pollutant)
    with data:
        data_tab(hourly, aggregated, period)


if __name__ == "__main__":
    main()
