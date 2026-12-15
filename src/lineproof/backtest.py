"""Walk-forward backtesting, market benchmarking, paper CLV strategies and exports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .config import (
    ALL_SEASONS,
    ARTIFACTS_DIR,
    LEAGUES,
    WALK_FORWARD_FOLDS,
)
from .evaluation import (
    binary_metrics,
    ece_binary,
    multiclass_metrics,
    reliability_bins,
)
from .markets import (
    closing_1x2,
    closing_1x2_odds,
    closing_ah,
    closing_ou25,
    opening_1x2,
    opening_ah,
    opening_ou25,
)
from .models import FoldModel, fit_fold_model, predict_ah_home_prob, predict_frame, score_matrix
from .odds import asian_handicap_settlement, closing_line_value, remove_margin

RESULT_TO_INT = {"H": 0, "D": 1, "A": 2}
STRATEGY_THRESHOLDS = {"1x2": 0.03, "ou25": 0.03, "ah": 0.02}
J1_FOLDS = [
    {"test": "2022", "train": ["2015", "2016", "2017", "2018", "2019", "2020"], "validation": "2021"},
    {"test": "2023", "train": ["2015", "2016", "2017", "2018", "2019", "2020", "2021"], "validation": "2022"},
    {"test": "2024", "train": ["2015", "2016", "2017", "2018", "2019", "2020", "2021", "2022"], "validation": "2023"},
]


def _row_get(row: Any, key: str) -> float:
    value = row.get(key) if hasattr(row, "get") else getattr(row, key, np.nan)
    try:
        value = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return value if np.isfinite(value) else float("nan")


def ah_active_outcome(line: float, home_goals: int, away_goals: int) -> int | None:
    """1 = home active half/full win, 0 = home active loss, None = push (excluded)."""
    margin = (home_goals + line) - away_goals
    if margin >= 0.5 or abs(margin - 0.25) < 1e-9:
        return 1
    if abs(margin) < 1e-9:
        return None
    return 0


def enrich_predictions(model: FoldModel, test_df: pd.DataFrame) -> pd.DataFrame:
    """Compute model probabilities, market baselines and AH prices for a test frame."""
    df = test_df.reset_index(drop=True).copy()
    preds = predict_frame(model, df)
    for col in preds.columns:
        df[col] = preds[col].to_numpy()

    mkt1, src1, mktou, srcou = [], [], [], []
    mkta_h, mkta_a, mkta_line, mkta_src, ah_close_odds = [], [], [], [], []
    for _, row in df.iterrows():
        one = closing_1x2(row)
        if one is None:
            mkt1.append((np.nan, np.nan, np.nan)); src1.append(None)
        else:
            mkt1.append(one[0]); src1.append(one[1])
        ou = closing_ou25(row)
        if ou is None:
            mktou.append((np.nan, np.nan)); srcou.append(None)
        else:
            mktou.append(ou[0]); srcou.append(ou[1])
        ah = closing_ah(row)
        if ah is None:
            mkta_h.append(np.nan); mkta_a.append(np.nan); mkta_line.append(np.nan); mkta_src.append(None)
            ah_close_odds.append((np.nan, np.nan))
        else:
            mkta_h.append(ah["home"]); mkta_a.append(ah["away"]); mkta_line.append(ah["line"])
            mkta_src.append(ah["source"]); ah_close_odds.append((ah["odds_home"], ah["odds_away"]))
    m1 = np.array(mkt1, dtype=float)
    df["mkt_home"], df["mkt_draw"], df["mkt_away"] = m1[:, 0], m1[:, 1], m1[:, 2]
    df["mkt_source"] = src1
    mo = np.array(mktou, dtype=float)
    df["mkt_ou_over"], df["mkt_ou_under"] = mo[:, 0], mo[:, 1]
    df["mkt_ou_source"] = srcou
    df["mkt_ah_line"], df["mkt_ah_home"], df["mkt_ah_away"] = mkta_line, mkta_h, mkta_a
    df["mkt_ah_source"] = mkta_src

    # Model AH for the closing line when available, otherwise opening line.
    open_line = pd.to_numeric(df.get("ah_line_open"), errors="coerce")
    close_line = pd.to_numeric(df.get("ah_line_close"), errors="coerce")
    eval_line = close_line.fillna(open_line).to_numpy(dtype=float)
    df["ah_model_line"] = eval_line
    safe_lines = np.where(np.isfinite(eval_line), eval_line, 0.0)
    ah_home = predict_ah_home_prob(model, df, safe_lines)
    ah_home = np.where(np.isfinite(eval_line), ah_home, np.nan)
    df["ah_home"] = ah_home
    df["ah_away"] = 1.0 - ah_home

    safe_open = np.where(np.isfinite(open_line.to_numpy(dtype=float)), open_line.to_numpy(dtype=float), 0.0)
    ah_open_home = predict_ah_home_prob(model, df, safe_open)
    df["ah_open_model_home"] = ah_open_home
    df["ah_open_model_away"] = 1.0 - ah_open_home
    return df


def _calibration_bins(y_idx: np.ndarray, probs: np.ndarray) -> dict:
    return {
        cls: reliability_bins((y_idx == k).astype(float), probs[:, k])
        for k, cls in enumerate(("home", "draw", "away"))
    }


def _compare_block(
    sub: pd.DataFrame,
    model_probs: np.ndarray,
    market_probs: np.ndarray,
    binary: bool = False,
) -> dict:
    """Metrics for a subgroup (rows already restricted to those with a market quote)."""
    if binary:
        y = sub["_y_bin"].to_numpy(dtype=float)
        return {
            "n": int(len(sub)),
            "model": binary_metrics(y, model_probs),
            "market": binary_metrics(y, market_probs),
        }
    y = sub["_y_idx"].to_numpy(dtype=int)
    return {
        "n": int(len(sub)),
        "model": multiclass_metrics(y, model_probs),
        "market": multiclass_metrics(y, market_probs),
    }


def compute_metrics(pred: pd.DataFrame) -> tuple[dict, dict]:
    df = pred.reset_index(drop=True).copy()
    df["_y_idx"] = df["result"].map(RESULT_TO_INT).astype(int)
    total_goals = df["home_goals"] + df["away_goals"]
    df["_y_over"] = (total_goals > 2.5).astype(int)
    df["_season"] = df["season"].astype(str)

    # AH evaluation target using the model evaluation line (closing if available else opening)
    ah_target = []
    for _, row in df.iterrows():
        line = _row_get(row, "ah_model_line")
        if not np.isfinite(line):
            ah_target.append(np.nan)
        else:
            outcome = ah_active_outcome(line, int(row["home_goals"]), int(row["away_goals"]))
            ah_target.append(np.nan if outcome is None else float(outcome))
    df["_y_ah"] = ah_target
    df["_y_bin"] = df["_y_ah"]

    out: dict[str, Any] = {}
    calibration: dict[str, Any] = {}

    # ---------- 1X2 ----------
    p1 = df[["p_home", "p_draw", "p_away"]].to_numpy(dtype=float)
    p1m = df[["mkt_home", "mkt_draw", "mkt_away"]].to_numpy(dtype=float)
    mask1 = np.isfinite(p1m).all(axis=1)
    y1 = df["_y_idx"].to_numpy(dtype=int)
    block1 = {
        "n": int(len(df)), "n_market": int(mask1.sum()),
        "model": multiclass_metrics(y1, p1),
        "model_vs_market": multiclass_metrics(y1[mask1], p1[mask1]),
        "market": multiclass_metrics(y1[mask1], p1m[mask1]),
        "by_season": {}, "by_league": {},
    }
    for season in sorted(df["_season"].unique()):
        sub_mask = mask1 & (df["_season"].to_numpy() == season)
        if sub_mask.any():
            block1["by_season"][season] = _compare_block(df.loc[sub_mask], p1[sub_mask], p1m[sub_mask])
    for league in sorted(df["league"].unique()):
        sub_mask = mask1 & (df["league"].to_numpy() == league)
        if sub_mask.any():
            block1["by_league"][league] = _compare_block(df.loc[sub_mask], p1[sub_mask], p1m[sub_mask])
    out["1x2"] = block1
    ece1 = float(np.mean([ece_binary((y1 == k).astype(float), p1[:, k]) for k in range(3)]))
    calibration["1x2"] = {"ece": ece1, "classes": _calibration_bins(y1, p1)}

    # ---------- Over/Under 2.5 ----------
    you = df["_y_over"].to_numpy(dtype=int)
    pou = df["ou_over"].to_numpy(dtype=float)
    poum = df["mkt_ou_over"].to_numpy(dtype=float)
    maskou = np.isfinite(poum) & np.isfinite(df["mkt_ou_under"].to_numpy(dtype=float))
    blockou = {
        "n": int(len(df)), "n_market": int(maskou.sum()),
        "model": binary_metrics(you, pou),
        "model_vs_market": binary_metrics(you[maskou], pou[maskou]),
        "market": binary_metrics(you[maskou], poum[maskou]),
        "by_season": {}, "by_league": {},
    }
    df["_y_bin"] = you.astype(float)
    for season in sorted(df["_season"].unique()):
        sub_mask = maskou & (df["_season"].to_numpy() == season)
        if sub_mask.any():
            blockou["by_season"][season] = _compare_block(df.loc[sub_mask], pou[sub_mask], poum[sub_mask], binary=True)
    for league in sorted(df["league"].unique()):
        sub_mask = maskou & (df["league"].to_numpy() == league)
        if sub_mask.any():
            blockou["by_league"][league] = _compare_block(df.loc[sub_mask], pou[sub_mask], poum[sub_mask], binary=True)
    out["ou25"] = blockou
    calibration["ou25"] = {"ece": ece_binary(you, pou), "bins": reliability_bins(you, pou)}

    # ---------- Asian Handicap ----------
    yah = df["_y_ah"].to_numpy(dtype=float)
    pah = df["ah_home"].to_numpy(dtype=float)
    pahm = df["mkt_ah_home"].to_numpy(dtype=float)
    active = np.isfinite(yah) & np.isfinite(pah)
    maskah = active & np.isfinite(pahm) & np.isfinite(df["mkt_ah_away"].to_numpy(dtype=float))
    blockah = {
        "n": int(active.sum()), "n_market": int(maskah.sum()),
        "model": binary_metrics(yah[active], pah[active]),
        "model_vs_market": binary_metrics(yah[maskah], pah[maskah]),
        "market": binary_metrics(yah[maskah], pahm[maskah]),
        "by_season": {}, "by_league": {},
    }
    df["_y_bin"] = yah
    for season in sorted(df["_season"].unique()):
        sub_mask = maskah & (df["_season"].to_numpy() == season)
        if sub_mask.any():
            blockah["by_season"][season] = _compare_block(df.loc[sub_mask], pah[sub_mask], pahm[sub_mask], binary=True)
    for league in sorted(df["league"].unique()):
        sub_mask = maskah & (df["league"].to_numpy() == league)
        if sub_mask.any():
            blockah["by_league"][league] = _compare_block(df.loc[sub_mask], pah[sub_mask], pahm[sub_mask], binary=True)
    out["ah"] = blockah
    calibration["ah"] = {"ece": ece_binary(yah[active], pah[active]), "bins": reliability_bins(yah[active], pah[active])}
    return out, calibration


def run_paper_strategies(pred: pd.DataFrame) -> dict:
    """Paper-bet model edges against Pinnacle opening prices and measure CLV."""
    bets: dict[str, list[dict]] = {"1x2": [], "ou25": [], "ah": []}
    for _, row in pred.reset_index(drop=True).iterrows():
        season, league, mid = str(row["season"]), row["league"], row["match_id"]
        hg, ag = int(row["home_goals"]), int(row["away_goals"])
        y_idx = RESULT_TO_INT[row["result"]]

        # 1X2: both Pinnacle opening and closing prices required
        op1 = (_row_get(row, "ps_h"), _row_get(row, "ps_d"), _row_get(row, "ps_a"))
        cl1 = (_row_get(row, "psc_h"), _row_get(row, "psc_d"), _row_get(row, "psc_a"))
        probs1 = (float(row["p_home"]), float(row["p_draw"]), float(row["p_away"]))
        if all(np.isfinite(v) and v > 1.0 for v in (*op1, *cl1)):
            evs = [probs1[k] * op1[k] - 1.0 for k in range(3)]
            best = int(np.argmax(evs))
            if evs[best] >= STRATEGY_THRESHOLDS["1x2"]:
                won = best == y_idx
                bets["1x2"].append({
                    "match_id": mid, "season": season, "league": league, "selection": ("H", "D", "A")[best],
                    "p_model": probs1[best], "ev": evs[best], "open_odds": op1[best], "close_odds": cl1[best],
                    "clv": closing_line_value(op1[best], cl1[best]), "won": won,
                    "profit_open": (op1[best] - 1.0) if won else -1.0,
                    "profit_close": (cl1[best] - 1.0) if won else -1.0,
                })

        # O/U 2.5: Pinnacle opening and closing
        opo, opu = _row_get(row, "ps_ou_over"), _row_get(row, "ps_ou_under")
        clo, clu = _row_get(row, "psc_ou_over"), _row_get(row, "psc_ou_under")
        if all(np.isfinite(v) and v > 1.0 for v in (opo, opu, clo, clu)):
            probs_ou = (float(row["ou_over"]), float(row["ou_under"]))
            op_ou, cl_ou = (opo, opu), (clo, clu)
            evs = [probs_ou[k] * op_ou[k] - 1.0 for k in range(2)]
            best = int(np.argmax(evs))
            if evs[best] >= STRATEGY_THRESHOLDS["ou25"]:
                over_won = (hg + ag) > 2.5
                won = over_won if best == 0 else not over_won
                bets["ou25"].append({
                    "match_id": mid, "season": season, "league": league, "selection": ("over25", "under25")[best],
                    "p_model": probs_ou[best], "ev": evs[best], "open_odds": op_ou[best], "close_odds": cl_ou[best],
                    "clv": closing_line_value(op_ou[best], cl_ou[best]), "won": won,
                    "profit_open": (op_ou[best] - 1.0) if won else -1.0,
                    "profit_close": (cl_ou[best] - 1.0) if won else -1.0,
                })

        # Asian Handicap: Pinnacle opening; CLV only when closing line is unchanged
        op_ah = opening_ah(row)
        cl_ah = closing_ah(row)
        if op_ah is not None:
            p_home = float(row["ah_open_model_home"])
            ev_home = p_home * op_ah["odds_home"] - 1.0
            ev_away = (1.0 - p_home) * op_ah["odds_away"] - 1.0
            side = "home" if ev_home >= ev_away else "away"
            ev = max(ev_home, ev_away)
            if ev >= STRATEGY_THRESHOLDS["ah"]:
                odds = op_ah["odds_home"] if side == "home" else op_ah["odds_away"]
                settle_open = asian_handicap_settlement(side, op_ah["line"], hg, ag, odds)
                same_line = (
                    cl_ah is not None and cl_ah["source"] == "pinnacle_close"
                    and abs(cl_ah["line"] - op_ah["line"]) < 1e-9
                )
                if same_line:
                    close_odds = cl_ah["odds_home"] if side == "home" else cl_ah["odds_away"]
                    settle_close = asian_handicap_settlement(side, cl_ah["line"], hg, ag, close_odds)
                    clv = closing_line_value(odds, close_odds)
                    profit_close = settle_close.profit / settle_close.stake
                else:
                    close_odds, clv, profit_close = None, None, None
                bets["ah"].append({
                    "match_id": mid, "season": season, "league": league, "selection": side,
                    "line": op_ah["line"], "p_model": p_home if side == "home" else 1.0 - p_home,
                    "ev": ev, "open_odds": odds, "close_odds": close_odds, "clv": clv,
                    "won": settle_open.profit > 0, "result": settle_open.result,
                    "profit_open": settle_open.profit / settle_open.stake, "profit_close": profit_close,
                })

    def summarize(items: list[dict]) -> dict:
        n = len(items)
        if n == 0:
            return {"n_bets": 0, "hit_rate": None, "mean_clv": None, "pct_beat_close": None,
                    "n_clv": 0, "roi_open": None, "roi_close": None, "total_profit_open": 0.0}
        clv_items = [b["clv"] for b in items if b["clv"] is not None]
        close_items = [b["profit_close"] for b in items if b["profit_close"] is not None]
        return {
            "n_bets": n,
            "hit_rate": float(np.mean([1.0 if b["won"] else 0.0 for b in items])),
            "mean_clv": float(np.mean(clv_items)) if clv_items else None,
            "pct_beat_close": float(np.mean([1.0 if c > 0 else 0.0 for c in clv_items])) if clv_items else None,
            "n_clv": len(clv_items),
            "roi_open": float(np.mean([b["profit_open"] for b in items])),
            "roi_close": float(np.mean(close_items)) if close_items else None,
            "total_profit_open": float(np.sum([b["profit_open"] for b in items])),
        }

    result = {market: summarize(items) for market, items in bets.items()}
    all_items = bets["1x2"] + bets["ou25"] + bets["ah"]
    result["overall"] = summarize(all_items)
    result["thresholds"] = STRATEGY_THRESHOLDS
    return result


def run_walk_forward(
    matches_features: pd.DataFrame,
    folds: list[dict] | None = None,
    seed: int = 7,
    version: str = "lineproof-v1",
) -> dict:
    """Fit, calibrate and evaluate each walk-forward fold."""
    folds = folds or WALK_FORWARD_FOLDS
    all_preds = []
    models: dict[str, FoldModel] = {}
    fold_info = []
    for fold in folds:
        train = matches_features[matches_features["season"].astype(str).isin(fold["train"])].copy()
        val = matches_features[matches_features["season"].astype(str) == str(fold["validation"])].copy()
        test = matches_features[matches_features["season"].astype(str) == str(fold["test"])].copy()
        model = fit_fold_model(train, val, seed=seed, version=version)
        test_pred = enrich_predictions(model, test)
        all_preds.append(test_pred)
        key = str(fold["test"])
        models[key] = model
        fold_info.append({
            "test_season": key, "train_seasons": fold["train"], "validation_season": fold["validation"],
            "train_rows": int(len(train)), "validation_rows": int(len(val)), "test_rows": int(len(test)),
            "weights_1x2": {"dc": model.weights_1x2[0], "logistic": model.weights_1x2[1], "lgbm": model.weights_1x2[2]},
            "weights_ou25": {"dc": model.weights_ou[0], "lgbm": model.weights_ou[1]},
            "temperature_1x2": model.temp_1x2, "platt_ou25": list(model.platt_ou),
            "ah_isotonic": model.ah_isotonic is not None,
            "dc_reference_date": model.dc["reference_date"],
            "dc_home_adv": {lg: info["home_adv"] for lg, info in model.dc["leagues"].items()},
        })
        print(f"fold test={key} train={len(train)} val={len(val)} test={len(test)} "
              f"w1x2={model.weights_1x2} temp={model.temp_1x2:.3f}", flush=True)
    pred = pd.concat(all_preds, ignore_index=True)
    pred = pred.sort_values(["season", "date", "match_id"], kind="mergesort").reset_index(drop=True)
    return {"predictions": pred, "models": models, "fold_info": fold_info}


def _scorelines(lh: float, la: float, rho: float, size: int = 6) -> list[list[float]]:
    mat = score_matrix(lh, la, rho)[:size, :size]
    return [[round(float(v), 5) for v in row] for row in mat]


def export_ui_matches(pred: pd.DataFrame, path: Path) -> list[dict]:
    """Compact match records for the web dashboard."""
    records = []
    for _, row in pred.reset_index(drop=True).iterrows():
        close_1 = closing_1x2_odds(row)
        open_1 = tuple(_row_get(row, f"ps_{k}") for k in ("h", "d", "a"))
        close_ou = (_row_get(row, "psc_ou_over"), _row_get(row, "psc_ou_under"))
        open_ou = (_row_get(row, "ps_ou_over"), _row_get(row, "ps_ou_under"))

        def clean(values):
            vals = [round(float(v), 4) if np.isfinite(v) else None for v in values]
            return vals

        rec = {
            "match_id": row["match_id"], "league": row["league"],
            "league_name": LEAGUES.get(row["league"], {}).get("name", row["league_name"]),
            "season": str(row["season"]), "date": pd.Timestamp(row["date"]).strftime("%Y-%m-%d"),
            "home_team": row["home_team"], "away_team": row["away_team"],
            "home_goals": int(row["home_goals"]), "away_goals": int(row["away_goals"]),
            "result": row["result"],
            "probs": {
                "home": round(float(row["p_home"]), 5), "draw": round(float(row["p_draw"]), 5),
                "away": round(float(row["p_away"]), 5),
                "over25": round(float(row["ou_over"]), 5), "under25": round(float(row["ou_under"]), 5),
            },
            "fair_odds": {
                "home": round(1.0 / max(float(row["p_home"]), 1e-6), 3),
                "draw": round(1.0 / max(float(row["p_draw"]), 1e-6), 3),
                "away": round(1.0 / max(float(row["p_away"]), 1e-6), 3),
                "over25": round(1.0 / max(float(row["ou_over"]), 1e-6), 3),
                "under25": round(1.0 / max(float(row["ou_under"]), 1e-6), 3),
            },
            "market": {
                "close_1x2": clean(close_1) if close_1 else None,
                "close_1x2_probs": clean([row["mkt_home"], row["mkt_draw"], row["mkt_away"]]) if np.isfinite(_row_get(row, "mkt_home")) else None,
                "open_1x2": clean(open_1) if all(np.isfinite(v) for v in open_1) else None,
                "close_ou25": clean(close_ou) if all(np.isfinite(v) for v in close_ou) else None,
                "close_ou25_probs": clean([row["mkt_ou_over"], row["mkt_ou_under"]]) if np.isfinite(_row_get(row, "mkt_ou_over")) else None,
                "open_ou25": clean(open_ou) if all(np.isfinite(v) for v in open_ou) else None,
                "source_1x2": row.get("mkt_source") if isinstance(row.get("mkt_source"), str) else None,
                "source_ou25": row.get("mkt_ou_source") if isinstance(row.get("mkt_ou_source"), str) else None,
                "source_ah": row.get("mkt_ah_source") if isinstance(row.get("mkt_ah_source"), str) else None,
            },
            "ah": {
                "open_line": float(_row_get(row, "ah_line_open")) if np.isfinite(_row_get(row, "ah_line_open")) else None,
                "close_line": float(_row_get(row, "ah_line_close")) if np.isfinite(_row_get(row, "ah_line_close")) else None,
                "open_odds_home": float(_row_get(row, "ps_ah_home_open")) if np.isfinite(_row_get(row, "ps_ah_home_open")) else None,
                "open_odds_away": float(_row_get(row, "ps_ah_away_open")) if np.isfinite(_row_get(row, "ps_ah_away_open")) else None,
                "close_odds_home": float(_row_get(row, "ps_ah_home_close")) if np.isfinite(_row_get(row, "ps_ah_home_close")) else None,
                "close_odds_away": float(_row_get(row, "ps_ah_away_close")) if np.isfinite(_row_get(row, "ps_ah_away_close")) else None,
                "model_line": float(row["ah_model_line"]) if np.isfinite(_row_get(row, "ah_model_line")) else None,
                "model_home_prob": round(float(row["ah_home"]), 5) if np.isfinite(_row_get(row, "ah_home")) else None,
                "model_away_prob": round(float(row["ah_away"]), 5) if np.isfinite(_row_get(row, "ah_away")) else None,
                "market_home_prob": round(float(row["mkt_ah_home"]), 5) if np.isfinite(_row_get(row, "mkt_ah_home")) else None,
                "market_away_prob": round(float(row["mkt_ah_away"]), 5) if np.isfinite(_row_get(row, "mkt_ah_away")) else None,
            },
            "ratings": {
                "elo_home": round(float(row["elo_home"]), 1), "elo_away": round(float(row["elo_away"]), 1),
                "glicko_home": round(float(row["glicko_home"]), 1), "glicko_away": round(float(row["glicko_away"]), 1),
                "form5_points_home": round(float(row["form5_points_home"]), 2),
                "form5_points_away": round(float(row["form5_points_away"]), 2),
                "form5_gf_home": round(float(row["form5_gf_home"]), 2), "form5_ga_home": round(float(row["form5_ga_home"]), 2),
                "form5_gf_away": round(float(row["form5_gf_away"]), 2), "form5_ga_away": round(float(row["form5_ga_away"]), 2),
                "rest_days_home": int(round(float(row["rest_days_home"]))), "rest_days_away": int(round(float(row["rest_days_away"]))),
            },
            "model": {
                "lambda_home": round(float(row["lambda_home"]), 3), "lambda_away": round(float(row["lambda_away"]), 3),
                "rho": round(float(row["dc_rho"]), 3),
            },
            "scorelines": _scorelines(float(row["lambda_home"]), float(row["lambda_away"]), float(row["dc_rho"])),
        }
        records.append(rec)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, separators=(",", ":")), encoding="utf-8")
    return records


def run_j1_external(j1_features: pd.DataFrame, seed: int = 7, version: str = "lineproof-j1-v1") -> dict:
    """External validation on J1 League closing 1X2 odds (no opening/OU/AH data)."""
    all_preds = []
    fold_info = []
    for fold in J1_FOLDS:
        train = j1_features[j1_features["season"].astype(str).isin(fold["train"])].copy()
        val = j1_features[j1_features["season"].astype(str) == fold["validation"]].copy()
        test = j1_features[j1_features["season"].astype(str) == fold["test"]].copy()
        model = fit_fold_model(train, val, seed=seed, version=version)
        test_pred = enrich_predictions(model, test)
        all_preds.append(test_pred)
        fold_info.append({
            "test_season": fold["test"], "train_rows": int(len(train)), "validation_rows": int(len(val)),
            "test_rows": int(len(test)), "weights_1x2": list(model.weights_1x2), "temperature_1x2": model.temp_1x2,
        })
        print(f"J1 fold test={fold['test']} train={len(train)} val={len(val)} test={len(test)}", flush=True)
    pred = pd.concat(all_preds, ignore_index=True)
    metrics, calibration = compute_metrics(pred)
    block = metrics["1x2"]
    return {
        "fold_info": fold_info,
        "1x2": {
            "n": block["n"], "n_market": block["n_market"],
            "model": block["model"], "model_vs_market": block["model_vs_market"], "market": block["market"],
            "by_season": block["by_season"],
        },
        "calibration": {"ece": calibration["1x2"]["ece"], "classes": calibration["1x2"]["classes"]},
    }


def write_backtest_artifacts(
    wf: dict,
    j1_result: dict | None = None,
    artifacts_dir: Path | None = None,
    version: str = "lineproof-v1",
) -> dict:
    root = artifacts_dir or ARTIFACTS_DIR
    root.mkdir(parents=True, exist_ok=True)
    pred = wf["predictions"]
    metrics, calibration = compute_metrics(pred)
    strategies = run_paper_strategies(pred)

    metrics_path = root / "models" / "folds.joblib"
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(wf["models"], metrics_path)

    matches_path = root / "matches.json"
    export_ui_matches(pred, matches_path)

    backtest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "version": version,
        "methodology": {
            "walk_forward": True,
            "seasons_evaluated": sorted(pred["season"].astype(str).unique().tolist()),
            "leagues": list(LEAGUES.keys()),
            "market_benchmark": "Pinnacle closing no-vig (multiplicative), average closing fallback",
            "paper_strategy": "Model edge vs Pinnacle opening; Pinnacle closing for CLV; AH CLV only when line unchanged",
            "strategy_thresholds": STRATEGY_THRESHOLDS,
            "notes": [
                "No odds or closing information enters model features.",
                "Weights, calibration and AH isotonic fit only on the validation season immediately before each test season.",
                "All markets evaluated on identical matched rows for model vs market comparisons.",
            ],
        },
        "folds": wf["fold_info"],
        "metrics": metrics,
        "calibration": calibration,
        "strategies": strategies,
        "j1_external": j1_result,
    }
    (root / "backtest.json").write_text(json.dumps(backtest, indent=2), encoding="utf-8")
    return backtest


if __name__ == "__main__":
    from .pipeline import run_training_pipeline

    run_training_pipeline()
