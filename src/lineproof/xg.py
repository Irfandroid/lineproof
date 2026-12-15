"""StatsBomb shot xG model: data ingestion, feature extraction, training and evaluation."""

from __future__ import annotations

import concurrent.futures
import json
import math
import time
import urllib.request
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .config import ARTIFACTS_DIR, RAW_DIR, STATSBOMB_BASE, STATSBOMB_XG_COMPS
from .evaluation import binary_metrics, reliability_bins

XG_FEATURES = [
    "distance", "angle", "log_distance", "header", "right_foot", "left_foot",
    "first_time", "under_pressure", "is_penalty", "is_free_kick", "is_corner",
    "is_open_play", "is_volley",
]
GOAL_X, GOAL_Y = 120.0, 40.0
POST_A_Y, POST_B_Y = 36.0, 44.0


def shot_features(event: dict) -> dict | None:
    """Extract geometric/context features from a StatsBomb shot event."""
    if event.get("type", {}).get("name") != "Shot":
        return None
    shot = event.get("shot") or {}
    loc = event.get("location") or shot.get("location") or [108.0, 40.0]
    try:
        x, y = float(loc[0]), float(loc[1])
    except (TypeError, ValueError, IndexError):
        x, y = 108.0, 40.0
    distance = math.hypot(GOAL_X - x, GOAL_Y - y)
    if x >= GOAL_X:
        angle = 0.0
    else:
        a1 = math.atan2(POST_A_Y - y, GOAL_X - x)
        a2 = math.atan2(POST_B_Y - y, GOAL_X - x)
        angle = abs(a2 - a1)
    body = (shot.get("body_part") or {}).get("name") or ""
    stype = (shot.get("type") or {}).get("name") or ""
    technique = (shot.get("technique") or {}).get("name") or ""
    outcome = (shot.get("outcome") or {}).get("name") or ""
    try:
        sb_xg = float(shot.get("statsbomb_xg"))
    except (TypeError, ValueError):
        sb_xg = float("nan")
    return {
        "distance": distance,
        "angle": float(angle),
        "log_distance": math.log1p(distance),
        "header": 1.0 if body == "Head" else 0.0,
        "right_foot": 1.0 if body == "Right Foot" else 0.0,
        "left_foot": 1.0 if body == "Left Foot" else 0.0,
        "first_time": 1.0 if shot.get("first_time") else 0.0,
        "under_pressure": 1.0 if event.get("under_pressure") else 0.0,
        "is_penalty": 1.0 if stype == "Penalty" else 0.0,
        "is_free_kick": 1.0 if stype == "Free Kick" else 0.0,
        "is_corner": 1.0 if stype == "Corner" else 0.0,
        "is_open_play": 1.0 if stype == "Open Play" else 0.0,
        "is_volley": 1.0 if technique in ("Volley", "Half Volley") else 0.0,
        "target": 1 if outcome == "Goal" else 0,
        "statsbomb_xg": sb_xg,
        "minute": int(event.get("minute", 0) or 0),
        "second": int(event.get("second", 0) or 0),
        "team": ((event.get("team") or {}).get("name") or ""),
        "player": ((event.get("player") or {}).get("name") or ""),
    }


def _download(url: str, path: Path, retries: int = 3) -> bytes:
    if path.exists() and path.stat().st_size > 10:
        return path.read_bytes()
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lineproof-research/0.1"})
            data = urllib.request.urlopen(req, timeout=45).read()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return data
        except Exception as exc:  # pragma: no cover - network retry path
            last_error = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Failed to download {url}: {last_error}")


def fetch_statsbomb(
    raw_dir: Path | None = None,
    comps: list[dict] | None = None,
    force: bool = False,
) -> Path:
    root = raw_dir or (RAW_DIR / "statsbomb")
    comps = comps or STATSBOMB_XG_COMPS
    matches_dir = root / "matches"
    events_dir = root / "events"
    matches_dir.mkdir(parents=True, exist_ok=True)
    events_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[int, Path]] = []
    for comp in comps:
        cid, sid = comp["competition_id"], comp["season_id"]
        matches_path = matches_dir / f"{cid}_{sid}.json"
        if force and matches_path.exists():
            matches_path.unlink()
        data = _download(f"{STATSBOMB_BASE}/matches/{cid}/{sid}.json", matches_path)
        matches = json.loads(data.decode("utf-8"))
        for match in matches:
            jobs.append((match["match_id"], events_dir / f"{match['match_id']}.json"))

    def worker(job: tuple[int, Path]) -> None:
        match_id, path = job
        if force and path.exists():
            path.unlink()
        _download(f"{STATSBOMB_BASE}/events/{match_id}.json", path)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, jobs))
    return root


def load_shot_dataset(raw_dir: Path | None = None) -> pd.DataFrame:
    root = raw_dir or (RAW_DIR / "statsbomb")
    match_meta: dict[int, dict] = {}
    for path in sorted((root / "matches").glob("*.json")):
        for match in json.loads(path.read_text(encoding="utf-8")):
            match_meta[int(match["match_id"])] = {
                "competition": f"{match.get('competition', {}).get('competition_name', '')} {match.get('season', {}).get('season_name', '')}".strip(),
                "match_date": match.get("match_date"),
                "home_team": match.get("home_team", {}).get("home_team_name"),
                "away_team": match.get("away_team", {}).get("away_team_name"),
            }
    rows = []
    for path in sorted((root / "events").glob("*.json")):
        try:
            match_id = int(path.stem)
        except ValueError:
            continue
        meta = match_meta.get(match_id, {})
        events = json.loads(path.read_text(encoding="utf-8"))
        for event in events:
            feats = shot_features(event)
            if feats is None or not np.isfinite(feats["statsbomb_xg"]):
                continue
            feats["match_id"] = str(match_id)
            feats.update(meta)
            rows.append(feats)
    return pd.DataFrame(rows)


def predict_xg(pipeline: Pipeline, shots: pd.DataFrame) -> np.ndarray:
    x = shots[XG_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    return pipeline.predict_proba(x[XG_FEATURES])[:, 1]


def train_xg_model(shots: pd.DataFrame, seed: int = 42) -> dict:
    """Train a calibrated logistic xG model on a match-grouped holdout."""
    df = shots.dropna(subset=["target", "statsbomb_xg"]).reset_index(drop=True)
    x = df[XG_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    y = df["target"].to_numpy(dtype=int)
    groups = df["match_id"].astype(str).to_numpy()
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    train_idx, test_idx = next(splitter.split(x, y, groups))
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(max_iter=2000, solver="lbfgs")),
    ])
    pipeline.fit(x.iloc[train_idx], y[train_idx])
    p_test = pipeline.predict_proba(x.iloc[test_idx])[:, 1]
    y_test = y[test_idx]
    sb = np.clip(df["statsbomb_xg"].to_numpy(dtype=float)[test_idx], 1e-6, 1 - 1e-6)
    model_metrics = binary_metrics(y_test, p_test)
    sb_metrics = binary_metrics(y_test, sb)
    try:
        model_metrics["auc"] = float(roc_auc_score(y_test, p_test))
        sb_metrics["auc"] = float(roc_auc_score(y_test, sb))
    except ValueError:
        model_metrics["auc"] = None
        sb_metrics["auc"] = None
    clf = pipeline.named_steps["clf"]
    coefficients = [
        {"feature": name, "coef": float(c)} for name, c in zip(XG_FEATURES, clf.coef_[0])
    ]
    return {
        "seed": seed,
        "n_shots": int(len(df)),
        "n_matches": int(df["match_id"].nunique()),
        "n_train": int(len(train_idx)),
        "n_test": int(len(test_idx)),
        "metrics": {"model": model_metrics, "statsbomb": sb_metrics},
        "calibration": {"model": reliability_bins(y_test, p_test), "statsbomb": reliability_bins(y_test, sb)},
        "coefficients": coefficients,
        "intercept": float(clf.intercept_[0]),
        "features": XG_FEATURES,
        "avg_prediction_test": float(np.mean(p_test)),
        "avg_statsbomb_test": float(np.mean(sb)),
        "pipeline": pipeline,
    }


def run_xg_pipeline(raw_dir: Path | None = None, artifacts_dir: Path | None = None, seed: int = 42) -> dict:
    from .pipeline import jsonable, write_json

    root = raw_dir or (RAW_DIR / "statsbomb")
    out_dir = artifacts_dir or ARTIFACTS_DIR
    if not (root / "events").exists() or not list((root / "events").glob("*.json")):
        fetch_statsbomb(root)
    shots = load_shot_dataset(root)
    result = train_xg_model(shots, seed=seed)
    pipeline = result.pop("pipeline")
    model_path = out_dir / "models" / "xg_model.joblib"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipeline, "features": XG_FEATURES}, model_path)
    payload = dict(result)
    payload["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    payload["model_artifact"] = "models/xg_model.joblib"
    payload["data_source"] = "StatsBomb Open Data (Ligue 1 2022/23, FIFA World Cup 2022, UEFA Euro 2024)"
    write_json(out_dir / "xg.json", payload)
    return jsonable(payload)
