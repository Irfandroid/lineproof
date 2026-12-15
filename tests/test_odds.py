import math

import pytest

from lineproof.odds import (
    AmericanOdds,
    asian_handicap_settlement,
    closing_line_value,
    decimal_to_american,
    decimal_to_fractional,
    expected_value,
    fair_odds,
    fractional_to_decimal,
    implied_probability,
    kelly_fraction,
    overround,
    remove_margin,
)


def test_decimal_fractional_round_trip_common_prices():
    assert decimal_to_fractional(2.5) == "3/2"
    assert decimal_to_fractional(1.5) == "1/2"
    assert decimal_to_fractional(1.91) == "10/11"
    assert decimal_to_fractional(3.0) == "2/1"
    assert math.isclose(fractional_to_decimal("3/2"), 2.5)


def test_decimal_american_round_trip():
    assert decimal_to_american(2.5) == 150
    assert decimal_to_american(1.5) == -200
    assert decimal_to_american(2.0) == 100
    assert math.isclose(AmericanOdds(150).to_decimal(), 2.5)
    assert math.isclose(AmericanOdds(-200).to_decimal(), 1.5)


def test_invalid_odds_rejected():
    with pytest.raises(ValueError):
        implied_probability(1.0)
    with pytest.raises(ValueError):
        fractional_to_decimal("1/0")


def test_overround_and_multiplicative_margin_removal():
    odds = [2.1, 3.4, 3.6]
    booksum = overround(odds)
    assert math.isclose(booksum, sum(1 / o for o in odds))
    assert booksum > 1.0
    probs = remove_margin(odds, method="multiplicative")
    assert math.isclose(sum(probs), 1.0, abs_tol=1e-12)
    assert probs[0] > probs[2]
    assert math.isclose(probs[0], (1 / 2.1) / booksum)
    assert math.isclose(overround([2.0, 4.0, 4.0]), 1.0)


def test_power_margin_removal_sums_to_one_and_preserves_order():
    odds = [2.1, 3.4, 3.6]
    probs = remove_margin(odds, method="power")
    assert math.isclose(sum(probs), 1.0, abs_tol=1e-10)
    assert probs[0] > probs[1] > probs[2]


def test_shin_margin_removal_sums_to_one_and_boosts_favourite():
    odds = [2.1, 3.4, 3.6]
    multi = remove_margin(odds, method="multiplicative")
    shin = remove_margin(odds, method="shin")
    assert math.isclose(sum(shin), 1.0, abs_tol=1e-9)
    assert shin[0] > multi[0]
    assert shin[2] < multi[2]


def test_remove_margin_fair_book_returns_implied_probs():
    fair = [2.0, 4.0, 4.0]
    probs = remove_margin(fair, method="multiplicative")
    assert probs == pytest.approx([0.5, 0.25, 0.25], abs=1e-12)
    assert remove_margin(fair, method="power") == pytest.approx([0.5, 0.25, 0.25], abs=1e-6)


def test_remove_margin_rejects_unknown_method_and_bad_odds():
    with pytest.raises(ValueError):
        remove_margin([2.0, 3.0], method="magic")
    with pytest.raises(ValueError):
        remove_margin([1.0, 3.0])


def test_expected_value_and_fair_odds():
    assert math.isclose(expected_value(0.5, 2.2), 0.10)
    assert math.isclose(fair_odds(0.5), 2.0)
    with pytest.raises(ValueError):
        fair_odds(0.0)


def test_kelly_fraction_and_negative_edge():
    assert math.isclose(kelly_fraction(0.55, 2.0), 0.10)
    assert kelly_fraction(0.45, 2.0) == 0.0
    with pytest.raises(ValueError):
        kelly_fraction(0.5, 1.0)


def test_closing_line_value():
    assert math.isclose(closing_line_value(2.2, 2.0), 0.10)
    assert closing_line_value(1.8, 2.0) < 0


def test_asian_handicap_win_push_and_loss():
    win = asian_handicap_settlement("home", -1.0, 2, 0, 1.90, stake=10)
    assert win.result == "win" and math.isclose(win.profit, 9.0) and math.isclose(win.returned, 19.0)
    push = asian_handicap_settlement("home", -1.0, 1, 0, 1.90, stake=10)
    assert push.result == "push" and math.isclose(push.profit, 0.0) and math.isclose(push.returned, 10.0)
    loss = asian_handicap_settlement("home", -1.0, 0, 0, 1.90, stake=10)
    assert loss.result == "loss" and math.isclose(loss.profit, -10.0) and math.isclose(loss.returned, 0.0)


def test_asian_handicap_quarter_lines_half_win_and_half_loss():
    half_win = asian_handicap_settlement("home", -0.75, 1, 0, 2.0, stake=10)
    assert half_win.result == "half_win"
    assert math.isclose(half_win.profit, 5.0)
    assert math.isclose(half_win.returned, 15.0)

    half_loss = asian_handicap_settlement("home", -0.25, 1, 1, 2.0, stake=10)
    assert half_loss.result == "half_loss"
    assert math.isclose(half_loss.profit, -5.0)
    assert math.isclose(half_loss.returned, 5.0)

    away_half_win = asian_handicap_settlement("away", -0.25, 1, 1, 2.0, stake=10)
    assert away_half_win.result == "half_win"
    assert math.isclose(away_half_win.profit, 5.0)


def test_asian_handicap_half_line_and_invalid_inputs():
    away_win = asian_handicap_settlement("away", -0.5, 1, 1, 1.8, stake=10)
    assert away_win.result == "win" and math.isclose(away_win.profit, 8.0)
    with pytest.raises(ValueError):
        asian_handicap_settlement("draw", 0.0, 1, 0, 2.0)
    with pytest.raises(ValueError):
        asian_handicap_settlement("home", -0.3, 1, 0, 2.0)
    with pytest.raises(ValueError):
        asian_handicap_settlement("home", 0.0, 1, 0, 1.0)
