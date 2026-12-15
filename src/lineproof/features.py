"""Leakage-free pre-match features computed chronologically."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import log, pi, sqrt

import numpy as np
import pandas as pd


INITIAL_ELO = 1500.0
ELO_HOME_ADV = 60.0
ELO_K = 20.0
GLICKO_Q = log(10.0) / 400.0

PRIORS = {
    "points": 1.35,
    "gf": 1.35,
    "ga": 1.35,
    "sot_for": 4.4,
    "sot_against": 4.4,
    "shots_for": 12.0,
    "yellow": 1.8,
    "red": 0.06,
}

FEATURE_COLUMNS = [
    "elo_home", "elo_away", "elo_diff", "elo_expected_home",
    "glicko_home", "glicko_away", "glicko_diff", "glicko_rd_home", "glicko_rd_away",
    "form5_points_home", "form5_points_away", "form5_gf_home", "form5_gf_away",
    "form5_ga_home", "form5_ga_away",
    "form5_sot_for_home", "form5_sot_for_away",
    "form5_sot_against_home", "form5_sot_against_away",
    "form5_shots_for_home", "form5_shots_for_away",
    "form10_points_home", "form10_points_away",
    "rest_days_home", "rest_days_away", "rest_diff",
    "congestion_home", "congestion_away",
    "yellow5_home", "yellow5_away", "red5_home", "red5_away",
]
FEATURES = FEATURE_COLUMNS


@dataclass
class TeamState:
    elo: float = INITIAL_ELO
    glicko_r: float = 1500.0
    glicko_rd: float = 350.0
    last_date: pd.Timestamp | None = None
    recent_dates: list[pd.Timestamp] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)


def _num(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return v if np.isfinite(v) else float("nan")


def _row_num(row, col: str) -> float:
    return _num(getattr(row, col, float("nan")))


def _rolling(state: TeamState, key: str, n: int, prior: float, weight: float = 3.0) -> float:
    values = [h[key] for h in state.history[-n:] if np.isfinite(h[key])]
    return (sum(values) + prior * weight) / (len(values) + weight)


def _rest_days(state: TeamState, date: pd.Timestamp) -> float:
    if state.last_date is None:
        return 14.0
    return float(np.clip((date - state.last_date).days, 2, 30))


def _congestion(state: TeamState, date: pd.Timestamp) -> float:
    return float(sum(1 for d in state.recent_dates if 0 < (date - d).days <= 14))


def _team_features(state: TeamState, date: pd.Timestamp) -> dict[str, float]:
    return {
        "elo": state.elo,
        "glicko": state.glicko_r,
        "glicko_rd": state.glicko_rd,
        "form5_points": _rolling(state, "points", 5, PRIORS["points"]),
        "form5_gf": _rolling(state, "gf", 5, PRIORS["gf"]),
        "form5_ga": _rolling(state, "ga", 5, PRIORS["ga"]),
        "form5_sot_for": _rolling(state, "sot_for", 5, PRIORS["sot_for"]),
        "form5_sot_against": _rolling(state, "sot_against", 5, PRIORS["sot_against"]),
        "form5_shots_for": _rolling(state, "shots_for", 5, PRIORS["shots_for"]),
        "form10_points": _rolling(state, "points", 10, PRIORS["points"]),
        "rest_days": _rest_days(state, date),
        "congestion": _congestion(state, date),
        "yellow5": _rolling(state, "yellow", 5, PRIORS["yellow"], weight=5.0),
        "red5": _rolling(state, "red", 5, PRIORS["red"], weight=5.0),
    }


def _feature_row(home: TeamState, away: TeamState, date: pd.Timestamp) -> dict[str, float]:
    h = _team_features(home, date)
    a = _team_features(away, date)
    row = {
        "elo_home": h["elo"], "elo_away": a["elo"], "elo_diff": h["elo"] - a["elo"],
        "elo_expected_home": 1.0 / (1.0 + 10.0 ** (-((h["elo"] + ELO_HOME_ADV - a["elo"]) / 400.0))),
        "glicko_home": h["glicko"], "glicko_away": a["glicko"],
        "glicko_diff": h["glicko"] - a["glicko"],
        "glicko_rd_home": h["glicko_rd"], "glicko_rd_away": a["glicko_rd"],
    }
    for key in ("points", "gf", "ga", "sot_for", "sot_against", "shots_for"):
        row[f"form5_{key}_home"] = h[f"form5_{key}"]
        row[f"form5_{key}_away"] = a[f"form5_{key}"]
    row["form10_points_home"] = h["form10_points"]
    row["form10_points_away"] = a["form10_points"]
    row["rest_days_home"] = h["rest_days"]
    row["rest_days_away"] = a["rest_days"]
    row["rest_diff"] = h["rest_days"] - a["rest_days"]
    row["congestion_home"] = h["congestion"]
    row["congestion_away"] = a["congestion"]
    row["yellow5_home"] = h["yellow5"]
    row["yellow5_away"] = a["yellow5"]
    row["red5_home"] = h["red5"]
    row["red5_away"] = a["red5"]
    return {k: float(v) for k, v in row.items()}


def _glicko_update(
    rating: float, rd: float, opp_rating: float, opp_rd: float, score: float, home_adj: float = 0.0
) -> tuple[float, float]:
    g = 1.0 / sqrt(1.0 + 3.0 * GLICKO_Q**2 * opp_rd**2 / pi**2)
    expected = 1.0 / (1.0 + 10.0 ** (-g * ((rating + home_adj) - opp_rating) / 400.0))
    expected = float(np.clip(expected, 1e-4, 1.0 - 1e-4))
    d2 = 1.0 / (GLICKO_Q**2 * g**2 * expected * (1.0 - expected))
    new_r = rating + (GLICKO_Q / (1.0 / rd**2 + 1.0 / d2)) * g * (score - expected)
    new_rd = sqrt(1.0 / (1.0 / rd**2 + 1.0 / d2))
    return float(new_r), float(max(50.0, new_rd))


def _append_history(state: TeamState, points: float, gf: float, ga: float, shots_for: float,
                    shots_against: float, sot_for: float, sot_against: float,
                    yellow: float, red: float) -> None:
    state.history.append({
        "points": points, "gf": gf, "ga": ga, "shots_for": shots_for,
        "shots_against": shots_against, "sot_for": sot_for, "sot_against": sot_against,
        "yellow": yellow, "red": red,
    })
    state.history = state.history[-10:]


def _apply_result(home: TeamState, away: TeamState, row, date: pd.Timestamp) -> None:
    hg, ag = _row_num(row, "home_goals"), _row_num(row, "away_goals")
    home_score = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
    away_score = 1.0 - home_score

    # Elo
    expected_home = 1.0 / (1.0 + 10.0 ** (-((home.elo + ELO_HOME_ADV - away.elo) / 400.0)))
    margin = abs(hg - ag)
    multiplier = min(2.0, 1.0 + 0.5 * max(0.0, margin - 1.0))
    delta = ELO_K * multiplier * (home_score - expected_home)
    home.elo += delta
    away.elo -= delta

    # Glicko-1
    h_r, h_rd, a_r, a_rd = home.glicko_r, home.glicko_rd, away.glicko_r, away.glicko_rd
    home.glicko_r, home.glicko_rd = _glicko_update(h_r, h_rd, a_r, a_rd, home_score, home_adj=ELO_HOME_ADV)
    away.glicko_r, away.glicko_rd = _glicko_update(a_r, a_rd, h_r, h_rd, away_score, home_adj=-ELO_HOME_ADV)

    hs, as_, hst, ast = (_row_num(row, c) for c in ("home_shots", "away_shots", "home_sot", "away_sot"))
    hy, ay, hr, ar = (_row_num(row, c) for c in ("home_yellow", "away_yellow", "home_red", "away_red"))
    _append_history(home, home_score * (3 if home_score == 1 else 1) if home_score in (1.0, 0.0) else 1.0,
                    hg, ag, hs, as_, hst, ast, hy, hr)
    _append_history(away, 0.0 if home_score == 1.0 else (1.0 if home_score == 0.5 else 3.0),
                    ag, hg, as_, hs, ast, hst, ay, ar)

    for state in (home, away):
        state.last_date = date
        state.recent_dates.append(date)
        state.recent_dates = [d for d in state.recent_dates if (date - d).days <= 14][-10:]


def build_features(matches: pd.DataFrame) -> pd.DataFrame:
    """Add leakage-free pre-match features to a canonical match table.

    Matches are grouped by date: all features for a date are computed from state
    before that date, then rating/form state is updated for every match that day.
    """
    df = matches.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "league"], kind="mergesort").reset_index(drop=True)

    states: dict[tuple[str, str], TeamState] = {}
    last_season: dict[str, str] = {}
    feature_rows: list[dict[str, float]] = []
    order_indices: list[int] = []

    for date, day in df.groupby("date", sort=True):
        # Season regression once per league at its first match of a new season.
        for league in day["league"].unique():
            season = str(day.loc[day["league"] == league, "season"].iloc[0])
            previous = last_season.get(league)
            if previous is not None and season != previous:
                for (lg, _team), state in states.items():
                    if lg == league:
                        state.elo = 1500.0 + 0.8 * (state.elo - 1500.0)
                        state.glicko_r = 1500.0 + 0.85 * (state.glicko_r - 1500.0)
                        state.glicko_rd = min(350.0, state.glicko_rd + 30.0)
            last_season[league] = season

        pending = []
        for row in day.itertuples(index=False):
            hkey = (row.league, row.home_team)
            akey = (row.league, row.away_team)
            home_state = states.setdefault(hkey, TeamState())
            away_state = states.setdefault(akey, TeamState())
            feature_rows.append(_feature_row(home_state, away_state, date))
            pending.append((row, home_state, away_state))

        for row, home_state, away_state in pending:
            _apply_result(home_state, away_state, row, date)

    features = pd.DataFrame(feature_rows, columns=FEATURE_COLUMNS)
    out = pd.concat([df.reset_index(drop=True), features], axis=1)
    return out
