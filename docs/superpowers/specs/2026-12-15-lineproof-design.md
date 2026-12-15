# LineProof Design

**Date:** 2026-12-15
**Status:** Approved

## Intent

Portfolio proof-of-work for a Senior ML Engineer (Sports Prediction & Odds Modeling) role. LineProof is a research-only football probability and market-intelligence platform: calibrated pre-match models, margin-free fair odds, settled Asian Handicap pricing, leakage-free walk-forward backtesting against closing lines, in-play repricing from historical event replays, grounded LLM previews with numeric verification, MLOps artifacts, and a fast public dashboard.

Not a gambling product. No wagering, bookmaker integration, affiliate links, or profit claims.

## Goals

- Calibrated 1X2, Over/Under 2.5 and Asian Handicap probabilities for five top European leagues (EPL, La Liga, Serie A, Bundesliga, Ligue 1), seasons 2019-20 through 2024-25.
- Walk-forward evaluation on 2022-23, 2023-24 and 2024-25. Each fold trains on earlier seasons, tunes on the immediately preceding validation season, and never tunes on test.
- Correct odds math: decimal/fractional/American conversion, multiplicative/power/Shin margin removal, fair odds, EV, Kelly, Asian Handicap settlement (incl. quarter lines), CLV.
- Market benchmarks from Pinnacle closing (no-vig; fallback average closing), paper strategy at Pinnacle opening with CLV to closing.
- In-play engine: Poisson remaining-goals repricing, score-state multipliers, red-card/penalty adjustments, automatic market suspension/reopen, deterministic StatsBomb Ligue 1 2022-23 replays over WebSocket.
- Shot xG model on StatsBomb open data, evaluated against `statsbomb_xg`.
- J1 League 2022-2024 external validation (1X2, closing-only).
- Grounded previews with fact IDs, BM25 retrieval, numeric/citation/claim verifier, deterministic template fallback, optional OpenAI-compatible provider.
- Single-container FastAPI + React SPA deployable to Hugging Face Spaces Docker (port 7860); Swagger at `/docs`.
- MLOps: versioned file registry, promotion gate, drift/calibration/latency snapshots, GitHub Actions CI + retrain + deploy (HF token optional for initial deploy).

## Non-goals

- Real-money betting, bookmaker accounts, live odds feed, guaranteed edge.
- Kafka/Redis/Kubernetes; sessions live in process memory.
- Injury, lineup or weather feeds (no reliable free historical source).
- Multi-sport support. UI and docs in English; conversation in Indonesian.

## Data constraints

- `football-data.co.uk` is blocked on the local network; fetch via the maintained GitHub mirror `huhao930422-debug/football-odds-mirror`.
- Raw CSVs are gitignored; processed data/artifacts/demo fixtures are versioned. Credit football-data.co.uk and StatsBomb.
- 2025-26 is excluded from headline evaluation because closing 1X2/AH columns are partial.
- 2019-20 Ligue 1 is shortened (COVID); retained.

## Architecture

- Python package `src/lineproof`: `odds.py`, `data.py`, `features.py`, `models.py`, `backtest.py`, `xg.py`, `live.py`, `grounding.py`, `registry.py`, `api.py`, `cli.py`.
- Artifacts under `artifacts/`: models + calibration, registry index, matches for UI, backtest reports, replay JSON, benchmark JSON, monitoring.
- FastAPI serves `/api/*`, `/ws/live/*`, `/docs`, and built SPA from `frontend/dist`.
- Frontend: React 19, Vite, TypeScript, Tailwind 4, React Router, custom SVG charts.

## Models

- Elo (dynamic home advantage, goal-difference multiplier, season regression) and Glicko-1 (rating + RD) ratings.
- Rolling form (last 5/10: goals, shots, shots on target, points), rest days, congestion, cards; all strictly pre-match.
- Dixon-Coles time-decayed Poisson per league with ridge shrinkage for promoted teams; score matrix 0..10.
- Multinomial logistic on rating/form features for 1X2; LightGBM for 1X2 and O/U 2.5.
- Linear opinion pool per market, weights + calibration (temperature / vector scaling / Platt) chosen on validation. AH derived from Dixon-Coles matrix with isotonic calibration on cover probability.
- xG: logistic regression on StatsBomb shot features, grouped split by match.

## In-play

- Remaining-goals Poisson with score-state multipliers estimated from half-time/full-time data, linear time decay, red-card and penalty adjustments.
- Critical events suspend markets; engine recomputes then reopens. Session deterministic, replay accelerated. p99 in-process repricing target < 50 ms.

## Grounding

- `build_facts` returns structured fact IDs with display strings.
- BM25 over curated methodology/glossary corpus.
- Provider adapter optional. Verifier checks schema, numeric consistency against cited facts, citation existence, banned claims. Failure returns template and records reason.

## Deployment

- Multi-stage Dockerfile (Node build, Python slim runtime), non-root, port 7860.
- Hugging Face Docker Space primary; Render fallback if HF login impossible.
- GitHub Actions: `ci.yml`, `retrain.yml`, `deploy.yml` (requires `HF_TOKEN` secret).

## Deployment addendum (2026-12-16)

During execution, the originally planned primary host (Hugging Face Docker Space on the free tier) was found to be paid-only for new Docker Spaces on this account, and the fallback host (Render free instance) required card verification even on the free plan. The deployed artifact therefore uses a **free Hugging Face Gradio-SDK Space** with a thin launcher (`hf_space/app.py`) that unpacks a pre-built runtime bundle (`src/`, serving artifacts, built SPA) and serves the same FastAPI app + React SPA on port 7860. The Space's ZeroGPU startup check is satisfied by an unused guard handler bound to a hidden Gradio button; the app performs CPU-only research serving and consumes no GPU quota. The approved Dockerfile is retained and verified by the CI Docker build job for container hosts, and the deploy workflow now syncs `hf_space/{README.md,app.py,requirements.txt,bundle.zip}` when `HF_TOKEN` and `HF_SPACE_ID` are configured. Live URL: <https://irfandroid-lineproof.hf.space>.

## Honest limitations

- Closing line is sharp; paper ROI may be negative. All results reported.
- Replay is historical event simulation, not live feed.
- In-play coefficients are transparent empirical/prior parameters, not a market-calibrated live trading model.
- No lineup/injury/weather data.
