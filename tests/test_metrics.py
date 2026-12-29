import pandas as pd
import pytest

from dashboard import metrics
from tests.helpers import orders


def frame():
    return orders([
        {"Order ID": "A", "Order Date": "2016-03-01", "Sales": 200.0, "Profit": 50.0, "Discount": 0.0},
        {"Order ID": "A", "Order Date": "2016-03-01", "Sales": 100.0, "Profit": -20.0, "Discount": 0.4},
        {"Order ID": "B", "Order Date": "2017-03-05", "Sales": 300.0, "Profit": 60.0, "Discount": 0.2},
        {"Order ID": "C", "Order Date": "2017-05-20", "Sales": 100.0, "Profit": 20.0, "Discount": 0.0},
    ])


def test_kpis_by_hand():
    k = metrics.kpis(frame())
    assert k["sales"] == 700 and k["profit"] == 110
    assert k["margin"] == pytest.approx(110 / 700)
    assert k["orders"] == 3
    assert k["avg_discount"] == pytest.approx(0.15)


def test_kpis_of_empty_frame_have_no_ratios():
    k = metrics.kpis(frame().iloc[0:0])
    assert k["sales"] == 0 and k["margin"] is None and k["avg_discount"] is None


def test_year_on_year_change():
    df = frame()
    cmp = metrics.compare_to_last_year(df, pd.Timestamp("2017-01-01"), pd.Timestamp("2017-12-31"),
                                       df["Order Date"].min())
    assert cmp.previous is None  # 2016-01-01 is before the data starts (2016-03-01)
    cmp = metrics.compare_to_last_year(df, pd.Timestamp("2017-03-01"), pd.Timestamp("2017-12-31"),
                                       pd.Timestamp("2016-01-01"))
    assert cmp.previous["sales"] == 300 and cmp.current["sales"] == 400
    assert cmp.change("sales") == pytest.approx(1 / 3)
    assert cmp.change("margin") == pytest.approx(80 / 400 - 30 / 300)


def test_monthly_fills_empty_months_with_zero():
    m = metrics.monthly(frame())
    assert len(m) == 15 and m.loc["2016-04-01", "sales"] == 0
    assert m.loc["2016-03-01", "orders"] == 1 and m["sales"].sum() == 700


def test_group_totals_top_n_and_loss_share():
    df = frame().assign(**{"Sub-Category": ["Chairs", "Tables", "Chairs", "Tables"]})
    table = metrics.group_totals(df, "Sub-Category")
    assert table.iloc[0]["Sub-Category"] == "Tables" and table.iloc[0]["profit"] == 0
    assert metrics.top_n(df, "Sub-Category", 1).iloc[0]["sales"] == 500
    assert metrics.loss_share(df) == pytest.approx(100 / 700)
