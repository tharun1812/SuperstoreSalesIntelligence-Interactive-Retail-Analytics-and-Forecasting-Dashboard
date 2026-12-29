import pandas as pd
import pytest

from dashboard import data, whatif
from tests.helpers import FIXTURE, orders


def test_bins_edges():
    bins = whatif.discount_bin(pd.Series([0.0, 0.1, 0.15, 0.2, 0.3, 0.32, 0.8]))
    assert bins.astype(str).tolist() == ["0%", "1-10%", "11-20%", "11-20%", "21-30%",
                                         "31%+", "31%+"]


def test_cap_at_max_discount_changes_nothing():
    df = data.load(FIXTURE).orders
    result = whatif.cap_discounts(df, df["Discount"].max())
    assert result.lines_above_cap == 0
    assert result.profit_change == pytest.approx(0)
    assert (result.by_category["change"] == 0).all()


def test_cap_reprices_lines_above_at_category_margin():
    df = orders([
        {"Category": "Furniture", "Sales": 100.0, "Profit": 20.0, "Discount": 0.0},
        {"Category": "Furniture", "Sales": 200.0, "Profit": -50.0, "Discount": 0.5},
        {"Category": "Technology", "Sales": 100.0, "Profit": -10.0, "Discount": 0.6},
        {"Category": "Office Supplies", "Sales": 100.0, "Profit": 5.0, "Discount": 0.1},
    ])
    result = whatif.cap_discounts(df, 0.2)
    assert result.lines_above_cap == 2
    # Furniture line: 200 * 20% = 40. Technology has no line under the cap, so it
    # borrows the overall margin of lines at or below the cap: 25 / 200 = 12.5%.
    assert result.estimated_profit == pytest.approx(20 + 40 + 12.5 + 5)
    assert result.profit_change == pytest.approx(77.5 - (-35))


def test_profit_by_bin_totals_match():
    df = data.load(FIXTURE).orders
    table = whatif.profit_by_discount_bin(df, by="Category")
    assert table["profit"].sum() == pytest.approx(df["Profit"].sum())
    assert table["lines"].sum() == len(df)
