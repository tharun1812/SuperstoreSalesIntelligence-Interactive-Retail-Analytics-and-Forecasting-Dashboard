"""Discount analysis and a 'cap discounts at X%' what-if.

The what-if is deliberately simple: it keeps every order line's sales revenue and
re-prices the profit of lines above the cap at the margin that lines at or below the cap
earn in the same category. It assumes demand does not react to the smaller discount,
so it is an optimistic upper estimate, not a forecast.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

BIN_LABELS = ["0%", "1-10%", "11-20%", "21-30%", "31%+"]
_BIN_EDGES = [-np.inf, 0.0, 10.0, 20.0, 30.0, np.inf]


def discount_bin(discount: pd.Series) -> pd.Series:
    """Bucket fractional discounts; rounding first avoids 0.1 landing in '11-20%' via float error."""
    pct = (discount * 100).round(6)
    return pd.cut(pct, bins=_BIN_EDGES, labels=BIN_LABELS, right=True)


def profit_by_discount_bin(orders: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Lines, sales, profit and margin per discount bin, optionally split by another column."""
    keys = [discount_bin(orders["Discount"]).rename("discount_bin")]
    if by is not None:
        keys.insert(0, orders[by])
    table = orders.groupby(keys, observed=True).agg(lines=("Sales", "size"),
                                                    sales=("Sales", "sum"),
                                                    profit=("Profit", "sum")).reset_index()
    table["margin"] = table["profit"] / table["sales"]
    return table


@dataclass(frozen=True)
class CapResult:
    """Outcome of capping discounts at `cap` (a fraction)."""

    cap: float
    lines_above_cap: int
    current_profit: float
    estimated_profit: float
    by_category: pd.DataFrame

    @property
    def profit_change(self) -> float:
        return self.estimated_profit - self.current_profit


def cap_discounts(orders: pd.DataFrame, cap: float, group: str = "Category") -> CapResult:
    """Estimate total profit if no line were discounted above `cap`."""
    above = orders["Discount"] > cap + 1e-9
    at_or_below = orders[~above]
    overall_margin = (at_or_below["Profit"].sum() / at_or_below["Sales"].sum()
                      if len(at_or_below) else 0.0)
    totals = at_or_below.groupby(group, observed=True)[["Profit", "Sales"]].sum()
    margins = totals["Profit"] / totals["Sales"]
    # A group whose every line sits above the cap borrows the overall margin.
    line_margin = orders.loc[above, group].map(margins).astype(float).fillna(overall_margin)
    new_profit = orders["Profit"].copy()
    new_profit[above] = orders.loc[above, "Sales"] * line_margin

    by_group = pd.DataFrame({
        "current_profit": orders.groupby(group, observed=True)["Profit"].sum(),
        "estimated_profit": new_profit.groupby(orders[group], observed=True).sum(),
        "lines_above_cap": above.groupby(orders[group], observed=True).sum().astype("int64"),
    })
    by_group["change"] = by_group["estimated_profit"] - by_group["current_profit"]
    return CapResult(cap=cap, lines_above_cap=int(above.sum()),
                     current_profit=float(orders["Profit"].sum()),
                     estimated_profit=float(new_profit.sum()),
                     by_category=by_group.reset_index())
