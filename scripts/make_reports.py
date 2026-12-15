"""Generate report figures and a readable calibration report from artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
REP = ROOT / "reports"
FIG = REP / "figures"


def load(name: str):
    return json.loads((ART / name).read_text(encoding="utf-8"))


def save_fig(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def reliability_plot(series, title: str, name: str, ncols: int = 1) -> None:
    cols = plt.cm.viridis(np.linspace(0.15, 0.85, max(3, ncols)))
    fig, ax = plt.subplots(figsize=(5.2, 4.4))
    ax.plot([0, 1], [0, 1], ls="--", color="#888888", lw=1, label="Perfect calibration")
    for i, (label, bins) in enumerate(series):
        pts = [b for b in bins if b.get("count", 0) > 0]
        if not pts:
            continue
        x = [b["mean_pred"] for b in pts]
        y = [b["frac_pos"] for b in pts]
        s = [max(14, min(90, b["count"] * 1.4)) for b in pts]
        ax.plot(x, y, marker="o", ms=4, lw=1.5, color=cols[i % len(cols)], label=label)
        ax.scatter(x, y, s=s, color=cols[i % len(cols)], alpha=0.35, edgecolors="none")
        for b in pts:
            ax.annotate(str(b["count"]), (b["mean_pred"], b["frac_pos"]), fontsize=6, color="#555555", xytext=(3, 4), textcoords="offset points")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Predicted probability")
    ax.set_ylabel("Observed frequency")
    ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.2)
    ax.legend(fontsize=7.5, loc="upper left")
    save_fig(fig, name)


def main() -> None:
    bt = load("backtest.json")
    xg = load("xg.json")
    bench = load("benchmark.json")
    params = load("inplay_params.json")
    reg = load("registry/index.json")
    REP.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)

    cal = bt["calibration"]
    reliability_plot(
        [("Home", cal["1x2"]["classes"]["home"]), ("Draw", cal["1x2"]["classes"]["draw"]), ("Away", cal["1x2"]["classes"]["away"])],
        "1X2 reliability (out-of-sample)", "reliability_1x2.png", ncols=3,
    )
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.2))
    for ax, (title, bins, color) in zip(axes, [
        ("Over 2.5 goals", cal["ou25"]["bins"], "#2a9d8f"),
        ("Asian Handicap home cover", cal["ah"]["bins"], "#e76f51"),
    ]):
        pts = [b for b in bins if b.get("count", 0) > 0]
        ax.plot([0, 1], [0, 1], ls="--", color="#888", lw=1)
        if pts:
            ax.plot([b["mean_pred"] for b in pts], [b["frac_pos"] for b in pts], marker="o", lw=1.6, color=color)
            ax.scatter([b["mean_pred"] for b in pts], [b["frac_pos"] for b in pts], s=[max(14, min(90, b["count"] * 1.2)) for b in pts], color=color, alpha=0.35, edgecolors="none")
        ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.grid(alpha=0.2)
        ax.set_title(title, fontsize=11); ax.set_xlabel("Predicted probability"); ax.set_ylabel("Observed frequency")
    save_fig(fig, "reliability_ou25_ah.png")

    # Log loss comparison bars
    markets = ["1x2", "ou25", "ah"]
    labels = ["1X2", "Over/Under 2.5", "Asian Handicap"]
    model_ll = [bt["metrics"][m]["model_vs_market"]["log_loss"] for m in markets]
    market_ll = [bt["metrics"][m]["market"]["log_loss"] for m in markets]
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = np.arange(len(markets)); width = 0.34
    ax.bar(x - width / 2, model_ll, width, label="LineProof model", color="#6a994e")
    ax.bar(x + width / 2, market_ll, width, label="Closing market (no-vig)", color="#bc6c25")
    for i, (a, b) in enumerate(zip(model_ll, market_ll)):
        ax.text(i - width / 2, a + 0.003, f"{a:.4f}", ha="center", fontsize=8)
        ax.text(i + width / 2, b + 0.003, f"{b:.4f}", ha="center", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylim(min(min(model_ll), min(market_ll)) * 0.93, max(max(model_ll), max(market_ll)) * 1.03)
    ax.set_ylabel("Log loss (lower is better)")
    ax.set_title("Out-of-sample log loss: model vs closing market (5,330 / 5,330 / 5,009 matched rows)", fontsize=10)
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.2)
    save_fig(fig, "logloss_vs_market.png")

    # CLV vs ROI bars
    st = bt["strategies"]
    names = ["1X2", "O/U 2.5", "Asian Handicap"]
    keys = ["1x2", "ou25", "ah"]
    clv = [(st[k]["mean_clv"] or 0) * 100 for k in keys]
    roi = [(st[k]["roi_open"] or 0) * 100 for k in keys]
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    x = np.arange(3); width = 0.34
    ax.bar(x - width / 2, clv, width, label="Mean CLV (opening → closing)", color="#457b9d")
    ax.bar(x + width / 2, roi, width, label="Paper ROI at opening prices", color="#e63946")
    ax.axhline(0, color="#333", lw=0.8)
    for i, (a, b) in enumerate(zip(clv, roi)):
        ax.text(i - width / 2, a + (0.15 if a >= 0 else -0.55), f"{a:+.2f}%", ha="center", fontsize=8)
        ax.text(i + width / 2, b + (0.15 if b >= 0 else -0.55), f"{b:+.2f}%", ha="center", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(names); ax.set_ylabel("Percent")
    ax.set_title("Paper strategy: CLV vs ROI (negative results reported)", fontsize=10)
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.2)
    save_fig(fig, "clv_vs_roi.png")

    # Markdown calibration report
    def fmt(v, d=4):
        return "n/a" if v is None else f"{v:.{d}f}"

    lines = []
    lines.append("# LineProof — Calibration & Backtest Report\n")
    lines.append(f"Generated from artifacts · model version `{bt['version']}` · walk-forward seasons {', '.join(bt['methodology']['seasons_evaluated'])}.\n")
    lines.append("**Research only. Not betting advice. No profitable-betting claim is made.**\n")
    lines.append("## 1. Headline metrics (identical matched rows, out-of-sample)\n")
    lines.append("| Market | n matched | Model log loss | Market log loss | Δ (model − market) | Model Brier | Market Brier | Model ECE | Market ECE |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for m, label in zip(markets, labels):
        b = bt["metrics"][m]
        mo, mk = b["model_vs_market"], b["market"]
        lines.append(f"| {label} | {b['n_market']} | {fmt(mo['log_loss'])} | {fmt(mk['log_loss'])} | {mo['log_loss'] - mk['log_loss']:+.4f} | {fmt(mo['brier'])} | {fmt(mk['brier'])} | {fmt(mo['ece'])} | {fmt(mk['ece'])} |")
    lines.append("\n**Interpretation.** The calibrated fundamental model does not beat the Pinnacle closing line on log loss in any of the three markets. It is well calibrated (ECE 0.021–0.032) and closest to the market in Asian Handicap. All results, including negative ones, are reported.\n")
    lines.append("## 2. Paper strategy and closing-line value\n")
    lines.append(f"Selection rule: bet the outcome with the highest model EV against Pinnacle opening prices when EV ≥ threshold (1X2 {bt['methodology']['strategy_thresholds']['1x2']:.1%}, O/U {bt['methodology']['strategy_thresholds']['ou25']:.1%}, AH {bt['methodology']['strategy_thresholds']['ah']:.1%}); flat one-unit stake; settle on actual results. CLV = taken opening odds / Pinnacle closing odds − 1. AH CLV only when the closing line is unchanged and quoted by Pinnacle.\n")
    lines.append("| Market | Paper bets | Hit rate | Mean CLV | Beat close | CLV n | ROI @ open | ROI @ close |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for k, label in [("1x2", "1X2"), ("ou25", "O/U 2.5"), ("ah", "Asian Handicap"), ("overall", "All markets")]:
        s = st[k]
        lines.append(f"| {label} | {s['n_bets']} | {fmt(s['hit_rate'], 3)} | {('%+.2f%%' % (s['mean_clv'] * 100)) if s['mean_clv'] is not None else 'n/a'} | {fmt(s['pct_beat_close'], 3)} | {s['n_clv']} | {('%+.2f%%' % (s['roi_open'] * 100)) if s['roi_open'] is not None else 'n/a'} | {('%+.2f%%' % (s['roi_close'] * 100)) if s['roi_close'] is not None else 'n/a'} |")
    lines.append("\n**Reading the result.** The 1X2 rule fires on almost every match because the pure model disagrees with a sharper market; it loses money. AH shows positive mean CLV (+0.74% on unchanged-line Pinnacle quotes) yet still negative paper ROI at opening prices. Beating the closing line on a subset is not the same as profitable betting.\n")
    lines.append("## 3. Calibration by test season (1X2)\n")
    lines.append("| Season | Model log loss | Market log loss | Model ECE | Market ECE |")
    lines.append("|---|---:|---:|---:|---:|")
    for season, b in bt["metrics"]["1x2"]["by_season"].items():
        lines.append(f"| {season} | {fmt(b['model']['log_loss'])} | {fmt(b['market']['log_loss'])} | {fmt(b['model']['ece'])} | {fmt(b['market']['ece'])} |")
    lines.append("\n## 4. J1 League external validation (closing-only 1X2)\n")
    j1 = bt.get("j1_external")
    if j1:
        b = j1["1x2"]
        lines.append(f"n = {b['n_market']} matches (seasons 2022–2024). Model log loss **{fmt(b['model_vs_market']['log_loss'])}** vs market **{fmt(b['market']['log_loss'])}**; model ECE {fmt(b['model_vs_market']['ece'])} vs market ECE {fmt(b['market']['ece'])}. Opening odds, O/U and AH are not available in this source, so no CLV is computed.\n")
    lines.append("## 5. Shot xG model (StatsBomb Open Data)\n")
    xm, xs = xg["metrics"]["model"], xg["metrics"]["statsbomb"]
    lines.append(f"{xg['n_shots']:,} shots across {xg['n_matches']} matches; match-grouped holdout of {xg['n_test']} shots. Features: distance, goal-mouth angle, body part, first-time, pressure, set piece and penalty flags.\n")
    lines.append("| Metric | LineProof logistic xG | StatsBomb xG |")
    lines.append("|---|---:|---:|")
    for key, label in [("log_loss", "Log loss"), ("brier", "Brier"), ("auc", "AUC"), ("ece", "ECE")]:
        lines.append(f"| {label} | {fmt(xm.get(key), 4)} | {fmt(xs.get(key), 4)} |")
    lines.append("\nThe simple geometry model is calibrated but below proprietary StatsBomb xG. It is displayed as replay context, not as a pre-match league feature.\n")
    lines.append("## 6. In-play engine parameters & latency\n")
    lines.append(f"Score-state multipliers estimated from {params.get('source_matches')} matches with half-time scores: " + ", ".join(f"`{k}` = {v:.3f}×" for k, v in params["state_multipliers"].items()) + f". Red card: team attack ×{params['red_card_attack']}, opponent attack ×{params['red_card_opponent_boost']}; suspension window {params['suspension_minutes']} match minutes.\n")
    lines.append(f"In-process repricing benchmark across {bench.get('replays')} replays × {bench.get('repeats')} repeats ({bench.get('n_ticks')} ticks): p50 **{bench.get('p50_ms')} ms**, p95 **{bench.get('p95_ms')} ms**, p99 **{bench.get('p99_ms')} ms**, max {bench.get('max_ms')} ms. Target p99 < {bench.get('target_p99_ms')} ms: {'met' if bench.get('meets_target') else 'not met'}. Network, cold-start and hosting overhead are excluded.\n")
    lines.append("## 7. Registry entry\n")
    for m in reg["models"]:
        lines.append(f"- `{m['version']}` — {m['status']} — log loss {fmt(m['metrics']['log_loss'])} / ECE {fmt(m['metrics']['ece'])} — artifact `{m['artifact']}` SHA-256 `{m['artifact_sha256'][:16]}…`")
    lines.append("\n## 8. What would change the conclusion\n")
    lines.append("- Opening/closing odds as market-anchored features (or a market-informed prior) might close the log-loss gap, but would make the model partly market-derived and must be reported as such.")
    lines.append("- Lineups, injuries, weather and live event feeds require paid or licensed data and were deliberately excluded.")
    lines.append("- Positive CLV on a subset needs out-of-sample replication across more seasons and bookmakers before any profitability claim.")
    (REP / "calibration_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote figures and reports/calibration_report.md")


if __name__ == "__main__":
    main()
