import pytest
from streamlit.testing.v1 import AppTest

from tests.helpers import FIXTURE, ROOT

APP = str(ROOT / "app.py")


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("SUPERSTORE_DATA", str(FIXTURE))
    return AppTest.from_file(APP, default_timeout=120).run()


def kpi_values(at):
    return [m.value for m in at.metric[:5]]


def test_app_starts_without_exception(app):
    assert not app.exception
    assert [m.label for m in app.metric[:5]] == ["Total sales", "Total profit", "Profit margin",
                                                 "Orders", "Average discount"]
    assert len(app.tabs) == 5


def test_filters_change_kpis(app):
    before = kpi_values(app)
    app.sidebar.multiselect[0].set_value(["West"]).run()
    assert not app.exception
    after = kpi_values(app)
    assert after != before

    app.sidebar.multiselect[2].set_value(["Technology"]).run()
    assert kpi_values(app) != after


def test_full_date_range_has_no_year_on_year_delta(app):
    assert app.metric[0].delta  # default window (latest year) has a comparison
    start = app.sidebar.date_input[0].min
    end = app.sidebar.date_input[0].max
    app.sidebar.date_input[0].set_value((start, end)).run()
    assert not app.exception and not app.metric[0].delta


def test_empty_selection_warns(app):
    app.sidebar.multiselect[1].set_value([]).run()
    assert not app.exception
    assert any("No orders" in w.value for w in app.warning)


def test_missing_data_file_shows_instructions(monkeypatch, tmp_path):
    monkeypatch.setenv("SUPERSTORE_DATA", str(tmp_path / "absent.csv"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "python -m dashboard download" in at.error[0].value
    assert at.button[0].label == "Download the dataset now"
