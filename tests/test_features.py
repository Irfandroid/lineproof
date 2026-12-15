import pandas as pd
import pytest

from lineproof.features import FEATURE_COLUMNS, build_features


def make_matches(rows):
    base = {
        "match_id": [f"m{i}" for i in range(len(rows))],
        "league": ["E0"] * len(rows),
        "season": ["2021-22"] * len(rows),
        "date": pd.to_datetime([r[0] for r in rows]),
        "home_team": [r[1] for r in rows],
        "away_team": [r[2] for r in rows],
        "home_goals": [r[3] for r in rows],
        "away_goals": [r[4] for r in rows],
        "result": [r[5] for r in rows],
        "home_shots": [12] * len(rows),
        "away_shots": [10] * len(rows),
        "home_sot": [5] * len(rows),
        "away_sot": [4] * len(rows),
        "home_corners": [5] * len(rows),
        "away_corners": [4] * len(rows),
        "home_fouls": [10] * len(rows),
        "away_fouls": [11] * len(rows),
        "home_yellow": [2] * len(rows),
        "away_yellow": [2] * len(rows),
        "home_red": [0] * len(rows),
        "away_red": [0] * len(rows),
    }
    return pd.DataFrame(base)


ROWS = [
    ("2021-08-14", "A", "B", 2, 0, "H"),
    ("2021-08-21", "C", "A", 1, 1, "D"),
    ("2021-08-28", "B", "C", 0, 2, "A"),
    ("2021-09-04", "A", "C", 3, 1, "H"),
]


def test_first_match_uses_priors_not_future_results():
    df = build_features(make_matches(ROWS))
    first = df.iloc[0]
    assert first["elo_home"] == pytest.approx(1500.0)
    assert first["elo_away"] == pytest.approx(1500.0)
    assert first["elo_diff"] == pytest.approx(0.0)
    assert first["rest_days_home"] == pytest.approx(14.0)
    assert first["form5_points_home"] == pytest.approx(first["form5_points_away"])


def test_ratings_update_only_after_match_and_home_advantage_counts():
    df = build_features(make_matches(ROWS))
    # A beat B 2-0: A's Elo rises, B's falls. Second match features see the update.
    assert df.iloc[0]["elo_expected_home"] > 0.5
    assert df.iloc[1]["elo_away"] > 1500.0  # A is away in match 2
    assert df.iloc[1]["elo_home"] == pytest.approx(1500.0)  # C has not played yet
    assert df.iloc[1]["rest_days_away"] == pytest.approx(7.0)
    assert df.iloc[1]["form5_points_away"] > df.iloc[1]["form5_points_home"]
    # B lost, then lost again to C; rating stays below initial.
    assert df.iloc[2]["elo_home"] < 1500.0


def test_no_lookahead_changing_future_results_leaves_past_features_unchanged():
    base = build_features(make_matches(ROWS))
    changed_rows = list(ROWS)
    changed_rows[3] = ("2021-09-04", "A", "C", 0, 5, "A")
    changed = build_features(make_matches(changed_rows))
    pd.testing.assert_frame_equal(base.iloc[:3][FEATURE_COLUMNS], changed.iloc[:3][FEATURE_COLUMNS])


def test_same_day_matches_do_not_see_each_other():
    rows = [
        ("2021-08-14", "A", "B", 2, 0, "H"),
        ("2021-08-14", "C", "D", 5, 0, "H"),
        ("2021-08-21", "B", "C", 0, 1, "A"),
    ]
    df = build_features(make_matches(rows))
    # Both day-one matches start from identical priors.
    assert df.iloc[0]["elo_home"] == df.iloc[1]["elo_home"] == 1500.0
    # Next matchday sees both results.
    assert df.iloc[2]["elo_home"] < 1500.0
    assert df.iloc[2]["elo_away"] > 1500.0


def test_feature_columns_present_and_finite_for_missing_optional_stats():
    df = make_matches(ROWS)
    for col in ["home_shots", "away_sot", "home_yellow", "home_red"]:
        df[col] = float("nan")
    out = build_features(df)
    for col in FEATURE_COLUMNS:
        assert col in out.columns
        assert out[col].notna().all(), col


def test_rest_days_and_congestion_track_fixture_load():
    rows = [
        ("2021-08-01", "A", "B", 1, 0, "H"),
        ("2021-08-05", "A", "C", 1, 0, "H"),
        ("2021-08-12", "A", "D", 1, 0, "H"),
    ]
    df = build_features(make_matches(rows))
    assert df.iloc[1]["rest_days_home"] == pytest.approx(4.0)
    assert df.iloc[2]["rest_days_home"] == pytest.approx(7.0)
    assert df.iloc[2]["congestion_home"] >= 1.0
