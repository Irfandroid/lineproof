import math
from pathlib import Path

from fastapi.testclient import TestClient

from lineproof.api import create_app
from lineproof.config import FRONTEND_DIST


def make_client(frontend_dir=None):
    return TestClient(create_app(frontend_dir=frontend_dir))


def test_health_meta_and_matches_listing():
    client = make_client()
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    assert health.json()["matches"] > 5000

    meta = client.get("/api/meta").json()
    assert len(meta["leagues"]) == 5 and len(meta["seasons"]) == 3
    assert "not betting advice" in meta["disclaimer"].lower()

    page = client.get("/api/matches", params={"league": "F1", "season": "2024-25", "page_size": 5}).json()
    assert page["total"] > 100 and len(page["items"]) == 5
    assert all(item["league"] == "F1" and item["season"] == "2024-25" for item in page["items"])

    search = client.get("/api/matches", params={"q": "Paris", "page_size": 10}).json()
    assert search["total"] > 0
    assert all("paris" in (i["home_team"] + i["away_team"]).lower() for i in search["items"])


def test_match_detail_and_preview_are_enriched_and_grounded():
    client = make_client()
    item = client.get("/api/matches", params={"page_size": 1}).json()["items"][0]
    detail = client.get(f"/api/matches/{item['match_id']}")
    assert detail.status_code == 200
    body = detail.json()
    for key in ("edge", "flags", "flags_note", "market_stats", "scorelines", "fair_odds"):
        assert key in body
    assert len(body["scorelines"]) == 6 and len(body["scorelines"][0]) == 6
    assert client.get("/api/matches/does-not-exist").status_code == 404

    preview = client.get(f"/api/matches/{item['match_id']}/preview").json()
    assert preview["verification"]["valid"] is True
    assert preview["disclaimer"].startswith("Research only")
    assert len(preview["paragraphs"]) >= 3
    assert preview["match_id"] == item["match_id"]


def test_odds_tools_endpoints():
    client = make_client()
    conv = client.post("/api/odds/convert", json={"odds": 2.5, "format": "decimal"})
    assert conv.status_code == 200 and conv.json()["fractional"] == "3/2" and conv.json()["american"] == 150
    conv_frac = client.post("/api/odds/convert", json={"odds": "10/11", "format": "fractional"})
    assert math.isclose(conv_frac.json()["decimal"], 1.9091, abs_tol=1e-3)
    conv_am = client.post("/api/odds/convert", json={"odds": -200, "format": "american"})
    assert math.isclose(conv_am.json()["decimal"], 1.5)
    assert client.post("/api/odds/convert", json={"odds": 0.9}).status_code == 422
    assert client.post("/api/odds/convert", json={"odds": "inf/1", "format": "fractional"}).status_code == 422
    assert client.post("/api/odds/convert", json={"odds": "inf", "format": "american"}).status_code == 422
    assert client.post("/api/odds/convert", json={"odds": 2.5, "format": "decimal"}).status_code == 200

    margin = client.post("/api/odds/margin", json={"odds": [2.1, 3.4, 3.6], "method": "shin"}).json()
    assert math.isclose(sum(margin["fair_probabilities"]), 1.0, abs_tol=1e-5)
    assert margin["margin"] > 0
    assert margin["fair_odds"][0] > 1.0
    assert client.post("/api/odds/margin", json={"odds": [2.0] * 21, "method": "power"}).status_code == 422

    ev = client.post("/api/odds/ev", json={"probability": 0.55, "odds": 2.0, "bankroll": 1000, "kelly_fraction": 0.25}).json()
    assert math.isclose(ev["expected_value"], 0.1) and math.isclose(ev["kelly_stake"], 25.0)
    assert client.post("/api/odds/ev", json={"probability": 1.2, "odds": 2.0}).status_code == 422

    ah = client.post("/api/odds/settle-ah", json={"side": "home", "line": -0.75, "home_goals": 1, "away_goals": 0, "odds": 2.0, "stake": 10}).json()
    assert ah["result"] == "half_win" and math.isclose(ah["profit"], 5.0)
    assert client.post("/api/odds/settle-ah", json={"side": "home", "line": -0.3, "home_goals": 1, "away_goals": 0, "odds": 2.0}).status_code == 422


def test_backtest_models_monitoring_endpoints():
    client = make_client()
    summary = client.get("/api/backtest/summary").json()
    assert len(summary["folds"]) == 3
    assert summary["metrics"]["1x2"]["n_market"] > 5000
    assert summary["metrics"]["ah"]["n_market"] > 4000
    assert summary["j1_external"]["1x2"]["n_market"] == 996

    cal = client.get("/api/backtest/calibration").json()
    assert cal["calibration"]["1x2"]["ece"] >= 0
    assert cal["xg"]["metrics"]["model"]["auc"] > 0.7

    strat = client.get("/api/backtest/strategies").json()
    assert set(strat["strategies"]) >= {"1x2", "ou25", "ah", "overall"}
    assert strat["strategies"]["overall"]["n_bets"] > 100

    models = client.get("/api/models").json()
    assert models["champion"]["version"] == "lineproof-v1"
    assert models["champion"]["artifact_sha256"]
    monitoring = client.get("/api/monitoring/overview").json()
    assert "feature_drift" in monitoring["monitoring"]


def test_live_replays_sessions_and_websocket():
    client = make_client()
    replays = client.get("/api/live/replays").json()["items"]
    assert len(replays) >= 6
    first = replays[0]
    detail = client.get(f"/api/live/replays/{first['replay_id']}").json()
    assert detail["events"][0]["type"] == "kickoff" and detail["events"][-1]["type"] == "full_time"

    assert client.post("/api/live/sessions", json={"replay_id": "nope"}).status_code == 404
    session = client.post("/api/live/sessions", json={"replay_id": first["replay_id"], "speed": 120}).json()
    sid = session["session_id"]
    assert session["ws_url"] == f"/ws/live/{sid}"

    with client.websocket_connect(f"/ws/live/{sid}") as ws:
        first_msg = ws.receive_json()
        assert first_msg["type"] == "snapshot"
        assert first_msg["replay"]["replay_id"] == first["replay_id"]
        assert first_msg["status"] == "open"
        assert math.isclose(sum(first_msg["probabilities"][k] for k in ("home", "draw", "away")), 1.0, abs_tol=1e-6)
        ws.send_json({"action": "set_speed", "speed": 120})
        seen_types = set()
        finished = False
        ack = None
        for _ in range(200):
            msg = ws.receive_json()
            seen_types.add(msg["type"])
            if msg["type"] == "control":
                ack = msg
                continue
            if msg["type"] == "finished":
                finished = True
                assert msg["status"] == "fulltime"
                assert msg["score"] == first["final_score"]
                assert msg["score"] == detail["final_score"]
                break
        assert finished and "finished" in seen_types
        assert ack is not None and ack["control"]["speed"] == 120.0
        assert ack["control"]["paused"] is False
    # Finished/closed sessions are evicted so the public endpoint cannot leak memory.
    assert sid not in client.app.state.sessions


def test_spa_fallback_serves_index(tmp_path: Path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>LineProof SPA</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    client = make_client(frontend_dir=dist)
    root = client.get("/")
    assert root.status_code == 200 and "LineProof SPA" in root.text
    deep = client.get("/matches/anything")
    assert deep.status_code == 200 and "LineProof SPA" in deep.text
    asset = client.get("/assets/app.js")
    assert asset.status_code == 200 and "console.log" in asset.text
    assert client.get("/api/does-not-exist").status_code == 404
