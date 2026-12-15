import numpy as np
import pandas as pd
import pytest

from lineproof.xg import XG_FEATURES, shot_features, train_xg_model


def shot_event(**overrides):
    shot = {
        "statsbomb_xg": 0.25, "outcome": {"name": "Goal"},
        "body_part": {"name": "Right Foot"}, "type": {"name": "Open Play"},
        "first_time": False, "technique": {"name": "Normal"},
    }
    shot.update(overrides.pop("shot", {}))
    event = {
        "type": {"name": "Shot"}, "location": [108.0, 40.0],
        "under_pressure": False, "minute": 10, "second": 5,
        "team": {"name": "A"}, "player": {"name": "P"}, "shot": shot,
    }
    event.update(overrides)
    return event


def test_shot_features_geometry_and_flags():
    feats = shot_features(shot_event())
    assert feats["target"] == 1
    assert feats["statsbomb_xg"] == pytest.approx(0.25)
    assert feats["distance"] == pytest.approx(12.0)
    assert feats["angle"] > 0
    assert feats["right_foot"] == 1.0 and feats["header"] == 0.0
    assert feats["is_open_play"] == 1.0 and feats["is_penalty"] == 0.0

    pen = shot_features(shot_event(location=[108.0, 40.0], shot={"type": {"name": "Penalty"}, "outcome": {"name": "Saved"}}, under_pressure=True))
    assert pen["target"] == 0
    assert pen["is_penalty"] == 1.0 and pen["is_open_play"] == 0.0
    header = shot_features(shot_event(shot={"body_part": {"name": "Head"}, "type": {"name": "Corner"}}))
    assert header["header"] == 1.0 and header["is_corner"] == 1.0
    assert shot_features({"type": {"name": "Pass"}}) is None


def test_train_xg_model_returns_metrics_and_valid_probabilities():
    rng = np.random.default_rng(0)
    rows = []
    for match in range(40):
        for k in range(8):
            dist = rng.uniform(5, 35)
            angle = rng.uniform(0.05, 0.8)
            is_pen = 1.0 if rng.random() < 0.05 else 0.0
            logit = 1.8 - 0.10 * dist + 0.9 * angle + 1.0 * is_pen
            p = 1 / (1 + np.exp(-logit))
            goal = int(rng.random() < p)
            rows.append({
                "match_id": f"m{match}", "distance": dist, "angle": angle,
                "log_distance": np.log1p(dist), "header": 0.0, "right_foot": 1.0,
                "left_foot": 0.0, "first_time": 0.0, "under_pressure": 0.0,
                "is_penalty": is_pen, "is_free_kick": 0.0, "is_corner": 0.0,
                "is_open_play": 1.0 - is_pen, "is_volley": 0.0,
                "target": goal, "statsbomb_xg": float(np.clip(p + rng.normal(0, 0.03), 0.01, 0.99)),
            })
    df = pd.DataFrame(rows)
    assert set(XG_FEATURES).issubset(df.columns)
    result = train_xg_model(df, seed=1)
    assert result["metrics"]["model"]["n"] > 0
    assert 0.5 < result["metrics"]["model"]["auc"] <= 1.0
    assert 0 <= result["metrics"]["model"]["brier"] <= 1
    assert result["metrics"]["model"]["brier"] <= 0.25
    assert "statsbomb" in result["metrics"]
    assert len(result["coefficients"]) == len(XG_FEATURES)
