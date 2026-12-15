import joblib
import numpy as np
import pandas as pd
import pytest

from lineproof.features import FEATURE_COLUMNS, build_features
from lineproof.models import (
    asian_handicap_effective_prob,
    fit_dixon_coles,
    fit_fold_model,
    matrix_market_probs,
    predict_frame,
    predict_ah_home_prob,
    score_matrix,
)


def test_score_matrix_is_a_normalized_distribution():
    mat = score_matrix(1.4, 1.1, rho=0.0, max_goals=10)
    assert mat.shape == (11, 11)
    assert (mat >= 0).all()
    assert mat.sum() == pytest.approx(1.0, abs=1e-12)
    probs = matrix_market_probs(mat)
    assert sum(probs[k] for k in ("home", "draw", "away")) == pytest.approx(1.0)
    assert probs["over25"] + probs["under25"] == pytest.approx(1.0)
    assert matrix_market_probs(score_matrix(2.2, 0.8))["home"] > matrix_market_probs(score_matrix(0.8, 2.2))["home"]


def test_dixon_coles_rho_changes_low_score_grid():
    plain = score_matrix(1.3, 1.1, rho=0.0)
    adjusted = score_matrix(1.3, 1.1, rho=0.12)
    assert adjusted[0, 0] != plain[0, 0]
    assert adjusted.sum() == pytest.approx(1.0, abs=1e-12)


def test_asian_handicap_effective_prob_matches_settlement_outcomes():
    home_win = np.zeros((11, 11))
    home_win[2, 0] = 1.0
    assert asian_handicap_effective_prob(home_win, -1.0) == pytest.approx(1.0)
    assert asian_handicap_effective_prob(home_win, -3.0) == pytest.approx(0.0)

    draw = np.zeros((11, 11))
    draw[1, 1] = 1.0
    assert asian_handicap_effective_prob(draw, -0.25) == pytest.approx(0.0)
    assert asian_handicap_effective_prob(draw, 0.25) == pytest.approx(1.0)
    assert asian_handicap_effective_prob(draw, 1.0) == pytest.approx(1.0)
    # Half-win at -0.25 when home wins by one: full active win.
    home_by_one = np.zeros((11, 11))
    home_by_one[1, 0] = 1.0
    assert asian_handicap_effective_prob(home_by_one, -0.25) == pytest.approx(1.0)
    # Push at -1 excluded from active probability.
    assert asian_handicap_effective_prob(home_by_one, -1.0) == pytest.approx(0.5)  # fallback safe? see below


def test_asian_handicap_effective_prob_probability_bounds_and_monotonicity():
    mat = score_matrix(1.5, 1.2)
    prev = 1.1
    for line in (-2.0, -1.5, -1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 1.0):
        prob = asian_handicap_effective_prob(mat, line)
        assert 0.0 <= prob <= 1.0
    assert asian_handicap_effective_prob(mat, -1.0) < asian_handicap_effective_prob(mat, -0.5)
    assert asian_handicap_effective_prob(mat, 0.5) > asian_handicap_effective_prob(mat, 0.0)


def make_league(seed=42, n_teams=8, seasons=("2019-20", "2020-21", "2021-22")):
    rng = np.random.default_rng(seed)
    rows = []
    teams = [f"T{i}" for i in range(n_teams)]
    strength = {t: 0.25 * i - 0.8 for i, t in enumerate(teams)}
    start_dates = {"2019-20": "2019-08-01", "2020-21": "2020-09-01", "2021-22": "2021-08-01"}
    for season in seasons:
        date = pd.Timestamp(start_dates[season])
        for round_no in range(14):
            order = rng.permutation(teams)
            for k in range(0, n_teams, 2):
                home, away = order[k], order[k + 1]
                lh = np.exp(0.2 + strength[home] - 0.5 * strength[away])
                la = np.exp(strength[away] - 0.5 * strength[home])
                hg, ag = int(rng.poisson(lh)), int(rng.poisson(la))
                rows.append({
                    "match_id": f"{season}-{round_no}-{home}-{away}", "league": "E0",
                    "league_name": "Premier League", "season": season, "date": date + pd.Timedelta(days=3 * round_no),
                    "home_team": home, "away_team": away, "home_goals": hg, "away_goals": ag,
                    "result": "H" if hg > ag else ("A" if hg < ag else "D"),
                    "home_shots": 12, "away_shots": 10, "home_sot": 4, "away_sot": 3,
                    "home_corners": 5, "away_corners": 4, "home_fouls": 10, "away_fouls": 10,
                    "home_yellow": 2, "away_yellow": 2, "home_red": 0, "away_red": 0,
                })
    return pd.DataFrame(rows)


def test_fit_dixon_coles_learns_team_strength():
    df = build_features(make_league(seasons=("2019-20", "2020-21")))
    model = fit_dixon_coles(df)
    strong_lh, strong_la = _lambdas(model, "T7", "T0")
    weak_lh, weak_la = _lambdas(model, "T0", "T7")
    assert strong_lh > weak_lh
    assert strong_la < weak_la
    assert 0.05 <= strong_lh <= 6.0 and 0.05 <= strong_la <= 6.0


def _lambdas(dc_model, home, away):
    from lineproof.models import predict_lambdas

    return predict_lambdas(dc_model, "E0", home, away)


def test_fit_fold_model_and_predict_frame_contract(tmp_path):
    raw = make_league(seed=7, seasons=("2019-20", "2020-21", "2021-22"))
    df = build_features(raw)
    # add dummy market columns so the frame matches production schema
    for col in ["psc_h", "psc_d", "psc_a", "psc_ou_over", "psc_ou_under", "ah_line_close",
                "ps_ah_home_close", "ps_ah_away_close"]:
        df[col] = np.nan
    train = df[df.season.isin(["2019-20", "2020-21"])]
    val = df[df.season == "2021-22"]
    model = fit_fold_model(train, val, seed=42)
    preds = predict_frame(model, val)
    n = len(val)
    assert len(preds) == n
    for col in ["p_home", "p_draw", "p_away", "ou_over", "ou_under", "lambda_home", "lambda_away"]:
        assert col in preds.columns
    assert np.allclose(preds[["p_home", "p_draw", "p_away"]].sum(axis=1), 1.0, atol=1e-9)
    assert (preds[["p_home", "p_draw", "p_away"]] >= 0).all().all()
    assert np.allclose(preds["ou_over"] + preds["ou_under"], 1.0)
    again = predict_frame(model, val)
    pd.testing.assert_frame_equal(preds, again)

    # AH probability is calibrated, in bounds, and monotone in line.
    ah_zero = predict_ah_home_prob(model, val, np.zeros(n))
    ah_minus = predict_ah_home_prob(model, val, np.full(n, -0.5))
    assert np.all((ah_zero >= 0) & (ah_zero <= 1))
    assert (ah_zero >= ah_minus - 1e-9).all()

    path = tmp_path / "model.joblib"
    joblib.dump(model, path)
    loaded = joblib.load(path)
    pd.testing.assert_frame_equal(preds, predict_frame(loaded, val))


def test_fold_model_feature_columns_are_declared():
    raw = make_league(seed=3, seasons=("2019-20", "2020-21"))
    df = build_features(raw)
    assert len(FEATURE_COLUMNS) >= 30
    assert all(c in df.columns for c in FEATURE_COLUMNS)
