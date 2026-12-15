"""Market odds extraction, margin-free probabilities and line helpers."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .odds import remove_margin


def _value(row: Any, key: str) -> float:
    try:
        value = row.get(key) if hasattr(row, "get") else getattr(row, key, np.nan)
        value = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return value if np.isfinite(value) else float("nan")


def _valid_odds(*values: float) -> bool:
    return all(np.isfinite(v) and v > 1.0 for v in values)


def closing_1x2(row: Any) -> tuple[tuple[float, float, float], str] | None:
    for prefix, source in (("psc", "pinnacle_close"), ("avgc", "average_close")):
        h, d, a = (_value(row, f"{prefix}_{k}") for k in ("h", "d", "a"))
        if _valid_odds(h, d, a):
            probs = remove_margin([h, d, a], method="multiplicative")
            return (probs[0], probs[1], probs[2]), source
    return None


def closing_1x2_odds(row: Any) -> tuple[float, float, float] | None:
    for prefix in ("psc", "avgc"):
        h, d, a = (_value(row, f"{prefix}_{k}") for k in ("h", "d", "a"))
        if _valid_odds(h, d, a):
            return h, d, a
    return None


def opening_1x2(row: Any) -> tuple[tuple[float, float, float], str] | None:
    h, d, a = (_value(row, f"ps_{k}") for k in ("h", "d", "a"))
    if not _valid_odds(h, d, a):
        return None
    probs = remove_margin([h, d, a], method="multiplicative")
    return (probs[0], probs[1], probs[2]), "pinnacle_open"


def closing_ou25(row: Any) -> tuple[tuple[float, float], str] | None:
    for prefix, source in (("psc_ou", "pinnacle_close"), ("avgc_ou", "average_close")):
        over, under = _value(row, f"{prefix}_over"), _value(row, f"{prefix}_under")
        if _valid_odds(over, under):
            probs = remove_margin([over, under], method="multiplicative")
            return (probs[0], probs[1]), source
    return None


def opening_ou25(row: Any) -> tuple[tuple[float, float], str] | None:
    over, under = _value(row, "ps_ou_over"), _value(row, "ps_ou_under")
    if not _valid_odds(over, under):
        return None
    probs = remove_margin([over, under], method="multiplicative")
    return (probs[0], probs[1]), "pinnacle_open"


def closing_ah(row: Any) -> dict | None:
    line = _value(row, "ah_line_close")
    if not np.isfinite(line):
        return None
    for home_key, away_key, source in (
        ("ps_ah_home_close", "ps_ah_away_close", "pinnacle_close"),
        ("avg_ah_home_close", "avg_ah_away_close", "average_close"),
    ):
        h, a = _value(row, home_key), _value(row, away_key)
        if _valid_odds(h, a):
            probs = remove_margin([h, a], method="multiplicative")
            return {"line": line, "home": probs[0], "away": probs[1],
                    "odds_home": h, "odds_away": a, "source": source}
    return None


def opening_ah(row: Any) -> dict | None:
    line = _value(row, "ah_line_open")
    h, a = _value(row, "ps_ah_home_open"), _value(row, "ps_ah_away_open")
    if not np.isfinite(line) or not _valid_odds(h, a):
        return None
    probs = remove_margin([h, a], method="multiplicative")
    return {"line": line, "home": probs[0], "away": probs[1],
            "odds_home": h, "odds_away": a, "source": "pinnacle_open"}
