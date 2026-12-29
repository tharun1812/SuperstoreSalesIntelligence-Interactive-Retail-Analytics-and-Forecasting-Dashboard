"""Holt-Winters (ETS) monthly sales forecast with an honest rolling-origin backtest.

Seasonality (additive or multiplicative) is chosen on a validation window that ends
before the backtest window starts, so the reported backtest error is not inflated by
having picked the model on the same months.
"""

from __future__ import annotations

import inspect
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.exponential_smoothing.ets import ETSModel, ETSResults

SEASON = 12
SEED = 0
# statsmodels 0.15 renamed simulate(random_state=...) to rng=...; both accept a RandomState.
_SEED_ARG = "rng" if "rng" in inspect.signature(ETSResults.simulate).parameters else "random_state"


class InsufficientHistory(ValueError):
    """Raised when the series is too short for a seasonal model plus its backtest."""


@dataclass(frozen=True)
class ForecastResult:
    """Everything the dashboard and the README need about one forecast run."""

    seasonal: str
    validation_mape: dict[str, float]
    backtest: pd.DataFrame
    mape: float
    baseline_mape: float
    forecast: pd.DataFrame
    interval_level: float

    @property
    def beats_baseline(self) -> bool:
        return self.mape < self.baseline_mape


def mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Mean absolute percentage error in percent, skipping months with zero sales."""
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    keep = actual != 0
    if not keep.any():
        return float("nan")
    return float(np.mean(np.abs(actual[keep] - predicted[keep]) / np.abs(actual[keep])) * 100)


def _fit(y: pd.Series, seasonal: str):
    """Fit ETS(A, A, seasonal); optimizer warnings are expected on short series and not actionable."""
    model = ETSModel(y, error="add", trend="add", seasonal=seasonal, seasonal_periods=SEASON)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        warnings.simplefilter("ignore", RuntimeWarning)
        return model.fit(disp=False)


def one_step_forecasts(y: pd.Series, seasonal: str, origins: range) -> np.ndarray:
    """Refit at every origin t on y[:t] and predict month t (rolling origin, horizon 1)."""
    return np.array([float(_fit(y.iloc[:t], seasonal).forecast(1).iloc[0]) for t in origins])


def seasonal_naive(y: pd.Series, origins: range) -> np.ndarray:
    """Baseline: next month equals the same month last year."""
    return np.array([float(y.iloc[t - SEASON]) for t in origins])


def candidate_seasonalities(y: pd.Series) -> list[str]:
    """Multiplicative seasonality is undefined when any month has zero sales."""
    return ["add", "mul"] if (y > 0).all() else ["add"]


def run_forecast(y: pd.Series, horizon: int = 6, backtest_months: int = 12,
                 validation_months: int = 6, interval_level: float = 0.95) -> ForecastResult:
    """Select seasonality, backtest it against seasonal naive, then forecast `horizon` months."""
    y = y.astype(float).asfreq("MS")
    n = len(y)
    needed = 2 * SEASON + validation_months + backtest_months
    if n < needed:
        raise InsufficientHistory(f"Need at least {needed} months of history, got {n}")

    backtest_origins = range(n - backtest_months, n)
    validation_origins = range(n - backtest_months - validation_months, n - backtest_months)
    actual_val = y.iloc[validation_origins.start:validation_origins.stop].to_numpy()
    validation = {s: mape(actual_val, one_step_forecasts(y, s, validation_origins))
                  for s in candidate_seasonalities(y)}
    # A NaN error (no non-zero months to score) must not win the comparison.
    seasonal = min(validation, key=lambda s: (np.isnan(validation[s]), validation[s]))

    predicted = one_step_forecasts(y, seasonal, backtest_origins)
    naive = seasonal_naive(y, backtest_origins)
    actual = y.iloc[backtest_origins.start:].to_numpy()
    backtest = pd.DataFrame({"actual": actual, "ets": predicted, "seasonal_naive": naive},
                            index=y.index[backtest_origins.start:])

    final = _fit(y, seasonal)
    prediction = final.get_prediction(start=n, end=n + horizon - 1, simulate_repetitions=2000,
                                      **{_SEED_ARG: np.random.RandomState(SEED)})
    frame = prediction.summary_frame(alpha=1 - interval_level)
    # The Gaussian error model happily predicts negative sales; revenue cannot go below zero.
    forecast = pd.DataFrame({"mean": frame["mean"].to_numpy(),
                             "lower": frame["pi_lower"].clip(lower=0).to_numpy(),
                             "upper": frame["pi_upper"].to_numpy()},
                            index=pd.date_range(y.index[-1], periods=horizon + 1, freq="MS")[1:])
    forecast.index.name = "month"
    return ForecastResult(seasonal=seasonal, validation_mape=validation, backtest=backtest,
                          mape=mape(actual, predicted), baseline_mape=mape(actual, naive),
                          forecast=forecast, interval_level=interval_level)
