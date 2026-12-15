"""Probability models: Dixon-Coles, logistic, LightGBM, blending and calibration."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import factorial
from typing import Any

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from scipy.optimize import minimize, minimize_scalar
from scipy.special import expit
from scipy.stats import poisson
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .features import FEATURE_COLUMNS
from .odds import asian_handicap_settlement

DC_FEATURES = ["lambda_home", "lambda_away", "dc_home", "dc_draw", "dc_away", "dc_over25"]
ENGINEERED_FEATURES = FEATURE_COLUMNS + DC_FEATURES
RESULT_ORDER = ["H", "D", "A"]
MAX_GOALS = 10


def score_matrix(lambda_home: float, lambda_away: float, rho: float = 0.0, max_goals: int = MAX_GOALS) -> np.ndarray:
    """Dixon-Coles score probability matrix (rows = home goals, cols = away goals)."""
    lh = float(np.clip(lambda_home, 1e-6, 20.0))
    la = float(np.clip(lambda_away, 1e-6, 20.0))
    goals = np.arange(max_goals + 1)
    mat = np.outer(poisson.pmf(goals, lh), poisson.pmf(goals, la))
    rho = float(np.clip(rho, -0.2, 0.2))
    mat[0, 0] *= max(1e-6, 1.0 - lh * la * rho)
    mat[0, 1] *= max(1e-6, 1.0 + lh * rho)
    mat[1, 0] *= max(1e-6, 1.0 + la * rho)
    mat[1, 1] *= max(1e-6, 1.0 - rho)
    mat = np.clip(mat, 0.0, None)
    return mat / mat.sum()


def matrix_market_probs(mat: np.ndarray) -> dict[str, float]:
    home = float(np.tril(mat, -1).sum())
    draw = float(np.trace(mat))
    away = float(np.triu(mat, 1).sum())
    total_goals = np.add.outer(np.arange(mat.shape[0]), np.arange(mat.shape[1]))
    over25 = float(mat[total_goals >= 3].sum())
    return {"home": home, "draw": draw, "away": away, "over25": over25, "under25": 1.0 - over25}


def _ah_active_outcome(margin: float) -> tuple[int | None, str]:
    """Return (active outcome 1 home / 0 away / None push, settlement label) from home margin."""
    if margin >= 0.5:
        return 1, "win"
    if abs(margin - 0.25) < 1e-9:
        return 1, "half_win"
    if abs(margin) < 1e-9:
        return None, "push"
    if abs(margin + 0.25) < 1e-9:
        return 0, "half_loss"
    return 0, "loss"


def asian_handicap_effective_prob(mat: np.ndarray, line: float) -> float:
    """Home effective cover probability (push mass excluded; 0.5 if fully degenerate)."""
    rows, cols = mat.shape
    home_effective = 0.0
    away_effective = 0.0
    for hg in range(rows):
        for ag in range(cols):
            p = float(mat[hg, ag])
            if p == 0.0:
                continue
            outcome, _ = _ah_active_outcome((hg + line) - ag)
            if outcome == 1:
                home_effective += p
            elif outcome == 0:
                away_effective += p
    denom = home_effective + away_effective
    if denom <= 1e-15:
        return 0.5
    return float(home_effective / denom)


def _dc_arrays(dc_model: dict, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, float]]:
    """Return lambdas, rho and score grids for each row of df."""
    n = len(df)
    lh = np.empty(n)
    la = np.empty(n)
    rho = np.empty(n)
    grids: list[np.ndarray] = [None] * n  # type: ignore[list-item]
    keys = list(zip(df["league"].astype(str), df["home_team"].astype(str), df["away_team"].astype(str)))
    cache: dict[tuple[str, str, str], tuple[float, float, float, np.ndarray]] = {}
    for i, key in enumerate(keys):
        if key not in cache:
            league, home, away = key
            info = dc_model["leagues"].get(league)
            if info is None:
                cache[key] = (1.35, 1.1, 0.0, score_matrix(1.35, 1.1, 0.0))
            else:
                teams = info["teams"]
                ha, hd = teams.get(home, (0.0, 0.0))
                aa, ad = teams.get(away, (0.0, 0.0))
                adv = float(info["home_adv"])
                r = float(info["rho"])
                l_h = float(np.clip(np.exp(ha + ad + adv), 0.05, 6.0))
                l_a = float(np.clip(np.exp(aa + hd), 0.05, 6.0))
                cache[key] = (l_h, l_a, r, score_matrix(l_h, l_a, r))
        v = cache[key]
        lh[i], la[i], rho[i], grids[i] = v
    return lh, la, rho, grids  # type: ignore[return-value]


def _dc_probs_from_grids(grids: list[np.ndarray]) -> np.ndarray:
    out = np.empty((len(grids), 3))
    for i, mat in enumerate(grids):
        p = matrix_market_probs(mat)
        out[i] = (p["home"], p["draw"], p["away"])
    return out


def _dc_ou_from_grids(grids: list[np.ndarray]) -> np.ndarray:
    out = np.empty(len(grids))
    for i, mat in enumerate(grids):
        out[i] = matrix_market_probs(mat)["over25"]
    return out


def _team_xy(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    x = df["home_goals"].to_numpy(dtype=float)
    y = df["away_goals"].to_numpy(dtype=float)
    return x, y, x, y


def fit_dixon_coles(
    matches: pd.DataFrame,
    reference_date: pd.Timestamp | None = None,
    xi: float = 0.0018,
    l2: float = 0.05,
    maxiter: int = 250,
) -> dict:
    """Fit a time-decayed Dixon-Coles model independently per league."""
    df = matches.copy()
    df["date"] = pd.to_datetime(df["date"])
    ref = pd.Timestamp(reference_date) if reference_date is not None else df["date"].max() + pd.Timedelta(days=1)
    leagues: dict[str, dict[str, Any]] = {}
    for league, sub in df.groupby("league"):
        teams = sorted(set(sub["home_team"].astype(str)) | set(sub["away_team"].astype(str)))
        index = {team: i for i, team in enumerate(teams)}
        hi = sub["home_team"].astype(str).map(index).to_numpy()
        ai = sub["away_team"].astype(str).map(index).to_numpy()
        hg = sub["home_goals"].to_numpy(dtype=float)
        ag = sub["away_goals"].to_numpy(dtype=float)
        days = np.clip((ref - sub["date"]).dt.days.to_numpy(dtype=float), 0.0, None)
        weights = np.exp(-xi * days)
        weights = weights / weights.mean()
        n = len(teams)

        def nll(params: np.ndarray) -> float:
            attack = params[:n]
            defence = params[n:2 * n]
            gamma = params[2 * n]
            rho = params[2 * n + 1]
            lh = np.exp(np.clip(attack[hi] + defence[ai] + gamma, -10.0, 5.0))
            la = np.exp(np.clip(attack[ai] + defence[hi], -10.0, 5.0))
            tau = np.ones_like(hg)
            m00 = (hg == 0) & (ag == 0)
            m01 = (hg == 0) & (ag == 1)
            m10 = (hg == 1) & (ag == 0)
            m11 = (hg == 1) & (ag == 1)
            tau[m00] = 1.0 - lh[m00] * la[m00] * rho
            tau[m01] = 1.0 + lh[m01] * rho
            tau[m10] = 1.0 + la[m10] * rho
            tau[m11] = 1.0 - rho
            if np.any(tau <= 1e-6):
                return 1e12
            loglik = hg * np.log(lh) - lh + ag * np.log(la) - la + np.log(tau)
            penalty = l2 * float(np.sum(attack**2) + np.sum(defence**2))
            return float(-np.sum(weights * loglik) + penalty)

        x0 = np.zeros(2 * n + 2)
        x0[2 * n] = 0.25
        bounds = [(-2.5, 2.5)] * (2 * n) + [(0.0, 0.8), (-0.15, 0.15)]
        res = minimize(nll, x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": maxiter})
        p = res.x
        leagues[str(league)] = {
            "teams": {team: (float(p[i]), float(p[n + i])) for i, team in enumerate(teams)},
            "home_adv": float(p[2 * n]),
            "rho": float(p[2 * n + 1]),
            "converged": bool(res.success),
        }
    return {"leagues": leagues, "xi": xi, "l2": l2, "reference_date": str(ref.date())}


def predict_lambdas(dc_model: dict, league: str, home_team: str, away_team: str) -> tuple[float, float]:
    info = dc_model["leagues"].get(league)
    if info is None:
        return 1.35, 1.10
    teams = info["teams"]
    ha, hd = teams.get(home_team, (0.0, 0.0))
    aa, ad = teams.get(away_team, (0.0, 0.0))
    lh = float(np.clip(np.exp(ha + ad + info["home_adv"]), 0.05, 6.0))
    la = float(np.clip(np.exp(aa + hd), 0.05, 6.0))
    return lh, la


def _feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    x = df[FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce").astype(float)
    x = x.replace([np.inf, -np.inf], np.nan)
    return x


def _engineered(model: "FoldModel", df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray, list[np.ndarray]]:
    lh, la, rho, grids = _dc_arrays(model.dc, df)
    dc_probs = _dc_probs_from_grids(grids)
    dc_ou = _dc_ou_from_grids(grids)
    x = _feature_matrix(df)
    x["lambda_home"] = lh
    x["lambda_away"] = la
    x["dc_home"] = dc_probs[:, 0]
    x["dc_draw"] = dc_probs[:, 1]
    x["dc_away"] = dc_probs[:, 2]
    x["dc_over25"] = dc_ou
    return x[ENGINEERED_FEATURES], lh, la, rho, grids


def _result_index(series: pd.Series) -> np.ndarray:
    mapping = {"H": 0, "D": 1, "A": 2}
    return series.map(mapping).to_numpy(dtype=int)


def _over_target(df: pd.DataFrame) -> np.ndarray:
    return ((df["home_goals"] + df["away_goals"]) > 2.5).to_numpy(dtype=int)


def _fit_blend_weights_3(components: list[np.ndarray], y: np.ndarray) -> tuple[float, float, float]:
    best = (1.0, 0.0, 0.0)
    best_loss = float("inf")
    for i in range(21):
        for j in range(21 - i):
            k = 20 - i - j
            w = (i / 20.0, j / 20.0, k / 20.0)
            p = w[0] * components[0] + w[1] * components[1] + w[2] * components[2]
            loss = log_loss(y, np.clip(p, 1e-12, 1.0), labels=[0, 1, 2])
            if loss < best_loss - 1e-12:
                best_loss, best = loss, w
    return best


def _fit_blend_weight_2(components: list[np.ndarray], y: np.ndarray) -> tuple[float, float]:
    best_w, best_loss = 1.0, float("inf")
    for i in range(21):
        w = i / 20.0
        p = w * components[0] + (1.0 - w) * components[1]
        loss = log_loss(y, np.clip(p, 1e-12, 1.0 - 1e-12), labels=[0, 1])
        if loss < best_loss - 1e-12:
            best_loss, best_w = loss, w
    return best_w, 1.0 - best_w


def _apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    z = np.log(np.clip(probs, 1e-12, 1.0)) / temperature
    z -= z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def _fit_temperature(probs: np.ndarray, y: np.ndarray) -> float:
    def objective(t: float) -> float:
        return float(log_loss(y, _apply_temperature(probs, t), labels=[0, 1, 2]))

    res = minimize_scalar(objective, bounds=(0.5, 2.0), method="bounded")
    return float(res.x)


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-7, 1.0 - 1e-7)
    return np.log(p / (1.0 - p))


def _fit_platt(p: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    if len(np.unique(y)) < 2:
        return 1.0, 0.0
    x = _logit(p)
    y_f = y.astype(float)

    def objective(params: np.ndarray) -> float:
        z = params[0] * x + params[1]
        # numerically stable binary log-loss
        return float(np.sum(np.logaddexp(0.0, z) - y_f * z))

    res = minimize(objective, np.array([1.0, 0.0]), method="L-BFGS-B")
    return float(res.x[0]), float(res.x[1])


def _apply_platt(p: np.ndarray, params: tuple[float, float]) -> np.ndarray:
    a, b = params
    return expit(a * _logit(p) + b)


@dataclass
class FoldModel:
    dc: dict
    logistic: Pipeline
    lgbm_1x2: LGBMClassifier
    lgbm_ou: LGBMClassifier
    weights_1x2: tuple[float, float, float]
    weights_ou: tuple[float, float]
    temp_1x2: float
    platt_ou: tuple[float, float]
    ah_isotonic: Any | None
    seed: int
    version: str = "lineproof-v1"
    metadata: dict = field(default_factory=dict)


def _ah_line_for_calibration(df: pd.DataFrame) -> np.ndarray:
    close = pd.to_numeric(df.get("ah_line_close"), errors="coerce") if "ah_line_close" in df else pd.Series(np.nan, index=df.index)
    open_ = pd.to_numeric(df.get("ah_line_open"), errors="coerce") if "ah_line_open" in df else pd.Series(np.nan, index=df.index)
    return close.fillna(open_).to_numpy(dtype=float)


def _ah_target_from_row(line: float, hg: int, ag: int) -> int | None:
    outcome, _ = _ah_active_outcome((hg + line) - ag)
    return outcome


def _fit_ah_isotonic(dc_model: dict, val_df: pd.DataFrame) -> IsotonicRegression | None:
    lines = _ah_line_for_calibration(val_df)
    mask = np.isfinite(lines)
    if mask.sum() < 10:
        return None
    sub = val_df.loc[mask].reset_index(drop=True)
    lines_ok = lines[mask]
    _, _, _, grids = _dc_arrays(dc_model, sub)
    raw = np.array([asian_handicap_effective_prob(grids[i], float(lines_ok[i])) for i in range(len(sub))])
    targets = []
    keep = []
    for i, row in sub.iterrows():
        outcome = _ah_target_from_row(float(lines_ok[i]), int(row["home_goals"]), int(row["away_goals"]))
        if outcome is None:
            keep.append(False)
        else:
            keep.append(True)
            targets.append(outcome)
    keep_arr = np.array(keep, dtype=bool)
    if keep_arr.sum() < 10 or len(set(targets)) < 2:
        return None
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.005, y_max=0.995)
    iso.fit(raw[keep_arr], np.array(targets, dtype=float))
    return iso


def fit_fold_model(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    seed: int = 7,
    version: str = "lineproof-v1",
    n_estimators_1x2: int = 220,
    n_estimators_ou: int = 180,
) -> FoldModel:
    """Fit component models on train, choose pool weights and calibrators on validation."""
    dc = fit_dixon_coles(train_df, reference_date=val_df["date"].min())

    def engineered(frame: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
        lh, la, _, grids = _dc_arrays(dc, frame)
        probs = _dc_probs_from_grids(grids)
        ou = _dc_ou_from_grids(grids)
        x = _feature_matrix(frame).copy()
        x["lambda_home"] = lh
        x["lambda_away"] = la
        x[["dc_home", "dc_draw", "dc_away"]] = probs
        x["dc_over25"] = ou
        return x[ENGINEERED_FEATURES], probs, ou

    x_train, train_dc, train_dc_ou = engineered(train_df)
    x_val, val_dc, val_dc_ou = engineered(val_df)

    y_train = _result_index(train_df["result"])
    y_val = _result_index(val_df["result"])
    y_train_ou = _over_target(train_df)
    y_val_ou = _over_target(val_df)

    logistic = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=3000)),
    ])
    logistic.fit(x_train, y_train)
    log_val = logistic.predict_proba(x_val)

    common = dict(
        n_estimators=n_estimators_1x2, learning_rate=0.03, num_leaves=15, min_child_samples=40,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
        random_state=seed, n_jobs=1, verbose=-1,
    )
    lgbm_1x2 = LGBMClassifier(objective="multiclass", num_class=3, **common)
    lgbm_1x2.fit(x_train, y_train)
    lgb_val = lgbm_1x2.predict_proba(x_val)

    lgbm_ou = LGBMClassifier(objective="binary", n_estimators=n_estimators_ou, learning_rate=0.03,
                           num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, reg_lambda=1.0, random_state=seed, n_jobs=1, verbose=-1)
    lgbm_ou.fit(x_train, y_train_ou)
    lgb_val_ou = lgbm_ou.predict_proba(x_val)[:, 1]

    w_1x2 = _fit_blend_weights_3([val_dc, log_val, lgb_val], y_val)
    blended_val = w_1x2[0] * val_dc + w_1x2[1] * log_val + w_1x2[2] * lgb_val
    temp = _fit_temperature(blended_val, y_val)

    w_ou = _fit_blend_weight_2([val_dc_ou, lgb_val_ou], y_val_ou)
    blended_ou_val = w_ou[0] * val_dc_ou + w_ou[1] * lgb_val_ou
    platt_ou = _fit_platt(blended_ou_val, y_val_ou)

    ah_iso = _fit_ah_isotonic(dc, val_df)

    return FoldModel(
        dc=dc, logistic=logistic, lgbm_1x2=lgbm_1x2, lgbm_ou=lgbm_ou,
        weights_1x2=w_1x2, weights_ou=w_ou, temp_1x2=temp, platt_ou=platt_ou,
        ah_isotonic=ah_iso, seed=seed, version=version,
        metadata={
            "train_rows": int(len(train_df)), "validation_rows": int(len(val_df)),
            "dc_reference_date": dc["reference_date"],
        },
    )


def predict_frame(model: FoldModel, df: pd.DataFrame) -> pd.DataFrame:
    """Predict calibrated 1X2 and O/U probabilities plus component diagnostics."""
    if len(df) == 0:
        return pd.DataFrame(columns=[
            "dc_home", "dc_draw", "dc_away", "dc_over25", "log_home", "log_draw", "log_away",
            "lgb_home", "lgb_draw", "lgb_away", "lgb_over25", "p_home", "p_draw", "p_away",
            "ou_over", "ou_under", "lambda_home", "lambda_away", "dc_rho",
        ])
    x, lh, la, rho, grids = _engineered(model, df)
    dc = _dc_probs_from_grids(grids)
    dc_ou = _dc_ou_from_grids(grids)
    log_p = model.logistic.predict_proba(x)
    lgb_p = model.lgbm_1x2.predict_proba(x)
    lgb_ou = model.lgbm_ou.predict_proba(x)[:, 1]

    w = model.weights_1x2
    blended = w[0] * dc + w[1] * log_p + w[2] * lgb_p
    calibrated = _apply_temperature(blended, model.temp_1x2)
    wou = model.weights_ou
    ou_raw = wou[0] * dc_ou + wou[1] * lgb_ou
    ou_cal = _apply_platt(ou_raw, model.platt_ou)

    return pd.DataFrame({
        "dc_home": dc[:, 0], "dc_draw": dc[:, 1], "dc_away": dc[:, 2], "dc_over25": dc_ou,
        "log_home": log_p[:, 0], "log_draw": log_p[:, 1], "log_away": log_p[:, 2],
        "lgb_home": lgb_p[:, 0], "lgb_draw": lgb_p[:, 1], "lgb_away": lgb_p[:, 2], "lgb_over25": lgb_ou,
        "p_home": calibrated[:, 0], "p_draw": calibrated[:, 1], "p_away": calibrated[:, 2],
        "ou_over": ou_cal, "ou_under": 1.0 - ou_cal,
        "lambda_home": lh, "lambda_away": la, "dc_rho": rho,
    }, index=df.index)


def predict_ah_raw(model: FoldModel, df: pd.DataFrame, lines: np.ndarray) -> np.ndarray:
    lines = np.asarray(lines, dtype=float)
    _, _, _, grids = _dc_arrays(model.dc, df)
    raw = np.full(len(df), 0.5)
    for i, line in enumerate(lines):
        if np.isfinite(line):
            raw[i] = asian_handicap_effective_prob(grids[i], float(line))
    return raw


def predict_ah_home_prob(model: FoldModel, df: pd.DataFrame, lines: np.ndarray) -> np.ndarray:
    """Calibrated effective home cover probability for each row and AH line."""
    raw = predict_ah_raw(model, df, lines)
    if model.ah_isotonic is not None:
        return np.clip(model.ah_isotonic.predict(raw), 0.001, 0.999)
    return np.clip(raw, 0.005, 0.995)
