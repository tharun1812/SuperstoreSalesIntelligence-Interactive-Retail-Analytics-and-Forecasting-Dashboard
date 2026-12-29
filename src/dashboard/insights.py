"""Plain-English observations generated from whatever data the filters leave."""

from __future__ import annotations

import pandas as pd

from dashboard import metrics, whatif


def money(value: float) -> str:
    """$1,234 / -$1,234: sign before the currency symbol reads naturally."""
    return f"-${abs(value):,.0f}" if value < 0 else f"${value:,.0f}"


def pct(value: float, decimals: int = 1) -> str:
    return f"{value * 100:.{decimals}f}%"


def generate(orders: pd.DataFrame) -> list[str]:
    """Return 4-6 sentences; every number comes from `orders`, nothing is hard coded."""
    if orders.empty:
        return ["No orders match the current filters."]
    sentences = [_weakest_subcategory(orders), _loss_share(orders), _strongest_month(orders),
                 _order_value(orders)]
    for optional in (_discount_contrast(orders), _region_margins(orders),
                     _category_profit_share(orders)):
        if optional:
            sentences.append(optional)
    return sentences[:6]


def _weakest_subcategory(orders: pd.DataFrame) -> str:
    row = metrics.group_totals(orders, "Sub-Category").iloc[0]
    if row["profit"] < 0:
        return (f"{row['Sub-Category']} is the weakest sub-category: it lost "
                f"{money(-row['profit'])} on {money(row['sales'])} of sales "
                f"(margin {pct(row['margin'])}).")
    return (f"{row['Sub-Category']} has the lowest profit of any sub-category, "
            f"{money(row['profit'])} on {money(row['sales'])} of sales.")


def _loss_share(orders: pd.DataFrame) -> str:
    share = metrics.loss_share(orders) or 0.0
    lines = (orders["Profit"] < 0).mean()
    return (f"{pct(share)} of sales revenue came from order lines sold at a loss "
            f"({pct(lines)} of all lines).")


def _strongest_month(orders: pd.DataFrame) -> str:
    month = metrics.monthly(orders)["sales"]
    best = month.idxmax()
    return f"The strongest month was {best:%B %Y} with {money(month.max())} in sales."


def _order_value(orders: pd.DataFrame) -> str:
    count = orders["Order ID"].nunique()
    return (f"The {count:,} orders are worth {money(orders['Sales'].sum() / count)} on average, "
            f"with {orders.groupby('Order ID').size().mean():.1f} lines per order.")


def _discount_contrast(orders: pd.DataFrame) -> str | None:
    full_price = orders[orders["Discount"] == 0]
    heavy = orders[orders["Discount"] > 0.2]
    if full_price.empty or heavy.empty:
        return None
    heavy_margin = heavy["Profit"].sum() / heavy["Sales"].sum()
    full_margin = full_price["Profit"].sum() / full_price["Sales"].sum()
    return (f"Lines discounted by more than 20% earned a margin of {pct(heavy_margin)}, "
            f"against {pct(full_margin)} for undiscounted lines.")


def _region_margins(orders: pd.DataFrame) -> str | None:
    table = metrics.group_totals(orders, "Region").sort_values("margin")
    if len(table) < 2:
        return None
    low, high = table.iloc[0], table.iloc[-1]
    return (f"{high['Region']} has the highest profit margin ({pct(high['margin'])}) "
            f"and {low['Region']} the lowest ({pct(low['margin'])}).")


def _category_profit_share(orders: pd.DataFrame) -> str | None:
    table = metrics.group_totals(orders, "Category")
    total = table["profit"].sum()
    if len(table) < 2 or total <= 0:
        return None
    top = table.iloc[-1]
    return (f"{top['Category']} brings in {pct(top['profit'] / total)} of total profit "
            f"from {pct(top['sales'] / table['sales'].sum())} of sales.")


def discount_bins_sentence(orders: pd.DataFrame) -> str | None:
    """Name the loss-making discount bins, used under the what-if chart."""
    table = whatif.profit_by_discount_bin(orders)
    losing = table[table["profit"] < 0]
    if losing.empty:
        return None
    names = ", ".join(str(b) for b in losing["discount_bin"])
    return (f"Discount bins that lose money overall: {names} "
            f"(combined {money(losing['profit'].sum())}).")
