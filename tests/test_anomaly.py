import pytest

from dashboard import anomaly
from tests.helpers import seasonal_series

SEEDS = range(30)


def spiked(seed: int, factor: float):
    y = seasonal_series(noise=0.03, seed=seed)
    y.iloc[30] *= factor
    return y


@pytest.mark.parametrize("factor, direction", [(1.5, "above expected"), (0.6, "below expected")])
def test_injected_spike_or_dip_is_flagged(factor, direction):
    frame = anomaly.detect(spiked(1, factor))
    assert frame["flagged"].iloc[30] and frame["flagged"].sum() == 1
    assert anomaly.flagged_table(frame)["Direction"].tolist() == [direction]


def test_spike_is_found_in_every_series_and_alone_in_most():
    results = [anomaly.detect(spiked(seed, 1.5))["flagged"] for seed in SEEDS]
    assert all(flags.iloc[30] for flags in results)
    # A spike must not make the same month in other years look abnormal.
    assert sum(flags.sum() == 1 for flags in results) >= 0.85 * len(SEEDS)


def test_normal_noise_is_rarely_flagged():
    # With 48 Gaussian residuals, P(any |z| > 3) is about 12%, so a few noise-only series may
    # legitimately contain one flag; a miscalibrated detector flags most of them.
    flagged = [anomaly.detect(seasonal_series(noise=0.03, seed=s))["flagged"].sum() for s in SEEDS]
    assert sum(n > 0 for n in flagged) <= 0.2 * len(SEEDS)
    # Expected false flags: 0.27% of 1,440 months, about 4; allow some slack.
    assert sum(flagged) <= 10


def test_robust_z_is_not_inflated_by_the_outlier():
    values = seasonal_series(noise=0.03, seed=1).diff().dropna()
    spiked_values = values.copy()
    spiked_values.iloc[10] = 1e6
    z, z_spiked = anomaly.robust_z(values), anomaly.robust_z(spiked_values)
    # The other points keep (nearly) the same scores: median and MAD barely move.
    assert (z - z_spiked).drop(z.index[10]).abs().max() < 0.2
    assert z_spiked.iloc[10] > 1000


def test_too_short_series_is_rejected():
    with pytest.raises(ValueError):
        anomaly.detect(seasonal_series(months=20))
