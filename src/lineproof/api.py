"""FastAPI application: REST API, WebSocket live replay, Swagger and SPA hosting."""

from __future__ import annotations

import asyncio
import json
import math
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import __version__
from .config import ARTIFACTS_DIR, FRONTEND_DIST, LEAGUES
from .grounding import generate_preview, provider_from_env
from .live import InPlayEngine
from .odds import (
    AmericanOdds,
    asian_handicap_settlement,
    decimal_to_american,
    decimal_to_fractional,
    expected_value,
    fair_odds,
    fractional_to_decimal,
    implied_probability,
    kelly_fraction,
    kelly_stake,
    overround,
    remove_margin,
)

DISCLAIMER = (
    "LineProof is a research and portfolio project. It is not betting advice, accepts no wagers, "
    "and makes no claim of profitable betting against closing lines."
)


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


class ArtifactStore:
    """In-memory view over versioned artifacts; loaded once per process."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        self.dir = Path(artifacts_dir or ARTIFACTS_DIR)
        self.matches: list[dict] = _load_json(self.dir / "matches.json", [])
        self.match_index: dict[str, dict] = {m["match_id"]: m for m in self.matches}
        self.backtest: dict = _load_json(self.dir / "backtest.json", {})
        self.xg: dict = _load_json(self.dir / "xg.json", {})
        self.monitoring: dict = _load_json(self.dir / "monitoring.json", {})
        self.replays: list[dict] = _load_json(self.dir / "replays.json", [])
        self.replay_index: dict[str, dict] = {str(r["replay_id"]): r for r in self.replays}
        self.benchmark: dict = _load_json(self.dir / "benchmark.json", {})
        self.inplay_params: dict = _load_json(self.dir / "inplay_params.json", {})
        self.registry: dict = _load_json(self.dir / "registry" / "index.json", {"models": []})
        self.preview_cache: dict[str, dict] = {}
        self.summaries = self._build_summaries()

    def _build_summaries(self) -> list[dict]:
        items = []
        for m in self.matches:
            close = (m.get("market") or {}).get("close_1x2_probs")
            edge_home = (m["probs"]["home"] - close[0]) if close else None
            ah = m.get("ah") or {}
            items.append({
                "match_id": m["match_id"], "league": m["league"], "league_name": m["league_name"],
                "season": m["season"], "date": m["date"], "home_team": m["home_team"], "away_team": m["away_team"],
                "home_goals": m["home_goals"], "away_goals": m["away_goals"], "result": m["result"],
                "probs": m["probs"], "fair_odds": m["fair_odds"], "market_close_1x2_probs": close,
                "edge_home": edge_home, "ah_model_home": ah.get("model_home_prob"),
                "ah_market_home": ah.get("market_home_prob"),
            })
        items.sort(key=lambda x: (x["season"], x["date"], x["match_id"]), reverse=True)
        return items

    def enriched_match(self, match_id: str) -> dict:
        base = self.match_index[match_id]
        return enrich_match(base)

    def preview(self, match_id: str) -> dict:
        # Cached per match so a public GET never triggers repeated LLM spend.
        if match_id in self.preview_cache:
            return self.preview_cache[match_id]
        record = self.match_index[match_id]
        preview = generate_preview(record, provider=provider_from_env())
        preview["match_id"] = match_id
        self.preview_cache[match_id] = preview
        return preview


def enrich_match(m: dict) -> dict:
    """Add derived edges, overround/movement stats and heuristic integrity flags."""
    close = (m.get("market") or {}).get("close_1x2_probs")
    open_odds = (m.get("market") or {}).get("open_1x2")
    close_odds = (m.get("market") or {}).get("close_1x2")
    probs = m["probs"]
    ah = m.get("ah") or {}
    edge = None
    overround_value = None
    open_move = None
    if close:
        edge = {"home": probs["home"] - close[0], "draw": probs["draw"] - close[1], "away": probs["away"] - close[2]}
    if close_odds:
        try:
            overround_value = overround(close_odds) - 1.0
        except ValueError:
            overround_value = None
    if open_odds and close:
        try:
            open_probs = remove_margin(open_odds, method="multiplicative")
            open_move = {"home": close[0] - open_probs[0], "draw": close[1] - open_probs[1], "away": close[2] - open_probs[2]}
        except ValueError:
            open_move = None
    flags = []
    if edge and abs(edge["home"]) >= 0.12:
        flags.append({"code": "model_market_divergence", "severity": "watch",
                      "label": "Model vs closing home probability gap is at least 12 points"})
    if overround_value is not None and overround_value >= 0.08:
        flags.append({"code": "high_margin", "severity": "watch", "label": "Closing 1X2 overround is at least 8%"})
    if open_move and abs(open_move["home"]) >= 0.08:
        flags.append({"code": "sharp_line_move", "severity": "info",
                      "label": "Closing home probability moved at least 8 points from the opening line"})
    result = dict(m)
    result["edge"] = edge
    result["market_stats"] = {"overround_1x2_close": overround_value, "open_to_close_move": open_move}
    result["flags"] = flags
    result["flags_note"] = "Heuristic screen for analyst review only; not evidence of integrity risk."
    return result


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------
class ConvertRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    odds: float | str
    format: Literal["decimal", "fractional", "american"] = "decimal"


class MarginRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    odds: list[float] = Field(min_length=2, max_length=20)
    method: Literal["multiplicative", "power", "shin"] = "multiplicative"


class EvRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    probability: float = Field(ge=0.0, le=1.0)
    odds: float = Field(gt=1.0)
    stake: float = Field(default=1.0, gt=0.0)
    bankroll: float | None = Field(default=None, ge=0.0)
    kelly_fraction: float = Field(default=0.25, gt=0.0, le=1.0)


class SettleAhRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    side: Literal["home", "away"]
    line: float
    home_goals: int = Field(ge=0)
    away_goals: int = Field(ge=0)
    odds: float = Field(gt=1.0)
    stake: float = Field(default=1.0, gt=0.0)


class LiveSessionRequest(BaseModel):
    replay_id: str
    speed: float = Field(default=6.0, ge=1.0, le=120.0)


def _tick_payload(engine: InPlayEngine, events: list[dict] | None = None) -> dict:
    snap = engine.snapshot()
    snap["events"] = events or []
    snap["type"] = "tick"
    return snap


def _event_time(event: dict) -> float:
    return float(event["minute"]) + float(event["second"]) / 60.0


def _replay_summary(replay: dict) -> dict:
    return {
        "replay_id": str(replay["replay_id"]), "match_id": replay["match_id"], "date": replay["date"],
        "competition": replay["competition"], "home_team": replay["home_team"], "away_team": replay["away_team"],
        "final_score": replay["final_score"], "counts": replay["counts"], "events_count": len(replay["events"]),
        "baseline": replay["baseline"], "xg": replay.get("xg"), "pre_match_champion": replay.get("pre_match_champion"),
        "pre_match_source": replay.get("pre_match_source"),
    }


def create_app(artifacts_dir: Path | None = None, frontend_dir: Path | None = None) -> FastAPI:
    store = ArtifactStore(artifacts_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield

    app = FastAPI(
        title="LineProof API",
        version=__version__,
        description=(
            "Research-only football probability, odds math, walk-forward backtest, in-play replay and grounded preview API. "
            "Not betting advice."
        ),
        lifespan=lifespan,
    )
    app.state.store = store
    app.state.sessions = {}
    app.add_middleware(GZipMiddleware, minimum_size=800)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    frontend = Path(frontend_dir or FRONTEND_DIST)

    # ---------------- meta ----------------
    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {
            "status": "ok", "version": __version__, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "matches": len(store.matches), "replays": len(store.replays), "has_backtest": bool(store.backtest),
            "disclaimer": DISCLAIMER,
        }

    @app.get("/api/meta", tags=["meta"])
    def meta() -> dict:
        seasons = sorted({m["season"] for m in store.matches})
        leagues = [{"code": code, "name": info["name"], "country": info["country"]} for code, info in LEAGUES.items()]
        return {
            "project": "LineProof", "version": __version__, "disclaimer": DISCLAIMER,
            "seasons": seasons, "leagues": leagues, "match_count": len(store.matches),
            "replay_count": len(store.replays), "model_version": store.backtest.get("version", "lineproof-v1"),
            "generated_at": store.backtest.get("generated_at"),
            "methods": [
                "Dixon-Coles time-decayed Poisson", "Elo and Glicko-1 ratings", "Multinomial logistic and LightGBM",
                "Validation-only ensemble weights and calibration", "Walk-forward 3-season backtest",
                "Pinnacle closing no-vig benchmark", "In-play Poisson replay", "Grounded preview with numeric verifier",
            ],
        }

    # ---------------- matches ----------------
    @app.get("/api/matches", tags=["matches"])
    def list_matches(
        league: str | None = None, season: str | None = None, team: str | None = None,
        q: str | None = None, page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict:
        items = store.summaries
        if league:
            items = [m for m in items if m["league"].lower() == league.lower()]
        if season:
            items = [m for m in items if m["season"] == season]
        query = (team or q or "").strip().lower()
        if query:
            items = [m for m in items if query in m["home_team"].lower() or query in m["away_team"].lower()]
        total = len(items)
        start = (page - 1) * page_size
        pages = max(1, math.ceil(total / page_size))
        return {"items": items[start:start + page_size], "total": total, "page": page, "page_size": page_size, "pages": pages}

    @app.get("/api/matches/{match_id}", tags=["matches"])
    def get_match(match_id: str) -> dict:
        if match_id not in store.match_index:
            raise HTTPException(status_code=404, detail="Match not found")
        return store.enriched_match(match_id)

    @app.get("/api/matches/{match_id}/preview", tags=["matches"])
    def get_preview(match_id: str) -> dict:
        if match_id not in store.match_index:
            raise HTTPException(status_code=404, detail="Match not found")
        return store.preview(match_id)

    # ---------------- odds tools ----------------
    @app.post("/api/odds/convert", tags=["odds"])
    def odds_convert(req: ConvertRequest) -> dict:
        try:
            if req.format == "decimal":
                decimal = float(req.odds)
            elif req.format == "fractional":
                decimal = fractional_to_decimal(str(req.odds))
            else:
                decimal = AmericanOdds(int(float(req.odds))).to_decimal()
            if not math.isfinite(decimal) or decimal <= 1.0:
                raise ValueError("Decimal odds must be finite and greater than 1.0")
            implied = implied_probability(decimal)
            return {
                "decimal": round(decimal, 4), "fractional": decimal_to_fractional(decimal),
                "american": decimal_to_american(decimal), "implied_probability": round(implied, 6),
            }
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/odds/margin", tags=["odds"])
    def odds_margin(req: MarginRequest) -> dict:
        try:
            implied = [implied_probability(o) for o in req.odds]
            booksum = overround(req.odds)
            probs = remove_margin(req.odds, method=req.method)
            return {
                "method": req.method, "booksum": round(booksum, 6), "margin": round(booksum - 1.0, 6),
                "implied_probabilities": [round(p, 6) for p in implied],
                "fair_probabilities": [round(p, 6) for p in probs],
                "fair_odds": [round(fair_odds(p), 4) for p in probs],
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/odds/ev", tags=["odds"])
    def odds_ev(req: EvRequest) -> dict:
        try:
            ev = expected_value(req.probability, req.odds, req.stake)
            implied = implied_probability(req.odds)
            full_kelly = kelly_fraction(req.probability, req.odds)
            return {
                "implied_probability": round(implied, 6), "probability_edge": round(req.probability - implied, 6),
                "expected_value": round(ev, 4), "expected_value_per_unit": round(ev / req.stake, 6),
                "expected_value_pct": round(100.0 * ev / req.stake, 3), "fair_odds": round(fair_odds(max(req.probability, 1e-9)), 4),
                "kelly_full_fraction": round(full_kelly, 6),
                "kelly_stake": round(kelly_stake(req.bankroll, req.probability, req.odds, req.kelly_fraction), 4) if req.bankroll is not None else None,
                "kelly_fraction_setting": req.kelly_fraction,
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/odds/settle-ah", tags=["odds"])
    def odds_settle_ah(req: SettleAhRequest) -> dict:
        try:
            settled = asian_handicap_settlement(req.side, req.line, req.home_goals, req.away_goals, req.odds, req.stake)
            return {
                "side": req.side, "line": req.line, "score": {"home": req.home_goals, "away": req.away_goals},
                "odds": req.odds, "stake": settled.stake, "result": settled.result,
                "profit": round(settled.profit, 4), "returned": round(settled.returned, 4),
                "roi_pct": round(100.0 * settled.profit / settled.stake, 3),
            }
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # ---------------- backtest / models / monitoring ----------------
    @app.get("/api/backtest/summary", tags=["backtest"])
    def backtest_summary() -> dict:
        bt = store.backtest
        return {
            "version": bt.get("version"), "generated_at": bt.get("generated_at"), "methodology": bt.get("methodology"),
            "folds": bt.get("folds"), "metrics": bt.get("metrics"), "j1_external": bt.get("j1_external"),
        }

    @app.get("/api/backtest/calibration", tags=["backtest"])
    def backtest_calibration() -> dict:
        bt = store.backtest
        return {"calibration": bt.get("calibration"), "xg": store.xg, "metrics_ece": {
            m: {"model": bt.get("metrics", {}).get(m, {}).get("model_vs_market", {}).get("ece"),
                "market": bt.get("metrics", {}).get(m, {}).get("market", {}).get("ece")}
            for m in ("1x2", "ou25", "ah")
        }}

    @app.get("/api/backtest/strategies", tags=["backtest"])
    def backtest_strategies() -> dict:
        return {"strategies": store.backtest.get("strategies"), "thresholds": store.backtest.get("methodology", {}).get("strategy_thresholds")}

    @app.get("/api/models", tags=["models"])
    def models() -> dict:
        registry = store.registry
        champion = next((m for m in registry.get("models", []) if m.get("status") == "champion"), None)
        return {
            "registry": registry, "champion": champion,
            "xg": {k: v for k, v in store.xg.items() if k not in ("coefficients",)} if store.xg else {},
            "xg_coefficients": store.xg.get("coefficients", []),
            "inplay_params": store.inplay_params,
        }

    @app.get("/api/monitoring/overview", tags=["models"])
    def monitoring() -> dict:
        return {
            "monitoring": store.monitoring, "benchmark": store.benchmark,
            "calibration": store.backtest.get("calibration"),
            "metrics": {m: {
                "model_vs_market": store.backtest.get("metrics", {}).get(m, {}).get("model_vs_market"),
                "market": store.backtest.get("metrics", {}).get(m, {}).get("market"),
            } for m in ("1x2", "ou25", "ah")},
        }

    # ---------------- live replay ----------------
    @app.get("/api/live/replays", tags=["live"])
    def list_replays() -> dict:
        return {"items": [_replay_summary(r) for r in store.replays]}

    @app.get("/api/live/replays/{replay_id}", tags=["live"])
    def get_replay(replay_id: str) -> dict:
        replay = store.replay_index.get(str(replay_id))
        if replay is None:
            raise HTTPException(status_code=404, detail="Replay not found")
        return replay

    @app.post("/api/live/sessions", tags=["live"])
    def create_session(req: LiveSessionRequest) -> dict:
        replay = store.replay_index.get(str(req.replay_id))
        if replay is None:
            raise HTTPException(status_code=404, detail="Replay not found")
        now = time.time()
        sessions = app.state.sessions
        for stale in [sid for sid, item in sessions.items() if now - float(item.get("created", 0)) > 3600]:
            sessions.pop(stale, None)
        if len(sessions) >= 200:
            raise HTTPException(status_code=429, detail="Too many live replay sessions; try again shortly.")
        session_id = uuid.uuid4().hex[:12]
        sessions[session_id] = {"replay_id": str(req.replay_id), "speed": float(req.speed), "created": now}
        return {
            "session_id": session_id, "ws_url": f"/ws/live/{session_id}", "replay_id": str(req.replay_id),
            "speed": float(req.speed), "home_team": replay["home_team"], "away_team": replay["away_team"],
        }

    @app.websocket("/ws/live/{session_id}")
    async def live_socket(ws: WebSocket, session_id: str) -> None:
        session = app.state.sessions.get(session_id)
        if session is None:
            await ws.close(code=4404)
            return
        replay = store.replay_index.get(session["replay_id"])
        if replay is None:
            await ws.close(code=4404)
            return
        await ws.accept()
        engine = InPlayEngine(replay["baseline"], params=store.inplay_params or None)
        events = replay["events"]
        # Apply kickoff and send initial snapshot.
        kickoff = [e for e in events if e["type"] == "kickoff"]
        for ev in kickoff:
            engine.apply_event("kickoff", minute=ev["minute"], second=ev["second"])
        initial = _tick_payload(engine, kickoff)
        initial["type"] = "snapshot"
        initial["replay"] = _replay_summary(replay)
        initial["control"] = {"speed": session["speed"], "paused": False, "max_speed": 120.0}
        await ws.send_json(initial)

        state = {"speed": float(session["speed"]), "paused": False, "closed": False}
        queue: asyncio.Queue = asyncio.Queue()

        async def reader() -> None:
            try:
                while True:
                    message = await ws.receive_json()
                    await queue.put(message)
            except WebSocketDisconnect:
                await queue.put({"action": "_disconnect"})
            except Exception:
                await queue.put({"action": "_disconnect"})

        reader_task = asyncio.create_task(reader())

        async def handle_control(message: dict) -> None:
            action = message.get("action")
            if action == "pause":
                state["paused"] = True
            elif action == "resume":
                state["paused"] = False
            elif action == "set_speed":
                try:
                    state["speed"] = float(min(120.0, max(1.0, float(message.get("speed", state["speed"])))))
                except (TypeError, ValueError):
                    pass
            elif action == "_disconnect":
                state["closed"] = True
                return
            await ws.send_json({"type": "control", "control": {"paused": state["paused"], "speed": state["speed"]}})

        # Build an ordered list of steps that preserves replay event order while
        # inserting match-minute clock ticks. This keeps first-half stoppage events
        # before half-time and second-half stoppage events before full-time.
        steps: list[dict] = []
        next_tick = 1
        markers = {"half_time", "second_half", "full_time"}
        for ev in events:
            etype = ev["type"]
            if etype == "kickoff":
                continue
            raw_t = _event_time(ev)
            if etype in ("half_time", "second_half"):
                target = 45.0
            elif etype == "full_time":
                target = 90.0
            else:
                target = min(90.0, raw_t)
            while next_tick < 90 and next_tick < target - 1e-9:
                steps.append({"kind": "tick", "t": float(next_tick), "event": None, "raw_t": float(next_tick)})
                next_tick += 1
            steps.append({"kind": "event", "t": target, "event": ev, "raw_t": raw_t})
            if etype in ("half_time", "second_half"):
                next_tick = max(next_tick, 46)
            elif etype not in markers:
                next_tick = max(next_tick, int(math.floor(raw_t)) + 1)
        if not any(e["type"] == "full_time" for e in events):
            while next_tick < 90:
                steps.append({"kind": "tick", "t": float(next_tick), "event": None, "raw_t": float(next_tick)})
                next_tick += 1
            steps.append({"kind": "event", "t": 90.0, "raw_t": 90.0,
                          "event": {"minute": 90, "second": 0, "type": "full_time", "team": None, "player": None, "detail": None}})

        async def wait_until(target_time: float) -> bool:
            """Wait until engine clock reaches target_time; returns False if disconnected."""
            while not state["closed"] and engine.minute < target_time - 1e-9:
                if state["paused"]:
                    message = await queue.get()
                    await handle_control(message)
                    if state["closed"]:
                        return False
                    continue
                delay = max(0.005, (target_time - engine.minute) / max(state["speed"], 1.0))
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=delay)
                    await handle_control(message)
                    if state["closed"]:
                        return False
                except asyncio.TimeoutError:
                    break
            return not state["closed"]

        try:
            announced_finished = False
            for step in steps:
                if state["closed"]:
                    break
                target = min(90.0, float(step["t"]))
                if not await wait_until(target):
                    break
                if state["closed"]:
                    break
                applied: list[dict] = []
                if step["kind"] == "tick":
                    engine.advance(target)
                else:
                    ev = step["event"]
                    etype = ev["type"]
                    if etype == "full_time":
                        engine.apply_event(
                            etype, team=ev.get("team"), minute=ev["minute"], second=ev.get("second", 0),
                            player=ev.get("player"), detail=ev.get("detail"),
                        )
                    else:
                        event_clock = min(90.0, float(step["raw_t"]))
                        if engine.minute < event_clock - 1e-9:
                            engine.advance(event_clock)
                        engine.apply_event(
                            etype, team=ev.get("team"), minute=ev["minute"], second=ev.get("second", 0),
                            player=ev.get("player"), detail=ev.get("detail"),
                        )
                    applied = [ev]
                payload = _tick_payload(engine, applied)
                payload["control"] = {"speed": state["speed"], "paused": state["paused"], "max_speed": 120.0}
                payload["clock_seconds"] = target * 60.0
                await ws.send_json(payload)
                if engine.status == "fulltime":
                    await ws.send_json({"type": "finished", **engine.snapshot(), "control": {"speed": state["speed"], "paused": state["paused"]}})
                    announced_finished = True
                    break
            if not announced_finished:
                await ws.send_json({"type": "finished", **engine.snapshot()})
        except WebSocketDisconnect:
            pass
        except Exception:
            state["closed"] = True
        finally:
            state["closed"] = True
            app.state.sessions.pop(session_id, None)
            reader_task.cancel()
            try:
                await ws.close()
            except Exception:
                pass

    # ---------------- SPA hosting ----------------
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found")
        if frontend.exists():
            try:
                candidate = (frontend / full_path).resolve()
                candidate.relative_to(frontend.resolve())
            except (ValueError, OSError):
                raise HTTPException(status_code=404, detail="Not found")
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            index = frontend / "index.html"
            if index.exists():
                return FileResponse(index)
        return JSONResponse({
            "name": "LineProof API", "version": __version__, "docs": "/docs",
            "message": "Frontend build not found. Run `npm run build` in frontend/ or use /docs.",
        })

    return app


app = create_app()
