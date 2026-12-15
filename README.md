# LineProof

**Calibrated football probabilities, margin-free odds, leakage-free walk-forward backtests, and an in-play replay engine — built as a research-only portfolio project for sports prediction and odds modeling.**

[Live demo](https://irfandroid-lineproof.hf.space) · [API docs](https://irfandroid-lineproof.hf.space/docs) · [GitHub](https://github.com/Irfandroid/lineproof) · [Calibration report](reports/calibration_report.md) · [Model card](docs/model_card.md) · [Research notes](docs/research.md)

> **Research only. Not betting advice.** LineProof accepts no wagers, has no bookmaker integration or affiliate links, and makes no claim of profitable betting. Negative results are reported alongside positive ones.

![Log loss vs closing market](reports/figures/logloss_vs_market.png)

## Results at a glance

Out-of-sample walk-forward test: seasons **2022-23, 2023-24, 2024-25** across **Premier League, La Liga, Serie A, Bundesliga, Ligue 1** (5,330 matches). Benchmark: Pinnacle closing no-vig probabilities on identical rows. Lower log loss is better.

| Market | n matched | Model log loss | Market log loss | Model Brier | Market Brier | Model ECE | Market ECE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1X2 | 5,330 | 1.0078 | **0.9628** | 0.6020 | 0.5723 | 0.0208 | 0.0140 |
| Over / Under 2.5 | 5,330 | 0.6865 | **0.6659** | 0.2466 | 0.2367 | 0.0226 | 0.0178 |
| Asian Handicap | 5,009 | 0.6996 | **0.6911** | 0.2511 | 0.2490 | 0.0323 | 0.0195 |

**Honest reading:** the model is well calibrated (ECE 0.021–0.032) but does **not** beat the Pinnacle closing line on log loss in any market. Asian Handicap is closest (+0.0085 log loss). The pure fundamental model is a calibrated baseline, not a sharper-than-market oracle.

### Paper strategy and closing line value

Rule: take the highest-EV outcome versus Pinnacle **opening** prices when EV ≥ 3% (1X2, O/U) or 2% (AH), flat 1-unit stake, settled on actual results. CLV compares opening price with Pinnacle closing price; AH CLV is counted only when the closing line is unchanged.

| Market | Paper bets | Hit rate | Mean CLV | Beat close | ROI @ open | ROI @ close |
|---|---:|---:|---:|---:|---:|---:|
| 1X2 | 4,826 | 27.5% | −0.57% | 46.3% | −10.93% | −10.15% |
| Over / Under 2.5 | 3,756 | 42.4% | −0.68% | 42.9% | −6.80% | −6.24% |
| Asian Handicap | 3,457 | 47.0% | **+0.74%** (n=2,258) | 53.5% | −2.50% | −5.21% |
| All markets | 12,039 | 37.8% | −0.33% | 46.6% | −7.22% | −7.77% |

**Reading the result:** 1X2 triggers on 91% of matches because the model disagrees with a sharper market — and loses money. Asian Handicap shows positive mean CLV on unchanged-line quotes yet still negative paper ROI. Beating the close on a subset is not the same as making money.

![CLV vs ROI](reports/figures/clv_vs_roi.png)

### Other evidence

| Study | Result |
|---|---|
| **J1 League external validation** (2022–2024, closing-only 1X2, n=996) | Model log loss 1.0800 vs market 1.0559; model ECE 0.0304. Calibrated, still behind the closing line. No CLV possible (no opening prices). |
| **Shot xG model** (StatsBomb Open Data: 3,685 shots, 147 matches, 3 competitions) | Match-grouped holdout (747 shots): logistic xG log loss 0.3215 / AUC 0.7645 / ECE 0.0337 vs StatsBomb xG 0.2952 / 0.8207 / 0.0307. Calibrated, below proprietary xG. |
| **In-play repricing latency** (2,376 ticks across 8 replays × 3 repeats) | p50 **0.29 ms**, p95 **0.40 ms**, p99 **0.69 ms**, max 11.99 ms in-process. Network and cold start excluded. Target p99 < 50 ms met. |
| **In-play parameters** (10,706 matches with half-time scores) | Second-half goal multipliers: home leads 2+ 1.086×, home leads 1 1.000×, level 0.950×, away leads 1 1.028×, away leads 2+ 1.086×; red card attack ×0.65, opponent ×1.25; 1 match-minute suspension window. |
| **Grounded previews** | Every preview passes schema, fact-ID, doc-ID, numeric-consistency and banned-claim verification. Template fallback is deterministic; an LLM provider is optional and never required. |

![Reliability 1X2](reports/figures/reliability_1x2.png)
![Reliability O/U and AH](reports/figures/reliability_ou25_ah.png)

## What is inside

- **Match Lab** — browse 5,330 out-of-sample fixtures; model 1X2, O/U 2.5 and AH prices beside margin-free closing market probabilities.
- **Match detail** — probability bars, fair odds, closing-line comparison, AH effective cover, scoreline heatmap, Elo/Glicko/form/rest, market movement, heuristic flags, and a grounded preview with fact IDs, citations and verification badge.
- **Live Replay** — 8 real Ligue 1 2022-23 matches from StatsBomb Open Data replayed over WebSocket. Remaining-goals Poisson repricing, empirical score-state multipliers, red-card adjustments, automatic market suspension on goals/penalties/red cards, live fair odds and latency readout. Historical simulation, not a live feed.
- **Backtest** — three walk-forward folds, log loss/Brier/RPS/ECE vs closing market, reliability diagrams, per-season and per-league splits, paper CLV/ROI table, J1 external validation and xG evaluation.
- **Odds Lab** — interactive decimal/fractional/American converter, margin remover (multiplicative / power / Shin), EV + Kelly sizing, settlement-aware Asian Handicap calculator including quarter lines.
- **Model & Ops** — champion model card, artifact hash, fold weights, registry and promotion gate, xG coefficients, in-play parameters, latency benchmark, PSI drift and calibration watch.
- **API** — FastAPI REST + WebSocket with OpenAPI at `/docs`.

## Architecture

```text
frontend/  React 19 + Vite + TypeScript + Tailwind 4 SPA (custom SVG charts)
   │  REST /api/*                      │  WebSocket /ws/live/{session}
   ▼                                   ▼
FastAPI (single container, port 7860)
   ├─ /api/matches, /preview           ArtifactStore (matches, backtest, replays, registry, monitoring)
   ├─ /api/odds/*                      odds.py (margin removal, EV, Kelly, AH settlement)
   ├─ /api/backtest/*, /models, /monitoring
   ├─ InPlayEngine                     remaining-goals Poisson + suspension state machine
   ├─ GroundingService                 facts + BM25 + verifier + optional LLM adapter
   └─ Static SPA + Swagger /docs

Offline pipeline (lineproof all)
   fetch mirror ──► canonical matches ──► leakage-free features (Elo, Glicko, form, rest)
        │                                      │
        │                                      ▼
        │                         walk-forward folds: Dixon-Coles / logistic / LightGBM
        │                         validation-only pool weights + temperature / Platt / isotonic
        │                                      │
        │                                      ▼
        │                         artifacts/: matches, backtest, models, registry, monitoring
        ├─ StatsBomb events ──► shot xG model + 8 in-play replays
        └─ half-time data ──► in-play multipliers + latency benchmark
```

## Quick start

Requires Python 3.12+ and Node 24+ (Node only for the frontend).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  ·  macOS/Linux: source .venv/bin/activate
pip install -e ".[train,dev]"

# run tests
pytest

# reproduce the full research pipeline (fetch -> train -> xG -> replays -> benchmark)
lineproof all

# regenerate figures and reports/calibration_report.md
python scripts/make_reports.py

# build frontend
cd frontend && npm ci && npm run build && cd ..

# serve app + API + SPA on http://127.0.0.1:7860
lineproof serve --port 7860
```

Artifacts are committed so the app can be served without the raw dataset or training dependencies. `lineproof all` needs network access to GitHub (mirror + StatsBomb Open Data).

### Tests

```bash
pytest
```

Coverage includes odds conversions, margin removal (multiplicative/power/Shin), EV/Kelly, Asian Handicap settlement edge cases (quarter lines, push, half-win, half-loss), canonical CSV parsing, no-lookahead feature tests (future mutation and same-day isolation), Dixon-Coles matrix properties, model contract and joblib round-trip, registry promotion gate, xG feature extraction and training, in-play state machine (goal, red card, penalty, suspension/reopen, half/full time), replay timeline extraction, grounding verifier (hallucinated numbers, fake citations, banned claims, provider timeout), REST endpoints, WebSocket session, and SPA fallback.

### Docker

```bash
docker build -t lineproof .
docker run --rm -p 7860:7860 lineproof
# health: http://127.0.0.1:7860/api/health
```

Multi-stage build (Node frontend build → Python slim runtime), non-root user, healthcheck, runtime installs only serving dependencies. The image build is verified in GitHub Actions CI; the live Space below uses the lighter free path because Hugging Face Docker Spaces require a paid plan on this account.

### Live deployment (Hugging Face Gradio SDK Space)

**Live:** <https://irfandroid-lineproof.hf.space> · **Swagger:** <https://irfandroid-lineproof.hf.space/docs>

Hugging Face now treats Docker Spaces as paid and locks CPU Basic for new Spaces on free accounts, while free ZeroGPU Spaces require the Gradio SDK runtime. LineProof therefore ships a thin launcher in `hf_space/`:

- `scripts/build_space_bundle.py` packages the Python source, serving artifacts (no training-only joblib) and the built React SPA into `hf_space/bundle.zip` (~1.8 MB).
- `hf_space/app.py` unpacks the bundle to `/tmp/lineproof_runtime`, adds `src/` to `sys.path`, creates the same FastAPI + SPA app, sends the ZeroGPU startup report and serves it with uvicorn on port 7860.
- `hf_space/README.md` holds the Space metadata (`sdk: gradio`, `app_file: app.py`); `hf_space/requirements.txt` lists runtime dependencies.

```bash
cd frontend && npm ci && npm run build && cd ..
python scripts/build_space_bundle.py
# upload hf_space/README.md, app.py, requirements.txt, bundle.zip to the Space root
# (web UI upload works; or `hf upload Irfandroid/lineproof hf_space ...` with a write token)
```

The Space runs CPU-only research serving; its `@spaces.GPU` guard is bound to a hidden, never-clicked Gradio handler purely to satisfy the ZeroGPU startup check and consumes no GPU quota. For a standard container host, use the `Dockerfile` directly (Render/Fly/Cloud Run/self-hosted); note Render currently asks for card verification even on its free instance tier.

CI/CD:

- `.github/workflows/ci.yml` — pytest, frontend type-check/build, Docker build (all passing).
- `.github/workflows/retrain.yml` — weekly/manual fetch → train → backtest → xG → replays → benchmark, tests, evaluation gate, artifact upload.
- `.github/workflows/deploy.yml` — builds the frontend + Space bundle and pushes `hf_space/{README.md,app.py,requirements.txt,bundle.zip}` to the Space when repository secret `HF_TOKEN` and repository variable `HF_SPACE_ID` exist; otherwise skips cleanly. The current live Space was published manually via the Space upload UI, so auto-deploy awaits those two repository settings.

Optional grounded LLM provider (OpenAI-compatible, never required):

```bash
LLM_API_KEY=...  LLM_BASE_URL=https://api.openai.com/v1  LLM_MODEL=gpt-4o-mini
```

Without a key, previews are generated by the deterministic template and verified the same way. Any provider failure, invalid JSON, hallucinated number, unknown citation or banned claim triggers fallback.

## Data & attribution

- **Results and odds:** [football-data.co.uk](https://www.football-data.co.uk/) via the maintained GitHub mirror [`huhao930422-debug/football-odds-mirror`](https://github.com/huhao930422-debug/football-odds-mirror) (the original site is blocked by the local ISP in Indonesia; the mirror is fetched at training time only). Seasons 2019-20 → 2024-25, five leagues, 10,707 matches. 2025-26 is excluded because closing 1X2/AH columns in the mirror are partial.
- **Event data and xG benchmark:** [StatsBomb Open Data](https://github.com/statsbomb/open-data) — Ligue 1 2022/23, FIFA World Cup 2022, UEFA Euro 2024. 3,685 shots / 147 matches. Our logistic xG model is evaluated against StatsBomb's published xG values; StatsBomb xG is not redistributed as a feature of the league models.
- **J1 League:** closing 1X2 odds from the same mirror, 2015–2024 (3,225 matches).
- **Fonts:** Geist and Geist Mono, SIL Open Font License (`frontend/public/fonts/OFL.txt`).

Raw CSVs are gitignored; committed artifacts are derived outputs. Code is MIT licensed; underlying data remains subject to its publishers' terms.

## Repository layout

```text
src/lineproof/
  config.py      constants, seasons, folds, league metadata
  data.py        mirror fetch, canonical CSV parsing (incl. half-time scores), dataset build
  features.py    leakage-free Elo, Glicko-1, rolling form, rest, congestion
  models.py      Dixon-Coles, logistic, LightGBM, blends, temperature/Platt/isotonic calibration
  markets.py     opening/closing odds extraction and no-vig probabilities
  backtest.py    walk-forward, metrics, paper strategies, J1 external, UI match export
  evaluation.py  log loss, Brier, RPS, ECE, reliability bins
  odds.py        conversions, margin removal, EV, Kelly, AH settlement, CLV
  xg.py          StatsBomb fetch, shot features, logistic xG, evaluation
  live.py        in-play engine, score-state multipliers, suspension state machine
  replays.py     StatsBomb event timeline extraction and replay preparation
  grounding.py   facts, BM25 corpus, template composer, verifier, LLM adapter
  registry.py    file registry and promotion gate
  pipeline.py    end-to-end training orchestration + monitoring snapshot
  ops.py         in-play artifact refresh + latency benchmark
  api.py         FastAPI REST, WebSocket replay, SPA hosting
  cli.py         lineproof train | xg | replays | bench | all | serve
frontend/        React 19 + Vite + TypeScript + Tailwind 4 dashboard
hf_space/        Gradio-SDK launcher for the live Hugging Face Space (app.py, metadata, bundle)
scripts/         fetch/train helpers, report generator, Space bundle builder
artifacts/       committed model/backtest/replay/monitoring artifacts
reports/         calibration report, summary, figures
docs/            research notes, model card, superpowers spec + plan
```

## Limitations and honest notes

- Closing lines are sharp. The model is calibrated but loses to Pinnacle closing log loss in all three markets; no profitability claim is made.
- No lineup, injury, suspension or weather feeds were available; features cover results, shots, cards, rest, congestion and ratings.
- In-play replays are historical simulations with an accelerated clock, not a live feed. In-play coefficients are transparent empirical/prior parameters, not a market-calibrated live trading model.
- In-play latency numbers are in-process on the host CPU; hosting cold-start and network latency are excluded.
- The xG model is deliberately simple and below StatsBomb's proprietary xG.
- The paper strategy ignores stake sizing, limits, execution effects and taxes.
- Sessions, preview cache and drift snapshot are in-process / file-based; there is no Kafka, Redis, Kubernetes or real-time model-serving infrastructure.
- 2022-23 1X2 model weights lean on Dixon-Coles/logistic; by 2024-25 LightGBM carries 30% of the 1X2 pool and 70% of O/U. All fold weights are stored in `artifacts/backtest.json`.

## Evidence

- Full test suite: see CI / run `pytest` (67 tests). GitHub Actions CI (pytest + frontend build + Docker build) passing.
- Live site: <https://irfandroid-lineproof.hf.space> (FastAPI + React SPA served via the Gradio-SDK Space launcher). Swagger: <https://irfandroid-lineproof.hf.space/docs>.
- Verified live: `/api/health`, `/api/matches`, `/api/matches/{id}/preview` (template, 28 numeric claims verified), `/api/odds/margin` (Shin probabilities sum to 1), `/api/backtest/summary`, all seven SPA routes, and a full WebSocket replay from kickoff to full-time including stoppage-time goals (last repricing 0.15 ms, 5–2 final score, no browser console errors).
- Calibration & backtest report: [reports/calibration_report.md](reports/calibration_report.md).
- Model card: [docs/model_card.md](docs/model_card.md). Research notes and role-to-feature mapping: [docs/research.md](docs/research.md).

Built by **Muhamad Irfan Afriyansyah** as an end-to-end sports prediction & odds modeling portfolio project.
