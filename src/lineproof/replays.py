"""Build in-play replay fixtures from StatsBomb Ligue 1 2022-23 event data."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np

from .config import ARTIFACTS_DIR, RAW_DIR, REPLAY_COMP
from .models import asian_handicap_effective_prob, matrix_market_probs, predict_lambdas, score_matrix
from .xg import XG_FEATURES, predict_xg, shot_features

TEAM_MAP = {
    "AC Ajaccio": "Ajaccio", "AS Monaco": "Monaco", "Angers": "Angers", "Auxerre": "Auxerre",
    "Clermont Foot": "Clermont", "Lens": "Lens", "Lille": "Lille", "Lorient": "Lorient",
    "Lyon": "Lyon", "Montpellier": "Montpellier", "Nantes": "Nantes", "OGC Nice": "Nice",
    "Olympique de Marseille": "Marseille", "Paris Saint-Germain": "Paris SG", "Rennes": "Rennes",
    "Stade Brestois": "Brest", "Stade de Reims": "Reims", "Strasbourg": "Strasbourg",
    "Toulouse": "Toulouse", "Troyes": "Troyes",
}
RED_CARD_NAMES = {"Red Card", "Second Yellow"}


def _side(team_id: int | None, home_id: int, away_id: int) -> str | None:
    if team_id == home_id:
        return "home"
    if team_id == away_id:
        return "away"
    return None


def extract_timeline(events: list[dict], home_team_id: int, away_team_id: int) -> dict:
    """Convert raw StatsBomb events into a compact, ordered replay timeline."""
    candidates: list[tuple[tuple, dict]] = []
    seen_reds: set[tuple] = set()

    for order, event in enumerate(events):
        etype = (event.get("type") or {}).get("name")
        period = int(event.get("period") or 0)
        if period not in (1, 2):
            continue
        minute = int(event.get("minute") or 0)
        second = int(event.get("second") or 0)
        team = event.get("team") or {}
        team_side = _side(team.get("id"), home_team_id, away_team_id)
        player = (event.get("player") or {}).get("name")
        sort_key = (period, minute, second, order)
        detail = None

        if etype == "Shot":
            shot = event.get("shot") or {}
            outcome = (shot.get("outcome") or {}).get("name")
            shot_type = (shot.get("type") or {}).get("name")
            if shot_type == "Penalty":
                if outcome == "Goal":
                    candidates.append((sort_key, {
                        "minute": minute, "second": second, "type": "penalty_goal",
                        "team": team_side, "player": player, "detail": "Penalty",
                    }))
                else:
                    candidates.append((sort_key, {
                        "minute": minute, "second": second, "type": "penalty_missed",
                        "team": team_side, "player": player, "detail": "Penalty",
                    }))
            elif outcome == "Goal":
                detail = shot_type if shot_type != "Open Play" else None
                candidates.append((sort_key, {
                    "minute": minute, "second": second, "type": "goal",
                    "team": team_side, "player": player, "detail": detail,
                }))
        elif etype == "Own Goal For":
            candidates.append((sort_key, {
                "minute": minute, "second": second, "type": "goal",
                "team": team_side, "player": player, "detail": "Own goal",
            }))
        elif etype in ("Foul Committed", "Bad Behaviour"):
            container = event.get("foul_committed" if etype == "Foul Committed" else "bad_behaviour") or {}
            card = (container.get("card") or {}).get("name")
            if card in RED_CARD_NAMES:
                player_id = (event.get("player") or {}).get("id")
                key = (period, minute, team.get("id"), player_id, team_side)
                if key not in seen_reds:
                    seen_reds.add(key)
                    candidates.append((sort_key, {
                        "minute": minute, "second": second, "type": "red_card",
                        "team": team_side, "player": player, "detail": card,
                    }))

    p1 = [item for _, item in sorted([c for c in candidates if c[0][0] == 1], key=lambda x: x[0])]
    p2 = [item for _, item in sorted([c for c in candidates if c[0][0] == 2], key=lambda x: x[0])]
    events_out = (
        [{"minute": 0, "second": 0, "type": "kickoff", "team": None, "player": None, "detail": None}]
        + p1
        + [{"minute": 45, "second": 0, "type": "half_time", "team": None, "player": None, "detail": None}]
        + [{"minute": 45, "second": 0, "type": "second_half", "team": None, "player": None, "detail": None}]
        + p2
        + [{"minute": 90, "second": 0, "type": "full_time", "team": None, "player": None, "detail": None}]
    )

    home_goals = 0
    away_goals = 0
    for item in events_out:
        if item["type"] in ("goal", "penalty_goal"):
            if item["team"] == "home":
                home_goals += 1
            elif item["team"] == "away":
                away_goals += 1
    counts = {
        "goals": sum(1 for e in events_out if e["type"] in ("goal", "penalty_goal")),
        "red_cards": sum(1 for e in events_out if e["type"] == "red_card"),
        "penalties": sum(1 for e in events_out if e["type"] in ("penalty_goal", "penalty_missed")),
    }
    return {"events": events_out, "final_score": {"home": home_goals, "away": away_goals}, "counts": counts}


def _match_xg(events: list[dict], home_id: int, away_id: int, xg_bundle: dict | None) -> dict:
    rows = []
    for event in events:
        feats = shot_features(event)
        if feats is None or (event.get("period") or 0) > 2:
            continue
        team_id = (event.get("team") or {}).get("id")
        feats["side"] = _side(team_id, home_id, away_id)
        rows.append(feats)
    if not rows:
        return {"model_xg": {"home": 0.0, "away": 0.0}, "statsbomb_xg": {"home": 0.0, "away": 0.0}, "n_shots": 0}
    import pandas as pd

    df = pd.DataFrame(rows)
    out = {"statsbomb_xg": {}, "model_xg": {}}
    probs = predict_xg(xg_bundle["pipeline"], df) if xg_bundle else np.full(len(df), np.nan)
    for side in ("home", "away"):
        mask = df["side"] == side
        out["statsbomb_xg"][side] = round(float(df.loc[mask, "statsbomb_xg"].sum()), 3)
        out["model_xg"][side] = round(float(np.nansum(probs[mask.to_numpy()])), 3)
    out["n_shots"] = int(len(df))
    return out


def prepare_replays(
    raw_dir: Path | None = None,
    artifacts_dir: Path | None = None,
    limit: int = 8,
) -> list[dict]:
    from .pipeline import write_json

    root = raw_dir or (RAW_DIR / "statsbomb")
    out = artifacts_dir or ARTIFACTS_DIR
    matches_path = root / "matches" / f"{REPLAY_COMP['competition_id']}_{REPLAY_COMP['season_id']}.json"
    sb_matches = json.loads(matches_path.read_text(encoding="utf-8"))
    ui_matches = json.loads((out / "matches.json").read_text(encoding="utf-8"))
    mirror_lookup = {
        (m["date"], m["home_team"], m["away_team"]): m
        for m in ui_matches if m["league"] == "F1" and m["season"] == "2022-23"
    }
    folds = joblib.load(out / "models" / "folds.joblib")
    fold_model = folds["2022-23"]
    xg_path = out / "models" / "xg_model.joblib"
    xg_bundle = joblib.load(xg_path) if xg_path.exists() else None
    info = fold_model.dc["leagues"]["F1"]

    candidates = []
    unmatched = []
    for sb in sb_matches:
        sb_home = sb["home_team"]["home_team_name"]
        sb_away = sb["away_team"]["away_team_name"]
        home = TEAM_MAP.get(sb_home)
        away = TEAM_MAP.get(sb_away)
        rec = mirror_lookup.get((sb["match_date"], home, away))
        if rec is None or rec["home_goals"] != sb["home_score"] or rec["away_goals"] != sb["away_score"]:
            unmatched.append({"date": sb["match_date"], "home": sb_home, "away": sb_away, "score": [sb.get("home_score"), sb.get("away_score")]})
            continue
        events = json.loads((root / "events" / f"{sb['match_id']}.json").read_text(encoding="utf-8"))
        timeline = extract_timeline(events, sb["home_team"]["home_team_id"], sb["away_team"]["away_team_id"])
        lh, la = predict_lambdas(fold_model.dc, "F1", home, away)
        rho = float(info["rho"])
        mat = score_matrix(lh, la, rho)
        dc = matrix_market_probs(mat)
        ah_line = rec["ah"]["open_line"] if rec["ah"]["open_line"] is not None else (
            rec["ah"]["close_line"] if rec["ah"]["close_line"] is not None else 0.0
        )
        ah_dc_home = asian_handicap_effective_prob(mat, ah_line)
        timeline["counts"]["critical_events"] = (
            timeline["counts"]["goals"] + timeline["counts"]["red_cards"] + timeline["counts"]["penalties"]
        )
        xg = _match_xg(events, sb["home_team"]["home_team_id"], sb["away_team"]["away_team_id"], xg_bundle)
        replay = {
            "replay_id": str(sb["match_id"]),
            "match_id": rec["match_id"],
            "date": sb["match_date"],
            "competition": "Ligue 1 2022/23",
            "season": "2022-23",
            "home_team": rec["home_team"],
            "away_team": rec["away_team"],
            "statsbomb_home_team": sb_home,
            "statsbomb_away_team": sb_away,
            "final_score": timeline["final_score"],
            "minute": 0,
            "baseline": {
                "lambda_home": round(lh, 4), "lambda_away": round(la, 4), "dc_rho": round(rho, 4),
                "ah_line": float(ah_line),
                "dc_probs": {
                    "home": round(dc["home"], 5), "draw": round(dc["draw"], 5), "away": round(dc["away"], 5),
                    "over25": round(dc["over25"], 5), "under25": round(dc["under25"], 5),
                    "ah_home": round(ah_dc_home, 5), "ah_away": round(1.0 - ah_dc_home, 5),
                },
                "champion_probs": rec["probs"],
                "market_close": rec["market"],
                "ratings": rec["ratings"],
            },
            "events": timeline["events"],
            "counts": timeline["counts"],
            "xg": xg,
            "pre_match_champion": rec["probs"],
            "pre_match_source": "Dixon-Coles fold trained through 2020-21, validated on 2021-22; Ligue 1 2022-23 is out-of-sample",
        }
        candidates.append(replay)

    candidates.sort(key=lambda r: (r["counts"]["critical_events"], r["counts"]["penalties"], r["counts"]["goals"]), reverse=True)
    selected = candidates[:limit]
    for i, replay in enumerate(selected):
        replay["replay_index"] = i
        replay["slug"] = f"{replay['home_team']}-{replay['away_team']}-{replay['date']}".lower().replace(" ", "-")
    write_json(out / "replays.json", selected)
    print(f"replays: matched={len(candidates)} selected={len(selected)} unmatched={len(unmatched)}", flush=True)
    if unmatched:
        print("  unmatched:", unmatched[:3], flush=True)
    return selected


if __name__ == "__main__":
    prepare_replays()
