# LineProof — Calibration & Backtest Report

Generated from artifacts · model version `lineproof-v1` · walk-forward seasons 2022-23, 2023-24, 2024-25.

**Research only. Not betting advice. No profitable-betting claim is made.**

## 1. Headline metrics (identical matched rows, out-of-sample)

| Market | n matched | Model log loss | Market log loss | Δ (model − market) | Model Brier | Market Brier | Model ECE | Market ECE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1X2 | 5330 | 1.0078 | 0.9628 | +0.0449 | 0.6020 | 0.5723 | 0.0208 | 0.0140 |
| Over/Under 2.5 | 5330 | 0.6865 | 0.6659 | +0.0205 | 0.2466 | 0.2367 | 0.0226 | 0.0178 |
| Asian Handicap | 5009 | 0.6996 | 0.6911 | +0.0085 | 0.2511 | 0.2490 | 0.0323 | 0.0195 |

**Interpretation.** The calibrated fundamental model does not beat the Pinnacle closing line on log loss in any of the three markets. It is well calibrated (ECE 0.021–0.032) and closest to the market in Asian Handicap. All results, including negative ones, are reported.

## 2. Paper strategy and closing-line value

Selection rule: bet the outcome with the highest model EV against Pinnacle opening prices when EV ≥ threshold (1X2 3.0%, O/U 3.0%, AH 2.0%); flat one-unit stake; settle on actual results. CLV = taken opening odds / Pinnacle closing odds − 1. AH CLV only when the closing line is unchanged and quoted by Pinnacle.

| Market | Paper bets | Hit rate | Mean CLV | Beat close | CLV n | ROI @ open | ROI @ close |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1X2 | 4826 | 0.275 | -0.57% | 0.463 | 4826 | -10.93% | -10.15% |
| O/U 2.5 | 3756 | 0.424 | -0.68% | 0.429 | 3756 | -6.80% | -6.24% |
| Asian Handicap | 3457 | 0.470 | +0.74% | 0.535 | 2258 | -2.50% | -5.21% |
| All markets | 12039 | 0.378 | -0.33% | 0.466 | 10840 | -7.22% | -7.77% |

**Reading the result.** The 1X2 rule fires on almost every match because the pure model disagrees with a sharper market; it loses money. AH shows positive mean CLV (+0.74% on unchanged-line Pinnacle quotes) yet still negative paper ROI at opening prices. Beating the closing line on a subset is not the same as profitable betting.

## 3. Calibration by test season (1X2)

| Season | Model log loss | Market log loss | Model ECE | Market ECE |
|---|---:|---:|---:|---:|
| 2022-23 | 1.0208 | 0.9749 | 0.0417 | 0.0157 |
| 2023-24 | 1.0007 | 0.9525 | 0.0256 | 0.0323 |
| 2024-25 | 1.0013 | 0.9606 | 0.0241 | 0.0229 |

## 4. J1 League external validation (closing-only 1X2)

n = 996 matches (seasons 2022–2024). Model log loss **1.0800** vs market **1.0559**; model ECE 0.0304 vs market ECE 0.0180. Opening odds, O/U and AH are not available in this source, so no CLV is computed.

## 5. Shot xG model (StatsBomb Open Data)

3,685 shots across 147 matches; match-grouped holdout of 747 shots. Features: distance, goal-mouth angle, body part, first-time, pressure, set piece and penalty flags.

| Metric | LineProof logistic xG | StatsBomb xG |
|---|---:|---:|
| Log loss | 0.3215 | 0.2952 |
| Brier | 0.0930 | 0.0865 |
| AUC | 0.7645 | 0.8207 |
| ECE | 0.0337 | 0.0307 |

The simple geometry model is calibrated but below proprietary StatsBomb xG. It is displayed as replay context, not as a pre-match league feature.

## 6. In-play engine parameters & latency

Score-state multipliers estimated from 10706 matches with half-time scores: `home_lead_2plus` = 1.086×, `home_lead_1` = 1.000×, `draw` = 0.950×, `away_lead_1` = 1.028×, `away_lead_2plus` = 1.086×. Red card: team attack ×0.65, opponent attack ×1.25; suspension window 1.0 match minutes.

In-process repricing benchmark across 8 replays × 3 repeats (2376 ticks): p50 **0.2899 ms**, p95 **0.3996 ms**, p99 **0.6918 ms**, max 11.9925 ms. Target p99 < 50.0 ms: met. Network, cold-start and hosting overhead are excluded.

## 7. Registry entry

- `lineproof-v1` — champion — log loss 1.0078 / ECE 0.0208 — artifact `models/folds.joblib` SHA-256 `413b14a5f47a9f52…`

## 8. What would change the conclusion

- Opening/closing odds as market-anchored features (or a market-informed prior) might close the log-loss gap, but would make the model partly market-derived and must be reported as such.
- Lineups, injuries, weather and live event feeds require paid or licensed data and were deliberately excluded.
- Positive CLV on a subset needs out-of-sample replication across more seasons and bookmakers before any profitability claim.