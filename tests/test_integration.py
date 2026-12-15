"""Integration tests: real data file, charts, usage log and the Streamlit app."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aqdash import charts, config
from aqdash.config import CITIES, RAW_DATA_PATH
from aqdash.pipeline import exceedance_days, load_clean_data, monthly_matrix
from aqdash.usage_log import log_event

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


@pytest.fixture(autouse=True)
def temp_usage_log(tmp_path, monkeypatch):
    """Keep test runs out of the real usage log."""
    monkeypatch.setattr(config, "LOG_PATH", tmp_path / "usage.log")


@pytest.fixture(scope="module")
def data():
    return load_clean_data(RAW_DATA_PATH)


def test_real_dataset_is_complete(data):
    assert set(data["city"]) == set(CITIES)
    assert data["time"].dt.year.unique().tolist() == [2024]
    assert data.groupby("city").size().eq(366 * 24).all()
    assert not data.duplicated(["city", "time"]).any()


def test_charts_build_from_real_data(data):
    figures = [
        charts.exceedance_bar_chart(exceedance_days(data, "pm10"), "pm10"),
        charts.monthly_heatmap(monthly_matrix(data, "pm10"), "pm10"),
        charts.season_box_plot(data, "pm10"),
    ]
    for fig in figures:
        assert len(fig.data) > 0
        assert fig.layout.title.text


def test_usage_log_writes_json_lines(tmp_path):
    log_file = tmp_path / "usage.log"
    log_event("filters_changed", {"pollutant": "pm10"}, path=log_file)
    record = json.loads(log_file.read_text(encoding="utf-8").strip())
    assert record["event"] == "filters_changed"
    assert record["pollutant"] == "pm10"


def test_app_runs_without_errors():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception
    assert len(app.tabs) == 5


def test_app_warns_when_no_city_selected():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    app.multiselect[0].set_value([]).run()
    assert not app.exception
    assert "at least one city" in app.warning[0].value
