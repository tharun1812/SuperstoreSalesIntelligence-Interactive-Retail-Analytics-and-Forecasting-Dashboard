"""Shared test helpers (kept out of conftest.py so importing them never re-runs conftest)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

FIXTURE = Path(__file__).parent / "fixtures" / "superstore_sample.csv"
ROOT = Path(__file__).resolve().parents[1]


def orders(rows: list[dict]) -> pd.DataFrame:
    """A clean orders frame from a few hand-written lines; unspecified columns get defaults."""
    defaults = {"Order ID": "O-1", "Order Date": "2017-01-15", "Region": "West",
                "Segment": "Consumer", "Category": "Furniture", "Sub-Category": "Chairs",
                "State": "California", "Customer Name": "A", "Product Name": "P",
                "Sales": 100.0, "Profit": 10.0, "Discount": 0.0, "Quantity": 1}
    frame = pd.DataFrame([{**defaults, **row} for row in rows])
    frame["Order Date"] = pd.to_datetime(frame["Order Date"])
    return frame


def seasonal_series(months: int = 48, noise: float = 0.02, seed: int = 0) -> pd.Series:
    """Positive monthly series with trend, yearly seasonality and Gaussian noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(months)
    level = 1000 + 10 * t
    season = 1 + 0.3 * np.sin(2 * np.pi * t / 12)
    values = level * season * (1 + noise * rng.standard_normal(months))
    return pd.Series(values, index=pd.date_range("2015-01-01", periods=months, freq="MS"))
