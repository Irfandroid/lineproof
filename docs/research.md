# LineProof — Research Notes & Role Mapping

**Date:** 2026-12-15 · **Target role:** Senior Machine Learning Engineer – Sports Prediction & Odds Modeling (TRUESCORE / Box Billiards Indonesia, Glints)

This note records the research behind the project: job requirements, domain references, data-source constraints, and an honest mapping from each requirement to what was built. It is also a study guide for the role's technical assessment (odds conversion, margin removal, EV, Asian Handicap settlement) and take-home (predictive model + calibration report).

## 1. Role research summary

- **Title:** Senior Machine Learning Engineer – Sports Prediction & Odds Modeling.
- **Company/entity:** TRUESCORE, listed on Glints under Box Billiards Indonesia (Media Production, 11–50 employees), on-site Jakarta Utara, contract, Rp15–30 jt/month.
- **Stated experience:** 3–5 years; minimum 4 years AI/ML/Data Science including at least 2 years in sports prediction or odds pricing; portfolio backtested on ≥ 2 seasons.
- **Core scope:** pre-match 1X2 / Asian Handicap / Over-Under probabilities; Elo/Glicko/Pi-rating and xG; calibration (log loss, Brier, CLV); in-play sub-second repricing with automatic suspension on goals, red cards, penalties; margin removal, sharp reference lines, odds movement and anomaly detection; leakage-free backtesting; grounded LLM match previews (RAG, hallucination control); data pipelines, CI/CD, model registry, shadow/A-B, drift monitoring, retraining; FastAPI, Docker, Kubernetes, cloud.
- **Hiring process:** CV/portfolio screen → 60-minute technical assessment (odds conversion, margin removal, EV, Asian Handicap settlement) → 5-day take-home (predictive model + probability calibration report) → technical interview (take-home, real-time system design, football knowledge) → final interview with CTO/leadership.
- **Fit note:** this portfolio demonstrates domain depth and end-to-end engineering, but it does not replace the stated years of sports-prediction experience. Treat the role as a stretch application and let the deployed work speak for itself.

## 2. Requirement-to-evidence matrix

| JD requirement | LineProof evidence | File / page |
|---|---|---|
| 1X2, Asian Handicap, Over/Under models | Dixon-Coles score matrix → 1X2, O/U 2.5, AH effective cover; calibrated blends | `models.py`, `/matches`, `/backtest` |
| Elo, Glicko, Pi-rating-style ratings | Dynamic Elo (home advantage, goal-diff multiplier, season regression), Glicko-1 rating + RD | `features.py` |
| Expected Goals (xG) | Logistic shot xG on 3,685 StatsBomb shots; evaluated against StatsBomb xG | `xg.py`, `/model`, `/backtest` |
| Event features, congestion, cards | Rolling shots/SOT/goals/form, rest days, 14-day congestion, yellow/red cards | `features.py` |
| Lineups, injuries, weather | Deliberately excluded: no reliable free historical source; documented limitation | `docs/model_card.md` |
| Calibration: log loss, Brier, CLV | Log loss, Brier, RPS, ECE, reliability diagrams, CLV/paper ROI on identical rows | `evaluation.py`, `backtest.py`, `/backtest` |
| Closing-line benchmark | Pinnacle closing no-vig multiplicative (average fallback); Pinnacle opening for strategy | `markets.py`, `backtest.py` |
| Leakage-free backtesting | Date-grouped chronological features; walk-forward folds; validation-only tuning; no odds in features; leakage tests | `features.py`, `tests/test_features.py` |
| In-play sub-second repricing | Remaining-goals Poisson; p99 0.69 ms in-process across 2,376 ticks | `live.py`, `artifacts/benchmark.json` |
| Market suspension / reopening | State machine: goal, penalty, red card, disallowed goal suspend for one match-minute then reopen | `live.py`, `tests/test_live.py`, `/live` |
| Margin removal, EV, Kelly, AH settlement | Multiplicative/power/Shin margin removal, EV, Kelly, quarter-line settlement, CLV utilities | `odds.py`, `/lab`, API `/api/odds/*` |
| Odds movement & anomaly detection | Opening→closing no-vig move, overround, heuristic flags (model-market gap, margin, sharp move) | `api.py` (`enrich_match`), `/matches/:id` |
| LLM previews with grounding & RAG | Structured fact IDs, BM25 retriever, template composer, optional OpenAI-compatible provider, numeric/citation/banned-claim verifier, deterministic fallback | `grounding.py`, `tests/test_grounding.py` |
| Data pipelines | Mirror fetch, canonical parser incl. half-time scores, StatsBomb fetcher, replay preparation | `data.py`, `xg.py`, `replays.py` |
| CI/CD, registry, versioning | Pytest CI, frontend build, Docker build; file registry with SHA-256 and promotion gate; retrain/deploy workflows | `.github/workflows/`, `registry.py` |
| Shadow evaluation / A-B | Challenger diagnostics in backtest (component metrics stored); promotion gate; no traffic splitting (documented) | `artifacts/backtest.json`, `pipeline.py` |
| Monitoring: drift, calibration, latency | PSI on key features, calibration by season, latency benchmark, alerts | `pipeline.py`, `ops.py`, `/model` |
| Low-latency API, WebSocket | FastAPI REST + WebSocket replay, OpenAPI `/docs`, GZip, TestClient WS test | `api.py`, `tests/test_api.py` |
| Docker, Linux, cloud | Multi-stage Dockerfile, non-root, healthcheck, Hugging Face Docker Space deploy | `Dockerfile`, `.github/workflows/deploy.yml` |
| Technical leadership / communication | Model card, calibration report, honest limitations, reproducible CLI, research notes | `README.md`, `docs/`, `reports/` |
| Major European & Asian leagues | Five European leagues 2019-20→2024-25; J1 League 2022–2024 external validation | `config.py`, `backtest.py` |
| Multi-sport, live feed integration | Out of scope; replay clearly labeled historical simulation | README limitations |

## 3. Domain notes (technical-assessment study sheet)

### 3.1 Odds formats

- **Decimal** `o`: total return per unit stake; implied probability `1/o`; must be > 1.
- **Fractional** `a/b`: profit `a` per `b` staked; decimal `1 + a/b`.
- **American:** positive `+A` → decimal `1 + A/100`; negative `−A` → decimal `1 + 100/A`.
- **Example:** decimal 2.50 ↔ fractional 3/2 ↔ American +150 ↔ raw implied 40%.

### 3.2 Margin (overround) and removal

For prices `o_i`, booksum `S = Σ 1/o_i = 1 + margin`.

- **Multiplicative:** `p_i = (1/o_i) / S`. Simple, preserves proportionality, ignores favourite-longshot bias.
- **Power:** find `k` such that `Σ (1/o_i)^k = 1`; `p_i = (1/o_i)^k`. Shrinks longshot probabilities more than favourites.
- **Shin (1993):** models insider trading. With `q_i = 1/o_i`, find `z ∈ [0,1)` such that `Σ [sqrt(z² + 4(1−z) q_i² / S) − z] / [2(1−z)] = 1`. Raises favourite probability relative to multiplicative and lowers longshots.
- **Fair odds** = `1/p`. For two-way AH, pushes cancel so normalized no-vig probabilities equal effective active-win probability.

### 3.3 Expected value and Kelly

- `EV = p·o − 1` per unit stake.
- Full Kelly fraction `f* = (p·o − 1)/(o − 1)` when positive, else 0. Fractional Kelly (e.g., 25%) reduces variance and model-error sensitivity.
- **Trap:** EV is only as good as `p`. If the model is worse than the closing line, large EV disagreements often mean the model is wrong — as our 1X2 paper strategy demonstrates.

### 3.4 Asian Handicap settlement

Line is applied to the home team (negative = home gives goals). Quarter lines (`.25`, `.75`) split the stake across adjacent half/whole lines:

| Home line | Result | Home bet outcome |
|---|---|---|
| −0.25 | Draw | Half loss (half stake on 0 pushes, half on −0.5 loses) |
| −0.75 | Home wins by 1 | Half win (half on −0.5 wins, half on −1 pushes) |
| −1.0 | Home wins by 1 | Push |
| +0.25 | Draw | Half win |
| −1.5 | Home wins by 2 | Full win |

Effective home cover probability excludes push mass: `(p_win + 0.5 p_halfwin) / (p_win + 0.5 p_halfwin + p_loss + 0.5 p_halfloss)`.

### 3.5 Closing line value (CLV)

`CLV = taken odds / closing odds − 1` on the same selection and line. For AH with line movement, only compare when the closing line is unchanged (our implementation) or price the line move separately. Positive CLV indicates beating the closing price; it is necessary but not sufficient for long-run profit after limits, stake sizing and variance. Our AH subset shows +0.74% mean CLV but −2.50% ROI at opening prices — a useful cautionary example.

### 3.6 Probability scoring

- **Log loss** (cross-entropy): strictly proper, punishes confident errors; lower is better. Baseline reference: uniform 1X2 = `ln 3 ≈ 1.0986`; market closing 1X2 ≈ 0.963.
- **Brier score:** mean squared error of probability vector; lower is better.
- **RPS (ranked probability score):** ordinal version for H/D/A; lower is better.
- **ECE / reliability diagram:** bins predictions and compares mean prediction with observed frequency; ECE is weighted mean absolute gap. Calibration can be good while discrimination (log loss vs market) is weaker.

## 4. Data sources and constraints research

| Source | Access finding | Use |
|---|---|---|
| football-data.co.uk | Blocked by Indonesian ISP (KOMDIGI trust-positive page) during research; direct fetch failed TLS/HTTP; GitHub mirror accessible | Avoided runtime dependency; training fetches GitHub mirror `huhao930422-debug/football-odds-mirror` (MIT code, data attributed to football-data.co.uk) |
| Mirror coverage | 5 top European leagues 2019-20→2024-25 complete for 1X2, O/U 2.5, AH opening+closing; 2025-26 closing 1X2/AH partial | Use 2019-20→2024-25 (10,707 matches); exclude 2025-26 from evaluation |
| J1 League mirror | `all-seasons.csv`, closing odds only (PSCH/PSCD/PSCA, AvgCH...) for 2015–2024 | External 1X2 calibration validation (2022–2024, n=996) |
| StatsBomb Open Data | Public GitHub JSON events: 147 matches across Ligue 1 2022/23 (32), World Cup 2022 (64), Euro 2024 (51); shots include `statsbomb_xg`; 32 Ligue 1 matches align in date and score with mirror fixtures | xG training/evaluation and 8 in-play replay timelines |
| Half-time scores | Present in mirror CSVs (`HTHG`,`HTAG`) for 10,706 of 10,707 matches | Empirical second-half score-state multipliers |

## 5. Key findings from the build

1. **Pinnacle opening/closing prices are nearly complete** for 2019-20→2024-25 (small missingness in O/U opening; rows without prices are excluded from strategy metrics rather than imputed).
2. **Calibration is achievable; beating the close is not.** Across 5,330 out-of-sample matches, ECE is 0.021 (1X2), 0.023 (O/U), 0.032 (AH), yet closing-market log loss is better in all three (1.0078 vs 0.9628; 0.6865 vs 0.6659; 0.6996 vs 0.6911).
3. **AH is the closest market.** Dixon-Coles goal grids plus validation-only isotonic calibration get within 0.0085 log loss of Pinnacle closing AH.
4. **Naive EV staking is a trap.** Comparing a pure model to opening Pinnacle prices produces 12,039 paper bets and −7.22% ROI; AH CLV is positive on unchanged-line quotes (+0.74%) but ROI is still negative (−2.50%).
5. **xG needs richer inputs.** A 13-feature shot-geometry logistic model is calibrated (ECE 0.034) but clearly below StatsBomb xG (AUC 0.7645 vs 0.8207), reinforcing the value of freeze-frame/player features.
6. **In-play mechanics are cheap; calibration is the hard part.** Remaining-goals Poisson repricing runs at 0.69 ms p99 in-process; the suspension state machine and empirical multipliers are transparent, but the replay is not validated against live in-play prices.

## 6. References

- Dixon, M. J. & Coles, S. G. (1997). *Modelling Association Football Scores and Inefficiencies in the Football Betting Market.* JRSS Series C.
- Elo, A. E. (1978). *The Rating of Chessplayers, Past and Present.*
- Glickman, M. E. (1999/2013). *The Glicko system / Example of the Glicko-2 system.*
- Shin, H. S. (1993). *Measuring the incidence of insider trading in a market for state-contingent claims.* Economic Journal.
- Kelly, J. L. (1956). *A New Interpretation of Information Rate.* Bell System Technical Journal.
- Brier, G. W. (1950). *Verification of forecasts expressed in terms of probability.* Monthly Weather Review.
- StatsBomb Open Data: <https://github.com/statsbomb/open-data>.
- Football-Data.co.uk: <https://www.football-data.co.uk/>.
- GitHub mirror: <https://github.com/huhao930422-debug/football-odds-mirror>.
