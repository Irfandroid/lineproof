# LineProof Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (native execution chosen).

**Goal:** Build, test, deploy LineProof — calibrated football probability models, odds lab, in-play replay engine, grounded previews, and public dashboard.

**Architecture:** Offline Python pipeline produces artifacts (models, reports, replay fixtures); FastAPI serves artifacts + live WebSocket sessions and the built React SPA; one Docker image deploys to Hugging Face Spaces.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, numpy/pandas/scipy/scikit-learn/LightGBM, pytest/httpx, React 19 + Vite + TypeScript + Tailwind 4, Docker, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-15-lineproof-design.md`

## Global Constraints

- Research-only; no gambling integration, no profit claims; visible disclaimer.
- No lookahead: features for match day use only earlier matches; tuning only on validation, never test.
- Runtime needs no API key or network; LLM provider optional with deterministic template fallback.
- Deploy port 7860; SPA served by FastAPI; `/docs` available.
- Data: 5 leagues 2019-20..2024-25; test 2022-23..2024-25; StatsBomb Ligue 1 2022-23 replays; J1 2022-2024 external.
- UI/docs English; portfolio evidence must be truthful.

## Review Focus

- Quarter-line AH settlement and push/half-win/half-loss return math.
- Margin-removal methods returning valid probabilities summing to 1 for extreme/incomplete odds.
- Leakage: future matches, closing odds, and current match never enter features; promoted teams handled.
- Live state machine: suspension on critical events, score changes, half/full time, invalid replay input.
- Grounding verifier: hallucinated numbers, fabricated citations, banned claims, provider timeout -> template fallback.

---

### Task 1: Scaffold + odds math core
- Create pyproject, package skeleton, `.gitignore`, git repo.
- Write failing tests for conversions, margin removal (multiplicative/power/Shin), EV/Kelly, AH settlement.
- Implement `src/lineproof/odds.py`; run pytest; commit.

### Task 2: Data + features
- `data.py`: fetch mirror CSVs (5 leagues, J1, StatsBomb sample), parse canonical matches with opening/closing 1X2, O/U, AH; data quality report.
- `features.py`: Elo, Glicko, rolling form, rest/congestion, cards, no-lookahead test; test passing; commit.

### Task 3: Models + walk-forward backtest
- `models.py`: Dixon-Coles, logistic 1X2, LightGBM 1X2/O-U, ensemble + calibration; tests for matrix normalization, contracts, determinism.
- `backtest.py`: 3-season walk-forward, market benchmark, CLV/paper strategy, J1 external, reports/figures.
- `xg.py`: StatsBomb shot xG model + evaluation.
- `registry.py`: artifact registry + promotion gate; tests; commit.

### Task 4: In-play engine + replays
- `live.py`: remaining-goals Poisson, suspension state machine, session ticks.
- Prepare >=6 StatsBomb Ligue 1 2022-23 replay fixtures.
- Tests for goal/red card/penalty/suspension/fulltime + latency benchmark; commit.

### Task 5: Grounding
- `grounding.py`: facts, BM25 retrieval, template composer, provider adapter, verifier.
- Mock provider tests: valid, wrong number, fake citation, banned claim, timeout; commit.

### Task 6: API
- `api.py`: health, meta, matches, preview, odds tools, backtest, models, monitoring, live replays + WebSocket; tests with TestClient; commit.

### Task 7: Frontend
- Scaffold Vite React TS Tailwind in `frontend/`; design system; routes `/`, `/matches`, `/matches/:id`, `/live`, `/backtest`, `/lab`, `/model`; API client + live WS.
- Typecheck/build; browser verification; commit.

### Task 8: Packaging, CI, deploy, docs
- Multi-stage Dockerfile + local container healthcheck.
- GitHub Actions ci/retrain/deploy; README, research, model card, limitations.
- Create GitHub repo, push, deploy HF Space, verify public URL via browser, capture results; commit.
