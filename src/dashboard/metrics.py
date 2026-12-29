"""KPI and aggregation maths, kept free of Streamlit so it can be unit tested."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

def kpis(orders: pd.DataFrame) -> dict[str, float | None]:
    """Headline numbers; margin is profit / sales, discount is the plain mean over order lines."""
    sales = float(orders["Sales"].sum())
    profit = float(orders["Profit"].sum())
    return {
        "sales": sales,
        "profit": profit,
        "margin": profit / sales if sales else None,
        "orders": float(orders["Order ID"].nunique()),
        "avg_discount": float(orders["Discount"].mean()) if len(orders) else None,
    }


@dataclass(frozen=True)
class KpiComparison:
    """Current KPIs and, when the data covers it, the same window one year earlier."""

    current: dict[str, float | None]
    previous: dict[str, float | None] | None

    def change(self, name: str) -> float | None:
        """Relative change for money and counts, absolute change for ratios (margin, discount)."""
        if self.previous is None:
            return None
        now, before = self.current[name], self.previous[name]
        if now is None or before is None:
            return None
        if name in ("margin", "avg_discount"):
            return now - before
        return (now - before) / abs(before) if before else None


def compare_to_last_year(filtered_all_dates: pd.DataFrame, start: pd.Timestamp,
                         end: pd.Timestamp, data_start: pd.Timestamp) -> KpiComparison:
    """Compare [start, end] with the same calendar window a year earlier.

    The previous window is only used when it lies fully inside the data, otherwise a
    partial year would masquerade as a real decline.
    """
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    dates = filtered_all_dates["Order Date"]
    current = kpis(filtered_all_dates[(dates >= start) & (dates <= end)])
    prev_start, prev_end = start - pd.DateOffset(years=1), end - pd.DateOffset(years=1)
    if prev_start < pd.Timestamp(data_start):
        return KpiComparison(current, None)
    previous = kpis(filtered_all_dates[(dates >= prev_start) & (dates <= prev_end)])
    return KpiComparison(current, previous)


def monthly(orders: pd.DataFrame, start: pd.Timestamp | None = None,
            end: pd.Timestamp | None = None) -> pd.DataFrame:
    """Monthly sales, profit and order counts on a complete month index (empty months are 0)."""
    start = pd.Timestamp(start) if start is not None else orders["Order Date"].min()
    end = pd.Timestamp(end) if end is not None else orders["Order Date"].max()
    index = pd.date_range(start.to_period("M").to_timestamp(),
                          end.to_period("M").to_timestamp(), freq="MS", name="month")
    month = orders["Order Date"].dt.to_period("M").dt.to_timestamp()
    grouped = orders.groupby(month).agg(sales=("Sales", "sum"), profit=("Profit", "sum"),
                                        orders=("Order ID", "nunique"))
    return grouped.reindex(index, fill_value=0).astype({"orders": "int64"})


def group_totals(orders: pd.DataFrame, column: str) -> pd.DataFrame:
    """Sales, profit and margin per value of `column`, sorted by profit ascending."""
    table = orders.groupby(column, observed=True).agg(sales=("Sales", "sum"),
                                                      profit=("Profit", "sum"))
    table["margin"] = table["profit"] / table["sales"]
    return table.sort_values("profit").reset_index()


def top_n(orders: pd.DataFrame, column: str, n: int = 10) -> pd.DataFrame:
    """The n largest `column` values by sales, with their profit for context."""
    table = orders.groupby(column, observed=True).agg(sales=("Sales", "sum"),
                                                      profit=("Profit", "sum"))
    return table.nlargest(n, "sales").reset_index()


def loss_share(orders: pd.DataFrame) -> float | None:
    """Share of sales revenue that came from order lines with negative profit."""
    sales = orders["Sales"].sum()
    if not sales:
        return None
    return float(orders.loc[orders["Profit"] < 0, "Sales"].sum() / sales)
