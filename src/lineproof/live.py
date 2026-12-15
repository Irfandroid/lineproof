"""In-play probability engine: remaining-goals Poisson, suspension state machine."""

from __future__ import annotations

from copy import deepcopy
from math import exp, factorial
from time import perf_counter
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_MULTIPLIERS = {
    "home_lead_2plus": 1.086,
    "home_lead_1": 1.000,
    "draw": 0.950,
    "away_lead_1": 1.028,
    "away_lead_2plus": 1.086,
}
DEFAULT_PARAMS: dict[str, Any] = {
    "state_multipliers": dict(DEFAULT_MULTIPLIERS),
    "red_card_attack": 0.65,
    "red_card_opponent_boost": 1.25,
    "suspension_minutes": 1.0,
    "max_remaining_goals": 8,
}
CRITICAL_EVENTS = {"goal", "own_goal", "penalty_goal", "penalty_missed", "goal_disallowed", "red_card"}
SUPPORTED_EVENTS = CRITICAL_EVENTS | {"kickoff", "half_time", "second_half", "full_time", "penalty_awarded", "yellow_card", "substitution"}


def estimate_inplay_params(matches: pd.DataFrame) -> dict:
    """Estimate score-state multipliers from half-time/full-time goal data."""
    params = deepcopy(DEFAULT_PARAMS)
    if "home_ht_goals" not in matches or "away_ht_goals" not in matches:
        return params
    df = matches.dropna(subset=["home_ht_goals", "away_ht_goals", "home_goals", "away_goals"]).copy()
    if len(df) == 0:
        return params
    diff = (df["home_ht_goals"] - df["away_ht_goals"]).astype(float)
    second_half = (
        (df["home_goals"] + df["away_goals"]) - (df["home_ht_goals"] + df["away_ht_goals"])
    ).astype(float)
    categories = np.select(
        [diff >= 2, diff == 1, diff == 0, diff == -1],
        ["home_lead_2plus", "home_lead_1", "draw", "away_lead_1"],
        "away_lead_2plus",
    )
    base = float(second_half.mean())
    multipliers: dict[str, float] = {}
    for key in DEFAULT_MULTIPLIERS:
        mask = categories == key
        if mask.any() and base > 0:
            multipliers[key] = round(float(second_half[mask].mean() / base), 4)
        else:
            multipliers[key] = 1.0
    params["state_multipliers"] = multipliers
    params["source_matches"] = int(len(df))
    params["base_second_half_goals"] = round(base, 4)
    return params


def _poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return exp(-lam) * (lam**k) / factorial(k)


def _fair(prob: float) -> float | None:
    return round(1.0 / prob, 3) if prob > 1e-4 else None


class InPlayEngine:
    """Deterministic in-play engine.

    Probabilities come from a Poisson distribution over remaining goals, with
    empirically estimated score-state multipliers, linear time decay and
    documented red-card adjustments. Critical events suspend the market.
    """

    def __init__(self, baseline: dict, params: dict | None = None) -> None:
        self.lambda_home = float(baseline["lambda_home"])
        self.lambda_away = float(baseline["lambda_away"])
        self.ah_line = float(baseline.get("ah_line", 0.0))
        merged = deepcopy(DEFAULT_PARAMS)
        if params:
            merged.update(params)
        self.params = merged
        self.multipliers: dict[str, float] = dict(merged["state_multipliers"])
        self.red_attack = float(merged["red_card_attack"])
        self.red_boost = float(merged["red_card_opponent_boost"])
        self.suspension_minutes = float(merged["suspension_minutes"])
        self.max_remaining = int(merged["max_remaining_goals"])
        self.minute = 0.0
        self.score = {"home": 0, "away": 0}
        self.red_cards = {"home": 0, "away": 0}
        self.status = "open"
        self.suspended_until: float | None = None
        self.last_event: dict | None = None
        self.probabilities: dict[str, float] = {}
        self.remaining_lambdas: dict[str, float] = {"home": self.lambda_home, "away": self.lambda_away}
        self.repricing_ms = 0.0
        self._recompute()

    # ---------- probability computation ----------
    def _state_key(self) -> str:
        diff = self.score["home"] - self.score["away"]
        if diff >= 2:
            return "home_lead_2plus"
        if diff == 1:
            return "home_lead_1"
        if diff == 0:
            return "draw"
        if diff == -1:
            return "away_lead_1"
        return "away_lead_2plus"

    def _recompute(self) -> None:
        start = perf_counter()
        remaining_minutes = max(0.0, 90.0 - self.minute)
        frac = remaining_minutes / 90.0
        if remaining_minutes <= 0 or self.status == "fulltime":
            lh_rem = la_rem = 0.0
        else:
            state_mult = self.multipliers.get(self._state_key(), 1.0)
            effect = 1.0 + (state_mult - 1.0) * min(1.0, self.minute / 90.0)
            rh, ra = self.red_cards["home"], self.red_cards["away"]
            lh_rem = (
                self.lambda_home * frac * effect
                * (self.red_attack ** rh) * (self.red_boost ** ra)
            )
            la_rem = (
                self.lambda_away * frac * effect
                * (self.red_attack ** ra) * (self.red_boost ** rh)
            )
            lh_rem = float(np.clip(lh_rem, 0.0, 8.0))
            la_rem = float(np.clip(la_rem, 0.0, 8.0))
        self.remaining_lambdas = {"home": lh_rem, "away": la_rem}

        n = self.max_remaining + 1
        ph = np.array([_poisson_pmf(k, lh_rem) for k in range(n)])
        pa = np.array([_poisson_pmf(k, la_rem) for k in range(n)])
        rem = np.outer(ph, pa)
        rem = rem / rem.sum()

        home_win = draw = away_win = over = 0.0
        ah_home = ah_away = 0.0
        sh, sa = self.score["home"], self.score["away"]
        line = self.ah_line
        for i in range(n):
            fh_base = sh + i
            for j in range(n):
                p = float(rem[i, j])
                fa = sa + j
                if fh_base > fa:
                    home_win += p
                elif fh_base == fa:
                    draw += p
                else:
                    away_win += p
                if fh_base + fa >= 3:
                    over += p
                margin = (fh_base + line) - fa
                if margin >= 0.5 or abs(margin - 0.25) < 1e-9:
                    ah_home += p
                elif abs(margin) < 1e-9:
                    pass
                elif abs(margin + 0.25) < 1e-9 or margin <= -0.5:
                    ah_away += p
        total = home_win + draw + away_win
        home_win, draw, away_win = home_win / total, draw / total, away_win / total
        over = float(np.clip(over, 0.0, 1.0))
        ah_denom = ah_home + ah_away
        ah_home_prob = 0.5 if ah_denom <= 1e-15 else ah_home / ah_denom
        self.probabilities = {
            "home": home_win, "draw": draw, "away": away_win,
            "over25": over, "under25": 1.0 - over,
            "ah_home": ah_home_prob, "ah_away": 1.0 - ah_home_prob,
        }
        self.repricing_ms = (perf_counter() - start) * 1000.0

    def _fair_odds(self) -> dict[str, float | None]:
        return {key: _fair(value) for key, value in self.probabilities.items()}

    # ---------- state transitions ----------
    def _set_clock(self, minute: float, second: float = 0.0) -> None:
        event_time = float(minute) + float(second) / 60.0
        self.minute = float(min(self.minute if event_time < self.minute else event_time, 90.0))

    def apply_event(
        self,
        event_type: str,
        team: str | None = None,
        minute: float | None = None,
        second: float = 0.0,
        player: str | None = None,
        detail: str | None = None,
    ) -> dict:
        if event_type not in SUPPORTED_EVENTS:
            raise ValueError(f"Unsupported event type: {event_type}")
        if event_type in {"goal", "own_goal", "penalty_goal", "penalty_missed", "red_card", "penalty_awarded"}:
            if team not in ("home", "away"):
                raise ValueError("team must be 'home' or 'away' for this event")
        if event_type == "kickoff":
            self.minute = 0.0
        elif minute is not None:
            self._set_clock(minute, second)

        if self.status == "fulltime" and event_type != "kickoff":
            return self.snapshot()

        event_minute = self.minute
        if event_type == "kickoff":
            self.status = "open"
            self.suspended_until = None
        elif event_type in {"goal", "penalty_goal"}:
            assert team in ("home", "away")
            self.score[team] += 1
            self.status = "suspended"
            self.suspended_until = event_minute + self.suspension_minutes
        elif event_type == "own_goal":
            assert team in ("home", "away")
            self.score["away" if team == "home" else "home"] += 1
            self.status = "suspended"
            self.suspended_until = event_minute + self.suspension_minutes
        elif event_type == "red_card":
            assert team in ("home", "away")
            self.red_cards[team] += 1
            self.status = "suspended"
            self.suspended_until = event_minute + self.suspension_minutes
        elif event_type in {"penalty_awarded", "penalty_missed", "goal_disallowed"}:
            self.status = "suspended"
            self.suspended_until = event_minute + self.suspension_minutes
        elif event_type == "half_time":
            self.minute = max(self.minute, 45.0)
            self.status = "halftime"
            self.suspended_until = None
        elif event_type == "second_half":
            self.minute = max(self.minute, 45.0)
            self.status = "open"
            self.suspended_until = None
        elif event_type == "full_time":
            self.minute = 90.0
            self.status = "fulltime"
            self.suspended_until = None

        self.last_event = {
            "type": event_type, "team": team, "minute": float(minute) if minute is not None else self.minute,
            "second": float(second), "player": player, "detail": detail,
        }
        self._recompute()
        return self.snapshot()

    def advance(self, minute: float, second: float = 0.0) -> dict:
        if self.status == "fulltime":
            return self.snapshot()
        event_time = float(minute) + float(second) / 60.0
        self.minute = float(min(max(self.minute, event_time), 90.0))
        # Full time is owned by the explicit full_time event so stoppage-time
        # events can still be applied at the 90-minute mark before the whistle.
        if (
            self.status == "suspended"
            and self.suspended_until is not None
            and self.minute >= self.suspended_until - 1e-9
            and self.minute < 90.0
        ):
            self.status = "open"
            self.suspended_until = None
        self._recompute()
        return self.snapshot()

    def snapshot(self) -> dict:
        return {
            "minute": round(self.minute, 3),
            "second": int(round((self.minute % 1.0) * 60)),
            "score": dict(self.score),
            "red_cards": dict(self.red_cards),
            "status": self.status,
            "suspended_until": round(self.suspended_until, 3) if self.suspended_until is not None else None,
            "last_event": deepcopy(self.last_event),
            "ah_line": self.ah_line,
            "probabilities": {k: float(v) for k, v in self.probabilities.items()},
            "fair_odds": self._fair_odds(),
            "lambdas_remaining": {k: round(float(v), 4) for k, v in self.remaining_lambdas.items()},
            "repricing_ms": round(float(self.repricing_ms), 4),
        }
