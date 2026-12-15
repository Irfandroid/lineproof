"""Odds conversion, margin removal, staking maths and Asian Handicap settlement."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isclose, sqrt
from typing import Literal, Sequence

from scipy.optimize import brentq

MarginMethod = Literal["multiplicative", "power", "shin"]
Side = Literal["home", "away"]


def _validate_odds(odds: float) -> float:
    if odds is None or odds <= 1.0:
        raise ValueError("Decimal odds must be greater than 1.0")
    return float(odds)


def implied_probability(odds: float) -> float:
    return 1.0 / _validate_odds(odds)


def overround(odds: Sequence[float]) -> float:
    """Booksum: sum of implied probabilities. Fair book = 1.0; margin = booksum - 1."""
    if len(odds) < 2:
        raise ValueError("At least two prices are required")
    return sum(implied_probability(o) for o in odds)


def fair_odds(probability: float) -> float:
    if not 0.0 < probability <= 1.0:
        raise ValueError("Probability must be in (0, 1]")
    return 1.0 / probability


def decimal_to_fractional(odds: float) -> str:
    frac = Fraction(_validate_odds(odds) - 1.0).limit_denominator(20)
    return f"{frac.numerator}/{frac.denominator}"


def fractional_to_decimal(fractional: str) -> float:
    try:
        num_s, den_s = fractional.strip().split("/")
        num, den = float(num_s), float(den_s)
    except (ValueError, AttributeError) as exc:
        raise ValueError("Fractional odds must look like 'a/b'") from exc
    if num <= 0 or den <= 0:
        raise ValueError("Fractional odds must be positive")
    return 1.0 + num / den


def decimal_to_american(odds: float) -> int:
    odds = _validate_odds(odds)
    if odds == 2.0:
        return 100
    if odds > 2.0:
        return int(round((odds - 1.0) * 100))
    return int(round(-100.0 / (odds - 1.0)))


def american_to_decimal(american: float) -> float:
    if american == 0:
        raise ValueError("American odds cannot be zero")
    if american > 0:
        return 1.0 + american / 100.0
    return 1.0 + 100.0 / abs(american)


@dataclass(frozen=True)
class AmericanOdds:
    value: int

    def to_decimal(self) -> float:
        return american_to_decimal(self.value)


def remove_margin(odds: Sequence[float], method: MarginMethod = "multiplicative") -> list[float]:
    """Convert bookmaker odds into fair probabilities summing to 1."""
    q = [implied_probability(o) for o in odds]
    if len(q) < 2:
        raise ValueError("At least two prices are required")
    booksum = sum(q)

    if method == "multiplicative":
        return [x / booksum for x in q]
    if method == "power":
        def objective(k: float) -> float:
            return sum(x**k for x in q) - 1.0

        k = brentq(objective, 0.05, 20.0, xtol=1e-12)
        return [x**k for x in q]
    if method == "shin":
        if isclose(booksum, 1.0, abs_tol=1e-12):
            return [x / booksum for x in q]
        if booksum < 1.0:
            raise ValueError("Shin margin removal requires a positive bookmaker margin")
        s = booksum

        def shin_probs(z: float) -> list[float]:
            return [
                (sqrt(z * z + 4.0 * (1.0 - z) * (x * x) / s) - z) / (2.0 * (1.0 - z))
                for x in q
            ]

        def objective(z: float) -> float:
            return sum(shin_probs(z)) - 1.0

        hi = 1.0 - 1e-10
        if objective(0.0) * objective(hi) > 0:
            raise ValueError("Could not solve Shin margin for these prices")
        z = brentq(objective, 0.0, hi, xtol=1e-12)
        return shin_probs(z)
    raise ValueError(f"Unknown margin method: {method}")


def expected_value(probability: float, decimal_odds: float, stake: float = 1.0) -> float:
    if not 0.0 <= probability <= 1.0:
        raise ValueError("Probability must be in [0, 1]")
    return _validate_odds(decimal_odds) * probability * stake - stake


def kelly_fraction(probability: float, decimal_odds: float) -> float:
    odds = _validate_odds(decimal_odds)
    if not 0.0 <= probability <= 1.0:
        raise ValueError("Probability must be in [0, 1]")
    fraction = (probability * odds - 1.0) / (odds - 1.0)
    return max(0.0, fraction)


def kelly_stake(
    bankroll: float, probability: float, decimal_odds: float, fraction: float = 0.25
) -> float:
    if bankroll < 0:
        raise ValueError("Bankroll cannot be negative")
    if not 0.0 < fraction <= 1.0:
        raise ValueError("Kelly fraction must be in (0, 1]")
    return bankroll * fraction * kelly_fraction(probability, decimal_odds)


def closing_line_value(taken_odds: float, closing_odds: float) -> float:
    taken = _validate_odds(taken_odds)
    closing = _validate_odds(closing_odds)
    return taken / closing - 1.0


@dataclass(frozen=True)
class Settlement:
    result: Literal["win", "half_win", "push", "half_loss", "loss"]
    stake: float
    profit: float
    returned: float


def asian_handicap_settlement(
    side: Side,
    line: float,
    home_goals: int,
    away_goals: int,
    odds: float,
    stake: float = 1.0,
) -> Settlement:
    """Settle an Asian Handicap where ``line`` is applied to the home team.

    A quarter line (e.g. -0.25 or -0.75) splits the stake across the two adjacent
    half/whole lines, producing half_win or half_loss outcomes.
    """
    if side not in ("home", "away"):
        raise ValueError("side must be 'home' or 'away'")
    odds = _validate_odds(odds)
    if stake <= 0:
        raise ValueError("stake must be positive")
    quarter = round(line * 4)
    if not isclose(line * 4, quarter, abs_tol=1e-9):
        raise ValueError("Asian Handicap line must be a multiple of 0.25")
    line = quarter / 4.0
    if home_goals < 0 or away_goals < 0:
        raise ValueError("Goals cannot be negative")

    home_margin = (home_goals + line) - away_goals
    margin = home_margin if side == "home" else -home_margin
    # margin is a multiple of 0.25
    if margin >= 0.5:
        result, win_frac = "win", 1.0
    elif isclose(margin, 0.25):
        result, win_frac = "half_win", 0.5
    elif isclose(margin, 0.0):
        result, win_frac = "push", 0.0
    elif isclose(margin, -0.25):
        result, win_frac = "half_loss", -0.5
    else:
        result, win_frac = "loss", -1.0

    if result == "push":
        return Settlement(result=result, stake=stake, profit=0.0, returned=stake)
    if result == "half_loss":
        return Settlement(result=result, stake=stake, profit=-0.5 * stake, returned=0.5 * stake)
    if result == "half_win":
        profit = 0.5 * (odds - 1.0) * stake
        return Settlement(result=result, stake=stake, profit=profit, returned=stake + profit)
    if result == "win":
        profit = (odds - 1.0) * stake
        return Settlement(result=result, stake=stake, profit=profit, returned=stake + profit)
    return Settlement(result=result, stake=stake, profit=-stake, returned=0.0)
