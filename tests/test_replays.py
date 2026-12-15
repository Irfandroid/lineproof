from lineproof.replays import extract_timeline


HOME = {"id": 1, "name": "Home FC"}
AWAY = {"id": 2, "name": "Away FC"}


def ev(kind, team, minute, second=0, period=1, shot=None, player=None, card=None, **extra):
    e = {"type": {"name": kind}, "team": team, "minute": minute, "second": second, "period": period,
         "player": player, "index": extra.pop("index", 1)}
    if shot is not None:
        e["shot"] = shot
    if card is not None:
        e.update(card)
    return e


def test_extract_timeline_orders_events_and_tracks_score():
    events = [
        ev("Half Start", HOME, 0, 0, 1),
        ev("Shot", HOME, 12, 30, 1, shot={"type": {"name": "Open Play"}, "outcome": {"name": "Goal"}}, player={"id": 9, "name": "Striker"}),
        ev("Foul Committed", AWAY, 25, 10, 1, player={"id": 4, "name": "Defender"}, card={"foul_committed": {"card": {"name": "Red Card"}}}),
        ev("Half End", HOME, 45, 0, 1),
        ev("Half Start", HOME, 45, 0, 2),
        ev("Shot", AWAY, 55, 0, 2, shot={"type": {"name": "Penalty"}, "outcome": {"name": "Goal"}}, player={"id": 10, "name": "Taker"}),
        ev("Shot", HOME, 60, 0, 2, shot={"type": {"name": "Open Play"}, "outcome": {"name": "Saved"}}),
        ev("Shot", AWAY, 70, 0, 2, shot={"type": {"name": "Penalty"}, "outcome": {"name": "Saved"}}, player={"id": 10, "name": "Taker"}),
        ev("Own Goal For", HOME, 75, 0, 2),
        ev("Own Goal Against", AWAY, 75, 0, 2),
        ev("Half End", HOME, 90, 0, 2),
    ]
    timeline = extract_timeline(events, 1, 2)
    types = [e["type"] for e in timeline["events"]]
    assert types == ["kickoff", "goal", "red_card", "half_time", "second_half", "penalty_goal", "penalty_missed", "goal", "full_time"]
    assert timeline["final_score"] == {"home": 2, "away": 1}
    goal = timeline["events"][1]
    assert goal["team"] == "home" and goal["minute"] == 12 and goal["second"] == 30
    assert goal["player"] == "Striker"
    red = timeline["events"][2]
    assert red["team"] == "away" and red["player"] == "Defender"
    assert timeline["counts"] == {"goals": 3, "red_cards": 1, "penalties": 2}


def test_extract_timeline_deduplicates_cards_and_ignores_shootout():
    events = [
        ev("Foul Committed", HOME, 80, 0, 2, player={"id": 5, "name": "X"}, card={"foul_committed": {"card": {"name": "Second Yellow"}}}),
        ev("Bad Behaviour", HOME, 80, 0, 2, player={"id": 5, "name": "X"}, card={"bad_behaviour": {"card": {"name": "Red Card"}}}),
        ev("Shot", HOME, 120, 0, 5, shot={"type": {"name": "Penalty"}, "outcome": {"name": "Goal"}}),
    ]
    timeline = extract_timeline(events, 1, 2)
    reds = [e for e in timeline["events"] if e["type"] == "red_card"]
    assert len(reds) == 1
    assert timeline["final_score"] == {"home": 0, "away": 0}
    assert [e["type"] for e in timeline["events"]][-1] == "full_time"
