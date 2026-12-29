import numpy as np
import pytest

from dashboard import forecast
from tests.helpers import seasonal_series


def test_backtest_reports_model_and_baseline_mape():
    result = forecast.run_forecast(seasonal_series())
    assert np.isfinite(result.mape) and np.isfinite(result.baseline_mape)
    assert len(result.backtest) == 12 and set(result.validation_mape) == {"add", "mul"}
    # A clean trending seasonal series is exactly what Holt-Winters should win on.
    assert result.beats_baseline


def test_forecast_has_horizon_and_ordered_interval():
    result = forecast.run_forecast(seasonal_series(), horizon=6)
    fc = result.forecast
    assert len(fc) == 6 and str(fc.index[0].date()) == "2019-01-01"
    assert (fc["lower"] <= fc["mean"]).all() and (fc["mean"] <= fc["upper"]).all()


def test_forecast_is_deterministic():
    a = forecast.run_forecast(seasonal_series())
    b = forecast.run_forecast(seasonal_series())
    assert a.mape == b.mape and a.forecast.equals(b.forecast)


def test_short_history_is_rejected():
    with pytest.raises(forecast.InsufficientHistory):
        forecast.run_forecast(seasonal_series(months=30))


def test_zero_months_rule_out_multiplicative():
    y = seasonal_series()
    y.iloc[5] = 0
    assert forecast.candidate_seasonalities(y) == ["add"]


def test_nan_validation_error_never_wins():
    y = seasonal_series()
    y.iloc[-18:-12] = 0  # validation window has no non-zero month to score
    assert forecast.run_forecast(y).seasonal == "add"


def test_mape_skips_zero_actuals():
    assert forecast.mape(np.array([0, 100]), np.array([5, 110])) == pytest.approx(10.0)
