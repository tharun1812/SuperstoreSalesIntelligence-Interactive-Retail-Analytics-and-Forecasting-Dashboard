"""Flag unusual months: STL removes trend and seasonality, a robust z-score judges what is left.

Design choices, each forced by having only four years of monthly data:
- Decompose log sales: the seasonal swing grows with the sales level, and STL is additive.
- Degree-0 seasonal LOESS: four points per calendar month cannot support a sloped fit;
  degree 1 absorbs the noise and inflates z-scores of ordinary months.
- Flag one month at a time, largest first, replacing it by its expected value and refitting.
  With a single fit, one spike inflates the seasonal estimate of its calendar month and
  makes the same month in other years look abnormally low.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import STL

SEASON = 12
THRESHOLD = 3.0
# Scales the MAD so it estimates the standard deviation for normally distributed residuals.
MAD_TO_SIGMA = 0.6745
_REFINE_STEPS = 10


def robust_z(values: pd.Series) -> pd.Series:
    """Median/MAD z-score: one huge spike cannot inflate the scale that is meant to expose it."""
    median = values.median()
    mad = (values - median).abs().median()
    if mad == 0:
        return pd.Series(0.0, index=values.index)
    return MAD_TO_SIGMA * (values - median) / mad


def _expected(log_sales: pd.Series, flagged: list[int]) -> pd.Series:
    """Trend + seasonal from STL, with flagged months iteratively replaced by their expectation."""
    work = log_sales.copy()
    for _ in range(_REFINE_STEPS):
        parts = STL(work, period=SEASON, seasonal_deg=0).fit()
        expected = parts.trend + parts.seasonal
        if not flagged:
            break
        work.iloc[flagged] = expected.iloc[flagged]
    return expected


def detect(y: pd.Series, threshold: float = THRESHOLD) -> pd.DataFrame:
    """Decompose a monthly series and mark months beyond `threshold` robust z-scores."""
    y = y.astype(float).asfreq("MS")
    if len(y) < 2 * SEASON:
        raise ValueError(f"STL needs at least {2 * SEASON} months, got {len(y)}")
    log_sales = np.log1p(y.clip(lower=0))
    flagged: list[int] = []
    while True:
        expected = _expected(log_sales, flagged)
        z = robust_z(log_sales - expected)
        remaining = z.abs().drop(z.index[flagged])
        candidate = int(z.index.get_loc(remaining.idxmax()))
        if remaining.max() <= threshold or len(flagged) >= len(y) // 4:
            break
        flagged.append(candidate)

    frame = pd.DataFrame({"sales": y, "expected": np.expm1(expected),
                          "log_residual": log_sales - expected, "z": z})
    frame["flagged"] = frame["z"].abs() > threshold
    frame.index.name = "month"
    return frame


def flagged_table(frame: pd.DataFrame) -> pd.DataFrame:
    """The flagged months in a shape a business user can read."""
    rows = frame[frame["flagged"]]
    return pd.DataFrame({
        "Month": rows.index.strftime("%b %Y"),
        "Sales": rows["sales"].round(0),
        "Expected": rows["expected"].round(0),
        "Difference": (rows["sales"] - rows["expected"]).round(0),
        "Robust z": rows["z"].round(1),
        "Direction": np.where(rows["z"] > 0, "above expected", "below expected"),
    }).reset_index(drop=True)
