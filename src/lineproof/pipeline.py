"""End-to-end training, backtesting, monitoring and artifact generation."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .backtest import run_j1_external, run_walk_forward, write_backtest_artifacts
from .config import ARTIFACTS_DIR, PROCESSED_DIR, REPORTS_DIR
from .data import ensure_datasets
from .features import FEATURE_COLUMNS, build_features
from .registry import evaluate_promotion, sha256_file, write_registry


def jsonable(value: Any) -> Any:
    """Recursively convert numpy/pandas/non-finite values to strict JSON."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, Path):
        return str(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, allow_nan=False), encoding="utf-8")


def load_feature_frames(force: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load cached feature frames, rebuilding when raw/processed data changed."""
    matches, j1 = ensure_datasets()
    cache_m = PROCESSED_DIR / "matches_features.pkl"
    cache_j = PROCESSED_DIR / "j1_features.pkl"
    if force or not cache_m.exists():
        matches_features = build_features(matches)
        matches_features.to_pickle(cache_m)
    else:
        matches_features = pd.read_pickle(cache_m)
    if force or not cache_j.exists():
        j1_features = build_features(j1)
        j1_features.to_pickle(cache_j)
    else:
        j1_features = pd.read_pickle(cache_j)
    return matches_features, j1_features


def _psi(reference: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    ref = reference[np.isfinite(reference)]
    act = actual[np.isfinite(actual)]
    if len(ref) < 20 or len(act) < 20:
        return 0.0
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    ref_counts, _ = np.histogram(ref, bins=edges)
    act_counts, _ = np.histogram(act, bins=edges)
    ref_pct = np.clip(ref_counts / max(len(ref), 1), 1e-6, None)
    act_pct = np.clip(act_counts / max(len(act), 1), 1e-6, None)
    return float(np.sum((act_pct - ref_pct) * np.log(act_pct / ref_pct)))


def build_monitoring(
    features: pd.DataFrame,
    backtest: dict,
    model_path: Path,
) -> dict:
    ref = features[features["season"].astype(str).isin(["2019-20", "2020-21", "2021-22"])]
    recent = features[features["season"].astype(str) == "2024-25"]
    drift = {}
    for col in ["elo_diff", "form5_points_home", "form5_points_away", "rest_days_home", "glicko_diff"]:
        value = _psi(ref[col].to_numpy(float), recent[col].to_numpy(float))
        drift[col] = {"psi": value, "status": "watch" if value >= 0.25 else "stable"}
    lam_ref = ref[["home_goals", "away_goals"]].sum(axis=1).to_numpy(float)
    lam_recent = recent[["home_goals", "away_goals"]].sum(axis=1).to_numpy(float)
    drift["total_goals"] = {"psi": _psi(lam_ref, lam_recent), "status": "stable"}
    for key, item in drift.items():
        if key == "total_goals":
            item["status"] = "watch" if item["psi"] >= 0.25 else "stable"

    ece_by_season = {}
    cal = backtest.get("calibration", {})
    for season, block in backtest["metrics"]["1x2"]["by_season"].items():
        ece_by_season[season] = {
            "1x2_ece_market": block["market"].get("ece"),
            "1x2_log_loss_model": block["model"].get("log_loss"),
            "1x2_log_loss_market": block["market"].get("log_loss"),
        }
    alerts = []
    for name, item in drift.items():
        if item["status"] == "watch":
            alerts.append(f"Feature drift watch: {name} PSI={item['psi']:.3f}")
    for season, item in ece_by_season.items():
        if item["1x2_ece_market"] is not None and item["1x2_ece_market"] > 0.06:
            alerts.append(f"Calibration watch: 1X2 ECE {item['1x2_ece_market']:.3f} in {season}")
    coverage = {
        str(k): int(v) for k, v in features.groupby("season").size().items()
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_window": ["2019-20", "2020-21", "2021-22"],
        "recent_window": "2024-25",
        "feature_drift": drift,
        "calibration_by_season": ece_by_season,
        "alerts": alerts,
        "coverage_by_season": coverage,
        "model_artifact": {"path": "models/folds.joblib", "sha256": sha256_file(model_path) if model_path.exists() else None},
    }


def run_training_pipeline(
    force_features: bool = False,
    skip_j1: bool = False,
    seed: int = 7,
    version: str = "lineproof-v1",
) -> dict:
    print("Loading datasets and building features...", flush=True)
    features, j1_features = load_feature_frames(force=force_features)
    print(f"  features={features.shape} j1={j1_features.shape}", flush=True)

    print("Running 3-season walk-forward backtest...", flush=True)
    wf = run_walk_forward(features, seed=seed, version=version)
    j1_result = None
    if not skip_j1:
        print("Running J1 League external validation...", flush=True)
        j1_result = run_j1_external(j1_features, seed=seed, version="lineproof-j1-v1")
    backtest = write_backtest_artifacts(wf, j1_result=j1_result, version=version)

    # Registry: register v1 as champion if it passes the gate (or if registry is empty).
    registry_path = ARTIFACTS_DIR / "registry" / "index.json"
    existing = json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"models": []}
    champion = next((m for m in existing.get("models", []) if m.get("status") == "champion"), None)
    block = backtest["metrics"]["1x2"]
    candidate = {
        "version": version,
        "metrics": {"log_loss": block["model_vs_market"]["log_loss"], "ece": backtest["calibration"]["1x2"]["ece"]},
        "metric_scope": "walk-forward test 2022-23..2024-25; 1X2 log loss vs market-matched rows, ECE all rows",
        "artifact": "models/folds.joblib",
        "artifact_sha256": sha256_file(ARTIFACTS_DIR / "models" / "folds.joblib"),
        "folds": [f["test_season"] for f in wf["fold_info"]],
        "weights": {f["test_season"]: {"1x2": f["weights_1x2"], "ou25": f["weights_ou25"]} for f in wf["fold_info"]},
    }
    gate = evaluate_promotion(candidate, champion)
    candidate["gate"] = gate
    registry = write_registry(registry_path, candidate, status="champion" if gate["promote"] else "challenger")
    print(f"  registry: promote={gate['promote']} reasons={gate['reasons']}", flush=True)

    monitoring = build_monitoring(features, backtest, ARTIFACTS_DIR / "models" / "folds.joblib")
    write_json(ARTIFACTS_DIR / "monitoring.json", monitoring)

    # Persist a readable summary for the repository docs.
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "version": version,
        "generated_at": backtest["generated_at"],
        "highlights": {
            market: {
                "model_log_loss": backtest["metrics"][market]["model_vs_market"].get("log_loss"),
                "market_log_loss": backtest["metrics"][market]["market"].get("log_loss"),
                "model_brier": backtest["metrics"][market]["model_vs_market"].get("brier"),
                "market_brier": backtest["metrics"][market]["market"].get("brier"),
                "model_ece": backtest["metrics"][market]["model_vs_market"].get("ece"),
                "market_ece": backtest["metrics"][market]["market"].get("ece"),
                "n_market": backtest["metrics"][market]["n_market"],
            }
            for market in ("1x2", "ou25", "ah")
        },
        "strategies": {k: v for k, v in backtest["strategies"].items() if k != "thresholds"},
        "j1_external": None if not j1_result else {
            "model_log_loss": j1_result["1x2"]["model_vs_market"]["log_loss"],
            "market_log_loss": j1_result["1x2"]["market"]["log_loss"],
            "model_ece": j1_result["1x2"]["model_vs_market"]["ece"],
            "n": j1_result["1x2"]["n_market"],
        },
    }
    write_json(REPORTS_DIR / "summary.json", summary)
    print(json.dumps(jsonable(summary["highlights"]), indent=2))
    return jsonable({"backtest": backtest, "monitoring": monitoring, "summary": summary, "registry": registry})


if __name__ == "__main__":
    run_training_pipeline()
