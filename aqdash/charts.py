"""Plotly figure builders. Each function takes prepared data and returns a figure."""

import calendar

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from aqdash.config import CITY_COLORS, POLLUTANTS, SEASON_ORDER, WEATHER, WHO_DAILY_LIMITS

UNIT = "µg/m³"
FONT_SIZE = 14


def _label(pollutant: str) -> str:
    """Axis label with unit, e.g. "PM2.5 (µg/m³)"."""
    return f"{POLLUTANTS[pollutant]} ({UNIT})"


def _style(fig: go.Figure) -> go.Figure:
    """Shared layout: readable font, legend below the plot, small margins."""
    fig.update_layout(
        font_size=FONT_SIZE,
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        legend={"orientation": "h", "y": -0.18, "yanchor": "top", "x": 0},
        legend_title_text="",
    )
    return fig


def time_series_chart(df: pd.DataFrame, pollutant: str, period: str, show_limit: bool) -> go.Figure:
    """Line chart of a pollutant over time, one line per city.

    Markers are shown when there are few points, so a single period is still visible.
    """
    few_points = df.groupby("city").size().max() <= 31
    fig = px.line(
        df,
        markers=few_points,
        x="time",
        y=pollutant,
        color="city",
        color_discrete_map=CITY_COLORS,
        labels={"time": "Date", pollutant: _label(pollutant), "city": "City"},
        title=f"{period} mean {POLLUTANTS[pollutant]} over time",
    )
    if show_limit:
        fig.add_hline(
            y=WHO_DAILY_LIMITS[pollutant],
            line_dash="dash",
            line_color="#C8CCD2",
            annotation_text="WHO 24 h guideline (applies to daily means)",
            annotation_position="top left",
            annotation_bgcolor="rgba(14, 17, 23, 0.85)",
        )
    return _style(fig)


def exceedance_bar_chart(exceedance: pd.DataFrame, pollutant: str) -> go.Figure:
    """Bar chart: number of days above the WHO guideline per city."""
    fig = px.bar(
        exceedance,
        x="city",
        y="days",
        color="city",
        color_discrete_map=CITY_COLORS,
        text="days",
        hover_data={"share_pct": True, "total_days": True, "city": False},
        labels={
            "city": "City",
            "days": "Days above guideline",
            "share_pct": "Share of days (%)",
            "total_days": "Days with data",
        },
        title=f"Days with daily {POLLUTANTS[pollutant]} above WHO guideline "
        f"({WHO_DAILY_LIMITS[pollutant]:g} {UNIT})",
    )
    fig.update_layout(showlegend=False)
    return _style(fig)


def monthly_heatmap(matrix: pd.DataFrame, pollutant: str) -> go.Figure:
    """Heatmap of mean concentration, cities x months."""
    month_names = [calendar.month_abbr[m] for m in matrix.columns]
    fig = px.imshow(
        matrix.round(1),
        x=month_names,
        y=matrix.index,
        color_continuous_scale="YlOrRd",
        text_auto=True,
        aspect="auto",
        labels={"x": "Month", "y": "City", "color": UNIT},
        title=f"Monthly mean {POLLUTANTS[pollutant]} by city",
    )
    return _style(fig)


def weather_scatter(df: pd.DataFrame, pollutant: str, weather_var: str) -> go.Figure:
    """Scatter plot of a weather variable against a pollutant (daily values)."""
    fig = px.scatter(
        df,
        x=weather_var,
        y=pollutant,
        color="city",
        color_discrete_map=CITY_COLORS,
        opacity=0.6,
        labels={weather_var: WEATHER[weather_var], pollutant: _label(pollutant)},
        title=f"Daily {POLLUTANTS[pollutant]} vs {WEATHER[weather_var].split(' (')[0].lower()}",
    )
    return _style(fig)


def season_box_plot(df: pd.DataFrame, pollutant: str) -> go.Figure:
    """Box plot showing the distribution of daily values per season and city."""
    fig = px.box(
        df,
        x="season",
        y=pollutant,
        color="city",
        color_discrete_map=CITY_COLORS,
        category_orders={"season": SEASON_ORDER},
        labels={"season": "Season", pollutant: _label(pollutant)},
        title=f"Distribution of daily {POLLUTANTS[pollutant]} by season",
    )
    return _style(fig)
