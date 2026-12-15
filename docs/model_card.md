# LineProof Model Card

**Version:** lineproof-v1 · **Updated:** 2026-12-15 · **Research only, not betting advice**

## 1. Intended use

Research and portfolio demonstration of calibrated pre-match football probabilities, fair-odds pricing, closing-line benchmarking, and in-play repricing. Intended users are reviewers evaluating ML/quant engineering practice and developers inspecting a reference implementation.

**Not intended for:** placing wagers, automated betting, pricing real customer markets, bookmaker risk decisions, or any claim of sustained profitability. The model does not ingest live data and has no betting execution integration.

## 2. Models

| Component | Description | Role |
|---|---|---|
| Dixon-Coles Poisson (per league) | Time-decayed bivariate Poisson goal model (ξ=0.0018, L2=0.05, rho bounded ±0.15), fitted independently per league on prior seasons | 1X2, O/U 2.5, Asian Handicap score grid, λ features |
| Elo | Dynamic Elo, K=20, home advantage 60, goal-difference multiplier, 20% season regression | Rating difference feature and logistic input |
| Glicko-1 | Rating + rating deviation (RD floor 50, season regression 15%, RD +30 capped 350) | Rating uncertainty features |
| Rolling form / schedule | Last 5/10 points, goals, shots, shots on target; rest days; 14-day congestion; yellow/red cards | Logistic / LightGBM features |
| Multinomial logistic | Standardised engineered features (median imputer + scaler) | 1X2 component |
| LightGBM | 1X2 multiclass (220 trees) and O/U 2.5 binary (180 trees), shallow regularised trees | 1X2 and O/U components |
| Linear opinion pool | Convex weights selected by log loss on the validation season | 1X2: DC + logistic + LightGBM; O/U: DC + LightGBM |
| Calibration | Temperature scaling (1X2); Platt scaling (O/U); isotonic regression on active cover outcome (AH, push mass excluded) | Validation-only |
| Shot xG (supporting) | Logistic regression on 13 shot features from StatsBomb Open Data | Replay context / xG study, not a pre-match league feature |
| In-play engine | Remaining-goals Poisson + empirical second-half score-state multipliers + documented red-card priors (attack ×0.65, opponent ×1.25) + 1 match-minute suspension window | Live replay repricing |

## 3. Training data & folds

- **Main dataset:** five top European leagues (E0, SP1, I1, D1, F1), seasons 2019-20 through 2024-25, 10,707 matches (10,706 with half-time scores). Source: football-data.co.uk via GitHub mirror `huhao930422-debug/football-odds-mirror` (commit `e68fa8f`).
- **No odds inputs:** opening odds, closing odds, market probabilities and AH lines are never model features; they are used only for evaluation and paper strategy settlement.
- **Walk-forward folds (test season ← train seasons / validation season):**
  - 2022-23 ← 2019-20, 2020-21 / 2021-22 (train 3,551; validation 1,826; test 1,826)
  - 2023-24 ← 2019-20 → 2021-22 / 2022-23 (train 5,377; validation 1,826; test 1,752)
  - 2024-25 ← 2019-20 → 2022-23 / 2023-24 (train 7,203; validation 1,752; test 1,752)
- Pool weights and calibrators are fitted only on the validation season and frozen for test. Component models are fitted on train only.
- **Features are strictly pre-match:** all features for a date are computed from state before that date; match-date results update state only afterwards. No closing-line, fixture or future information enters features.
- **J1 external validation:** J1 League 2015–2024, closing-only 1X2 (test 2022–2024; n=996). Same code path, no opening odds, O/U or AH available.

## 4. Out-of-sample metrics (2022-23 → 2024-25, identical matched rows)

| Market | n | Model log loss | Market log loss | Model Brier | Market Brier | Model ECE | Market ECE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1X2 | 5,330 | 1.0078 | 0.9628 | 0.6020 | 0.5723 | 0.0208 | 0.0140 |
| O/U 2.5 | 5,330 | 0.6865 | 0.6659 | 0.2466 | 0.2367 | 0.0226 | 0.0178 |
| Asian Handicap | 5,009 | 0.6996 | 0.6911 | 0.2511 | 0.2490 | 0.0323 | 0.0195 |

1X2 model vs market additionally reports RPS 0.2073 vs 0.1932 and accuracy 51.0% vs 54.7% on matched rows (from `artifacts/backtest.json`). Market benchmark: Pinnacle closing no-vig via multiplicative margin removal, average closing fallback. AH pushes are excluded from active cover outcomes.

**Headline conclusion:** well-calibrated probabilities, but the closing market is sharper on log loss in every market. The gap is largest for 1X2 and smallest for Asian Handicap.

## 5. Paper strategy (not a trading strategy)

Flat 1-unit paper bets on the highest-EV outcome vs Pinnacle opening prices when EV ≥ 3% (1X2, O/U) or ≥ 2% (AH). CLV = opening price / Pinnacle closing price − 1; AH only when closing line unchanged and Pinnacle-quoted.

| Market | Bets | Hit rate | Mean CLV | CLV n | ROI @ open |
|---|---:|---:|---:|---:|---:|
| 1X2 | 4,826 | 27.5% | −0.57% | 4,826 | −10.93% |
| O/U 2.5 | 3,756 | 42.4% | −0.68% | 3,756 | −6.80% |
| Asian Handicap | 3,457 | 47.0% | +0.74% | 2,258 | −2.50% |
| All | 12,039 | 37.8% | −0.33% | 10,840 | −7.22% |

## 6. Supporting evidence

- **J1 external:** model log loss 1.0800 vs market 1.0559, model ECE 0.0304, n=996.
- **xG model:** 3,685 shots / 147 matches; holdout 747 shots. Model log loss 0.3215, Brier 0.0930, AUC 0.7645, ECE 0.0337 vs StatsBomb xG 0.2952 / 0.0865 / 0.8207 / 0.0307.
- **In-play latency:** 2,376 ticks across 8 replays × 3 repeats; p50 0.29 ms, p95 0.40 ms, p99 0.69 ms, max 11.99 ms in-process.
- **Drift snapshot:** PSI of key features between 2019-20→2021-22 reference and 2024-25: elo_diff 0.1026, form5_points_home 0.0056, form5_points_away 0.0111, rest_days_home 0.1473, glicko_diff 0.0275, total_goals 0.0020 — all stable.

## 7. Known limitations & risks

- Fundamental model only; no lineups, injuries, weather, transfer news or live event data.
- 2025-26 excluded due to partial closing odds in the mirror.
- Linear pool weights varied across folds, with LightGBM gaining weight in 2024-25; fold parameters are stored in `artifacts/backtest.json`.
- Calibration is measured in-sample-of-competition (same five leagues) and may degrade under league shift or rule changes.
- Paper strategy ignores limits, stake sizing, line movement execution, taxes and bookmaker account restrictions.
- In-play replays are historical simulations; the in-play model is not validated against live in-play market prices.
- Grounded previews explain model and market facts; they do not add external news. Optional LLM output is verified numerically and by citation, with deterministic fallback.

## 8. Ethical, legal and governance notes

- Research and education only. No wagering, bookmaker integration, affiliate links or gambling promotion.
- Sports betting is regulated or prohibited in many jurisdictions, including Indonesia. The project does not facilitate betting.
- Heuristic flags in the UI are screens for analyst review, not evidence of match-fixing or integrity risk.
- Model registry: `artifacts/registry/index.json`; promotion gate requires no log-loss regression and ECE ≤ max(0.06, incumbent ECE + 0.015).
- Retraining is orchestratable via `.github/workflows/retrain.yml`; serving reads committed artifacts and performs no online learning.
