import math

import numpy as np
import pandas as pd
import pytest

from lineproof.live import DEFAULT_PARAMS, InPlayEngine, estimate_inplay_params


BASELINE = {"lambda_home": 1.6, "lambda_away": 1.1, "ah_line": -0.5}


def engine(**overrides):
    baseline = dict(BASELINE)
    baseline.update(overrides.pop("baseline", {}))
    params = {
        "state_multipliers": dict(DEFAULT_PARAMS["state_multipliers"]),
        "red_card_attack": 0.65,
        "red_card_opponent_boost": 1.25,
        "suspension_minutes": 1.0,
        "max_remaining_goals": 8,
    }
    params.update(overrides.pop("params", {}))
    return InPlayEngine(baseline, params=params)


def test_kickoff_snapshot_has_valid_probabilities_and_fair_odds():
    snap = engine().snapshot()
    assert snap["minute"] == 0.0 and snap["score"] == {"home": 0, "away": 0}
    assert snap["status"] == "open"
    p = snap["probabilities"]
    assert p["home"] + p["draw"] + p["away"] == pytest.approx(1.0, abs=1e-9)
    assert p["over25"] + p["under25"] == pytest.approx(1.0, abs=1e-9)
    assert 0 < p["home"] < 1 and 0 < p["away"] < 1
    assert p["ah_home"] + p["ah_away"] == pytest.approx(1.0, abs=1e-9)
    assert p["home"] > p["away"]  # stronger home attack
    fo = snap["fair_odds"]
    assert fo["home"] == pytest.approx(1 / p["home"], rel=2e-3)
    assert snap["repricing_ms"] >= 0
    assert snap["ah_line"] == -0.5


def test_goal_changes_score_probabilities_and_suspends_market():
    e = engine()
    before = e.snapshot()["probabilities"]["home"]
    snap = e.apply_event("goal", team="home", minute=30, second=0, player="Striker")
    assert snap["score"] == {"home": 1, "away": 0}
    assert snap["status"] == "suspended"
    assert snap["probabilities"]["home"] > before
    assert snap["last_event"]["type"] == "goal" and snap["last_event"]["team"] == "home"
    # Still suspended a few match-seconds later
    assert e.advance(30, 30)["status"] == "suspended"
    reopened = e.advance(31, 1)
    assert reopened["status"] == "open"
    assert reopened["probabilities"]["home"] == pytest.approx(snap["probabilities"]["home"], abs=0.02)


def test_away_goal_and_over_under_move_in_expected_direction():
    e = engine()
    before = e.snapshot()["probabilities"]
    snap = e.apply_event("goal", team="away", minute=10)
    assert snap["score"] == {"home": 0, "away": 1}
    assert snap["probabilities"]["away"] > before["away"]
    assert snap["probabilities"]["home"] < before["home"]
    assert snap["probabilities"]["over25"] > before["over25"]


def test_red_card_shifts_probabilities_toward_opponent():
    e = engine()
    before = e.snapshot()["probabilities"]["home"]
    snap = e.apply_event("red_card", team="home", minute=25, player="Defender")
    assert snap["red_cards"] == {"home": 1, "away": 0}
    assert snap["probabilities"]["home"] < before
    assert snap["status"] == "suspended"

    e2 = engine()
    before2 = e2.snapshot()["probabilities"]["home"]
    snap2 = e2.apply_event("red_card", team="away", minute=25)
    assert snap2["probabilities"]["home"] > before2


def test_penalty_awarded_goal_and_missed_flows():
    e = engine()
    snap = e.apply_event("penalty_awarded", team="home", minute=40)
    assert snap["status"] == "suspended"
    assert snap["score"] == {"home": 0, "away": 0}
    snap = e.apply_event("penalty_goal", team="home", minute=41, player="Taker")
    assert snap["score"] == {"home": 1, "away": 0}
    assert snap["status"] == "suspended"
    assert snap["last_event"]["type"] == "penalty_goal"

    e2 = engine()
    e2.apply_event("penalty_awarded", team="away", minute=40)
    snap2 = e2.apply_event("penalty_missed", team="away", minute=41)
    assert snap2["score"] == {"home": 0, "away": 0}
    assert snap2["status"] == "suspended"
    assert e2.advance(42, 1)["status"] == "open"


def test_half_time_second_half_and_full_time_are_consistent():
    e = engine()
    e.apply_event("kickoff", minute=0)
    e.apply_event("goal", team="home", minute=20)
    ht = e.apply_event("half_time", minute=45)
    assert ht["status"] == "halftime"
    assert ht["minute"] == 45.0
    sh = e.apply_event("second_half", minute=45)
    assert sh["status"] == "open"
    e.apply_event("goal", team="home", minute=70)
    ft = e.apply_event("full_time", minute=90)
    assert ft["status"] == "fulltime"
    p = ft["probabilities"]
    assert p["home"] == pytest.approx(1.0)
    assert p["draw"] == pytest.approx(0.0) and p["away"] == pytest.approx(0.0)
    assert p["under25"] == pytest.approx(1.0) and p["over25"] == pytest.approx(0.0)
    # ah line -0.5 with 2-0 lead: home covers certainly
    assert p["ah_home"] == pytest.approx(1.0)
    assert ft["fair_odds"]["draw"] is None
    # advancing past full time does nothing
    assert e.advance(95)["status"] == "fulltime"


def test_stoppage_time_event_applies_at_ninety_before_full_time():
    e = engine()
    e.apply_event("kickoff", minute=0)
    e.apply_event("goal", team="home", minute=20)
    e.apply_event("half_time", minute=45)
    e.apply_event("second_half", minute=45)
    # Reaching minute 90 must not finalize before the full_time event.
    at_90 = e.advance(90)
    assert at_90["status"] != "fulltime"
    assert at_90["minute"] == 90.0
    stoppage = e.apply_event("goal", team="away", minute=91, second=8)
    assert stoppage["score"] == {"home": 1, "away": 1}
    assert stoppage["minute"] == 90.0
    ft = e.apply_event("full_time", minute=90)
    assert ft["status"] == "fulltime"
    assert ft["probabilities"]["draw"] == pytest.approx(1.0)


def test_disallowed_goal_does_not_change_score_and_reopens():
    e = engine()
    e.apply_event("goal", team="home", minute=12)
    snap = e.apply_event("goal_disallowed", team="home", minute=12)
    assert snap["score"] == {"home": 1, "away": 0}
    assert snap["status"] == "suspended"
    assert e.advance(13, 1)["status"] == "open"


def test_clock_never_moves_backwards_and_invalid_events_rejected():
    e = engine()
    e.advance(60)
    snap = e.apply_event("goal", team="home", minute=30)
    assert snap["minute"] == 60.0
    with pytest.raises(ValueError):
        e.apply_event("teleport", team="home", minute=61)
    with pytest.raises(ValueError):
        e.apply_event("goal", team="neutral", minute=61)


def test_estimate_inplay_params_from_half_time_data():
    rows = []
    # home leads at HT: second half has 2 goals; draws: 1 goal; away leads: 3 goals
    specs = [(1, 0, 1, 1), (2, 0, 2, 2), (0, 0, 1, 0), (1, 1, 0, 1), (0, 1, 1, 2), (0, 2, 1, 2)]
    for i in range(60):
        hth, ath, h2, a2 = specs[i % len(specs)]
        rows.append({
            "home_ht_goals": hth, "away_ht_goals": ath,
            "home_goals": hth + h2, "away_goals": ath + a2,
        })
    params = estimate_inplay_params(pd.DataFrame(rows))
    assert set(params["state_multipliers"]) == {"home_lead_2plus", "home_lead_1", "draw", "away_lead_1", "away_lead_2plus"}
    assert all(v > 0 for v in params["state_multipliers"].values())
    assert params["red_card_attack"] == pytest.approx(0.65)
    assert params["source_matches"] == 60
