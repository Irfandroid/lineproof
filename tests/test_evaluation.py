import math

import numpy as np
import pandas as pd
import pytest

from lineproof.evaluation import (
    binary_metrics,
    ece_binary,
    log_loss_binary,
    log_loss_multiclass,
    multiclass_metrics,
    reliability_bins,
    rps_multiclass,
)
from lineproof.markets import closing_1x2, closing_ah, closing_ou25, opening_1x2, opening_ou25


def test_multiclass_log_loss_and_rps_known_values():
    y = np.array([0, 1, 2])
    p = np.array([[0.8, 0.1, 0.1], [0.2, 0.7, 0.1], [0.1, 0.2, 0.7]])
    expected = -np.mean([math.log(0.8), math.log(0.7), math.log(0.7)])
    assert log_loss_multiclass(y, p) == pytest.approx(expected)
    assert log_loss_multiclass(y, p) < log_loss_multiclass(y, np.full((3, 3), 1 / 3))
    # RPS for a confident home prediction on a home win
    assert rps_multiclass(np.array([0]), np.array([[0.9, 0.05, 0.05]]))[0] == pytest.approx(0.00625)


def test_binary_metrics_perfect_and_shifted():
    y = np.array([0, 1, 1, 0])
    good = binary_metrics(y, np.array([0.05, 0.95, 0.9, 0.1]))
    bad = binary_metrics(y, np.array([0.9, 0.1, 0.1, 0.9]))
    assert good["log_loss"] < bad["log_loss"]
    assert good["brier"] < bad["brier"]
    assert good["brier"] == pytest.approx(np.mean((y - np.array([0.05, 0.95, 0.9, 0.1])) ** 2))
    assert log_loss_binary(np.array([1]), np.array([1.0])) < 1e-6


def test_ece_zero_for_perfect_bins_and_positive_for_miscalibrated():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.2, 0.2, 0.8, 0.8])
    # Bins are compared via mean prediction vs mean outcome; construct perfect groups
    bins = reliability_bins(y, np.array([0.0, 0.0, 1.0, 1.0]))
    assert bins[0]["mean_pred"] == pytest.approx(0.0)
    assert bins[-1]["frac_pos"] == pytest.approx(1.0)
    assert ece_binary(y, np.array([0.0, 0.0, 1.0, 1.0])) == pytest.approx(0.0)
    assert ece_binary(y, np.array([0.9, 0.9, 0.1, 0.1])) > 0.5


def test_multiclass_metrics_contract():
    y = np.array([0, 0, 1, 2, 2])
    p = np.array([[0.7, 0.2, 0.1], [0.6, 0.3, 0.1], [0.2, 0.6, 0.2], [0.1, 0.2, 0.7], [0.2, 0.3, 0.5]])
    metrics = multiclass_metrics(y, p)
    for key in ("log_loss", "brier", "rps", "ece", "accuracy", "n"):
        assert key in metrics
    assert metrics["n"] == 5
    assert math.isfinite(metrics["log_loss"])
    assert 0 <= metrics["ece"] <= 1


def test_market_selection_prefers_pinnacle_then_average_fallback():
    row = pd.Series({
        "psc_h": 2.0, "psc_d": 4.0, "psc_a": 4.0,
        "avgc_h": 2.1, "avgc_d": 3.8, "avgc_a": 3.9,
    })
    probs, source = closing_1x2(row)
    assert source == "pinnacle_close"
    assert probs == pytest.approx([0.5, 0.25, 0.25], abs=1e-6)

    row2 = row.copy()
    row2["psc_h"] = np.nan
    probs2, source2 = closing_1x2(row2)
    assert source2 == "average_close"
    assert sum(probs2) == pytest.approx(1.0)
    assert closing_1x2(pd.Series({"psc_h": np.nan, "avgc_h": np.nan})) is None


def test_ou_and_ah_market_selection():
    row = pd.Series({
        "psc_ou_over": 2.0, "psc_ou_under": 2.0,
        "avgc_ou_over": 1.9, "avgc_ou_under": 1.9,
        "ah_line_close": -0.5, "ps_ah_home_close": 1.9, "ps_ah_away_close": 1.9,
        "avg_ah_home_close": 1.85, "avg_ah_away_close": 1.95,
    })
    ou, source = closing_ou25(row)
    assert source == "pinnacle_close" and ou == pytest.approx([0.5, 0.5])
    ah = closing_ah(row)
    assert ah["source"] == "pinnacle_close" and ah["line"] == -0.5
    assert ah["home"] == pytest.approx(0.5) and ah["away"] == pytest.approx(0.5)
    row["ps_ah_home_close"] = np.nan
    ah2 = closing_ah(row)
    assert ah2["source"] == "average_close"
    assert ah2["home"] > 0.5


def test_opening_market_selection_requires_all_prices():
    row = pd.Series({
        "ps_h": 2.1, "ps_d": 3.4, "ps_a": 3.6,
        "ps_ou_over": 1.9, "ps_ou_under": 1.9,
        "ah_line_open": -0.25, "ps_ah_home_open": 1.8, "ps_ah_away_open": 2.05,
    })
    probs, source = opening_1x2(row)
    assert source == "pinnacle_open" and sum(probs) == pytest.approx(1.0)
    ou, _ = opening_ou25(row)
    assert ou == pytest.approx([0.5, 0.5])
    assert opening_1x2(pd.Series({"ps_h": 2.1, "ps_d": np.nan, "ps_a": 3.6})) is None
