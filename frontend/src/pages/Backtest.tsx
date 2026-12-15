import { useState } from "react";
import { CheckCircle, Info, Warning } from "@phosphor-icons/react";
import { useApi } from "../hooks";
import type { BacktestSummary, CalibrationResponse, Meta, StrategiesResponse } from "../types";
import { num, pct } from "../format";
import { Chip, ErrorBox, Eyebrow, KeyValue, Loading, PageHeader, SectionTitle, StatBlock } from "../components/ui";
import { ReliabilityChart, type Series } from "../components/charts";

const MARKETS = [
  { key: "1x2", label: "1X2" },
  { key: "ou25", label: "Over / Under 2.5" },
  { key: "ah", label: "Asian Handicap" },
];
const STRAT_LABEL: Record<string, string> = { "1x2": "1X2", ou25: "Over/Under 2.5", ah: "Asian Handicap", overall: "All markets" };

function Delta({ value }: { value: number }) {
  const modelWorse = value > 0;
  return <span className={`tabular ${modelWorse ? "text-coral" : "text-lime"}`}>{value > 0 ? "+" : ""}{num(value, 4)}</span>;
}

export default function Backtest() {
  const summary = useApi<BacktestSummary>("/api/backtest/summary");
  const calibration = useApi<CalibrationResponse>("/api/backtest/calibration");
  const strategies = useApi<StrategiesResponse>("/api/backtest/strategies");
  const meta = useApi<Meta>("/api/meta");
  const [splitMarket, setSplitMarket] = useState<"1x2" | "ou25" | "ah">("1x2");

  if (summary.loading || calibration.loading || strategies.loading) return <Loading label="Loading backtest report" />;
  if (summary.error || calibration.error || strategies.error || !summary.data || !calibration.data || !strategies.data) {
    return <ErrorBox message={summary.error || calibration.error || strategies.error || "Backtest artifacts unavailable"} onRetry={() => { summary.reload(); calibration.reload(); strategies.reload(); }} />;
  }

  const bt = summary.data;
  const cal = calibration.data;
  const st = strategies.data.strategies;
  const xg = cal.xg ?? {};
  const j1 = bt.j1_external;
  const cal1 = cal.calibration?.["1x2"] ?? {};
  const calOu = cal.calibration?.["ou25"] ?? {};
  const calAh = cal.calibration?.["ah"] ?? {};

  const series1x2: Series[] = [
    { label: "Home", color: "#c8ff3d", bins: cal1.classes?.home ?? [] },
    { label: "Draw", color: "#ffb454", bins: cal1.classes?.draw ?? [] },
    { label: "Away", color: "#7dd3fc", bins: cal1.classes?.away ?? [] },
  ];
  const seriesOu: Series[] = [{ label: "Over 2.5", color: "#c8ff3d", bins: calOu.bins ?? [] }];
  const seriesAh: Series[] = [{ label: "Home cover", color: "#c8ff3d", bins: calAh.bins ?? [] }];

  const splitBlock = bt.metrics?.[splitMarket];
  const strategyRows = ["1x2", "ou25", "ah", "overall"].map((k) => ({ key: k, ...(st?.[k] ?? {}) }));
  const th = st?.thresholds ?? strategies.data.thresholds ?? {};
  const leagueName = (code: string) => meta.data?.leagues.find((l) => l.code === code)?.name ?? code;

  return (
    <div className="space-y-12">
      <PageHeader
        index="03"
        eyebrow="Walk-forward evaluation · 3 seasons"
        title="Backtest & calibration"
        lede="Every number on this page is out-of-sample: the model was fitted on earlier seasons, tuned on the season immediately before each test, and scored against margin-free Pinnacle closing probabilities on the same fixtures."
      >
        <Chip tone="lime">Model v{bt.version}</Chip>
        <Chip>{Number(bt.metrics?.["1x2"]?.n_market ?? 0).toLocaleString()} matched fixtures</Chip>
        <Chip>No test tuning</Chip>
      </PageHeader>

      {/* Headline metric cards */}
      <section>
        <SectionTitle
          index="01"
          title="Log loss vs closing market"
          sub="Lower log loss is better. Model metrics below use the same matched rows as the market column. Calibration is reported separately — good calibration does not imply a sharper model."
        />
        <div className="grid gap-4 lg:grid-cols-3">
          {MARKETS.map((mk) => {
            const b = bt.metrics?.[mk.key];
            const model = b?.model_vs_market ?? {};
            const market = b?.market ?? {};
            const delta = (model.log_loss ?? 0) - (market.log_loss ?? 0);
            return (
              <div key={mk.key} className="panel p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <Eyebrow>{mk.label}</Eyebrow>
                    <div className="mt-2 text-[18px] font-medium tracking-[-0.02em] text-chalk">
                      {delta > 0 ? `Market sharper by ${num(delta, 4)}` : `Model sharper by ${num(Math.abs(delta), 4)}`}
                    </div>
                  </div>
                  <Chip tone={delta > 0 ? "amber" : "lime"}>{delta > 0 ? "closing line wins" : "model edge"}</Chip>
                </div>
                <div className="mt-5 overflow-hidden rounded-xl border border-line/70">
                  <table className="table-base">
                    <thead><tr><th>Metric</th><th className="text-right">Model</th><th className="text-right">Closing market</th></tr></thead>
                    <tbody>
                      <tr><td>Log loss</td><td className="tabular text-right text-chalk">{num(model.log_loss, 4)}</td><td className="tabular text-right text-muted">{num(market.log_loss, 4)}</td></tr>
                      <tr><td>Brier</td><td className="tabular text-right text-chalk">{num(model.brier, 4)}</td><td className="tabular text-right text-muted">{num(market.brier, 4)}</td></tr>
                      {mk.key === "1x2" && <tr><td>Ranked probability score</td><td className="tabular text-right text-chalk">{num(model.rps, 4)}</td><td className="tabular text-right text-muted">{num(market.rps, 4)}</td></tr>}
                      <tr><td>ECE</td><td className="tabular text-right text-lime">{num(model.ece, 4)}</td><td className="tabular text-right text-muted">{num(market.ece, 4)}</td></tr>
                      <tr><td>Matched rows (n)</td><td className="tabular text-right text-chalk">{Number(b?.n_market ?? 0).toLocaleString()}</td><td className="tabular text-right text-muted">{Number(b?.n_market ?? 0).toLocaleString()}</td></tr>
                    </tbody>
                  </table>
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-faint">
                  {mk.key === "1x2" && "All five leagues and three test seasons pooled. Accuracy is not the target; probability quality is."}
                  {mk.key === "ou25" && "Over/Under 2.5 goals. The model is well calibrated but slightly behind the closing total-goals line."}
                  {mk.key === "ah" && "Main closing handicap line; push mass is excluded from the active outcome and effective cover probability."}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Reliability */}
      <section>
        <SectionTitle
          index="02"
          title="Reliability diagrams"
          sub="Predicted probability against observed frequency, ten equal-width bins. Points near the dashed diagonal are well calibrated. Bubble area grows with bin count."
          right={<Chip tone="lime">Model ECE: 1X2 {num(cal1.ece, 3)} · O/U {num(calOu.ece, 3)} · AH {num(calAh.ece, 3)}</Chip>}
        />
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="panel p-5">
            <div className="flex items-center justify-between"><Eyebrow>1X2 · one-vs-rest</Eyebrow><span className="tabular text-[12px] text-lime">ECE {num(cal1.ece, 4)}</span></div>
            <ReliabilityChart series={series1x2} />
            <div className="flex flex-wrap gap-3 text-[11px] text-muted">
              {series1x2.map((s) => <span key={s.label} className="inline-flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full" style={{ background: s.color }} />{s.label}</span>)}
            </div>
          </div>
          <div className="panel p-5">
            <div className="flex items-center justify-between"><Eyebrow>Over 2.5 goals</Eyebrow><span className="tabular text-[12px] text-lime">ECE {num(calOu.ece, 4)}</span></div>
            <ReliabilityChart series={seriesOu} />
            <div className="flex items-center gap-1.5 text-[11px] text-muted"><span className="h-1.5 w-1.5 rounded-full bg-lime" /> Over 2.5</div>
          </div>
          <div className="panel p-5">
            <div className="flex items-center justify-between"><Eyebrow>Asian Handicap · home cover</Eyebrow><span className="tabular text-[12px] text-lime">ECE {num(calAh.ece, 4)}</span></div>
            <ReliabilityChart series={seriesAh} />
            <div className="flex items-center gap-1.5 text-[11px] text-muted"><span className="h-1.5 w-1.5 rounded-full bg-lime" /> Active home cover (pushes excluded)</div>
          </div>
        </div>
      </section>

      {/* Paper strategy */}
      <section>
        <SectionTitle
          index="03"
          title="Paper strategy & closing-line value"
          sub={`Model edge vs Pinnacle opening prices (EV thresholds: 1X2 ${pct(th["1x2"], 1)}, O/U ${pct(th.ou25, 1)}, AH ${pct(th.ah, 1)}), settled on actual results. CLV compares the taken opening price with the Pinnacle closing price; AH CLV only counts unchanged lines.`}
        />
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="table-base min-w-[900px]">
              <thead>
                <tr>
                  <th>Market</th><th className="text-right">Paper bets</th><th className="text-right">Hit rate</th><th className="text-right">Mean CLV</th><th className="text-right">Beat close</th><th className="text-right">CLV n</th><th className="text-right">ROI @ open</th><th className="text-right">ROI @ close</th>
                </tr>
              </thead>
              <tbody>
                {strategyRows.map((r) => {
                  const clvTone = (r.mean_clv ?? 0) > 0 ? "text-lime" : "text-coral";
                  const openTone = (r.roi_open ?? 0) > 0 ? "text-lime" : "text-coral";
                  const closeTone = (r.roi_close ?? 0) > 0 ? "text-lime" : "text-muted";
                  return (
                    <tr key={r.key} className={r.key === "overall" ? "bg-white/[0.025] font-medium" : ""}>
                      <td className="text-chalk">{STRAT_LABEL[r.key]}</td>
                      <td className="tabular text-right text-chalk">{r.n_bets ?? 0}</td>
                      <td className="tabular text-right text-muted">{pct(r.hit_rate)}</td>
                      <td className={`tabular text-right ${clvTone}`}>{r.mean_clv != null ? `${r.mean_clv >= 0 ? "+" : ""}${(r.mean_clv * 100).toFixed(2)}%` : "—"}</td>
                      <td className="tabular text-right text-muted">{pct(r.pct_beat_close)}</td>
                      <td className="tabular text-right text-muted">{r.n_clv ?? 0}</td>
                      <td className={`tabular text-right ${openTone}`}>{r.roi_open != null ? `${(r.roi_open * 100).toFixed(2)}%` : "—"}</td>
                      <td className={`tabular text-right ${closeTone}`}>{r.roi_close != null ? `${(r.roi_close * 100).toFixed(2)}%` : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="panel flex items-start gap-3 p-4">
            <Info size={18} className="mt-0.5 shrink-0 text-amber" />
            <p className="text-[12.5px] leading-relaxed text-muted">
              <span className="text-chalk">Read the bet count.</span> The 1X2 rule fires on {Number(st?.["1x2"]?.n_bets ?? 0).toLocaleString()} of {Number(bt.metrics?.["1x2"]?.n_market ?? 0).toLocaleString()} matches because the pure model disagrees with a sharper market. Mean CLV is {st?.["1x2"]?.mean_clv != null ? `${(st["1x2"].mean_clv * 100).toFixed(2)}%` : "—"} and ROI at opening prices is {st?.["1x2"]?.roi_open != null ? `${(st["1x2"].roi_open * 100).toFixed(2)}%` : "—"}. That is the honest result, not a hidden failure.
            </p>
          </div>
          <div className="panel flex items-start gap-3 p-4">
            <CheckCircle size={18} className="mt-0.5 shrink-0 text-lime" />
            <p className="text-[12.5px] leading-relaxed text-muted">
              <span className="text-chalk">Asian Handicap is the interesting one.</span> On {Number(st?.ah?.n_clv ?? 0).toLocaleString()} bets with an unchanged closing line, mean CLV is {st?.ah?.mean_clv != null ? `${(st.ah.mean_clv * 100).toFixed(2)}%` : "—"} and {pct(st?.ah?.pct_beat_close)} beat the closing price — yet ROI at opening prices is still {st?.ah?.roi_open != null ? `${(st.ah.roi_open * 100).toFixed(2)}%` : "—"}. Beating the close is not the same as making money.
            </p>
          </div>
        </div>
      </section>

      {/* Splits */}
      <section>
        <SectionTitle
          index="04"
          title="Splits by season and league"
          sub="Model vs closing market on identical matched rows within each slice. Small slices carry sampling noise; read them as diagnostics, not leaderboards."
          right={
            <div className="flex overflow-hidden rounded-lg border border-line">
              {MARKETS.map((mk) => (
                <button key={mk.key} type="button" onClick={() => setSplitMarket(mk.key as typeof splitMarket)} className={`h-8 px-3 font-mono text-[11px] transition-colors ${splitMarket === mk.key ? "bg-lime text-ink" : "text-muted hover:bg-white/[0.04] hover:text-chalk"}`}>
                  {mk.label}
                </button>
              ))}
            </div>
          }
        />
        <div className="grid gap-4 xl:grid-cols-2">
          {[
            { title: "By test season", data: splitBlock?.by_season ?? {} },
            { title: "By league", data: splitBlock?.by_league ?? {}, rename: leagueName },
          ].map((panel) => (
            <div key={panel.title} className="panel overflow-hidden">
              <div className="border-b border-line px-5 py-3.5"><Eyebrow>{panel.title}</Eyebrow></div>
              <div className="overflow-x-auto">
                <table className="table-base min-w-[560px]">
                  <thead>
                    <tr><th>Split</th><th className="text-right">n</th><th className="text-right">Model LL</th><th className="text-right">Market LL</th><th className="text-right">Δ LL</th><th className="text-right">Model ECE</th><th className="text-right">Market ECE</th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(panel.data).map(([key, b]: [string, any]) => {
                      const delta = (b.model.log_loss ?? 0) - (b.market.log_loss ?? 0);
                      return (
                        <tr key={key}>
                          <td className="text-chalk">{panel.rename ? panel.rename(key) : key}</td>
                          <td className="tabular text-right text-muted">{b.n}</td>
                          <td className="tabular text-right text-chalk">{num(b.model.log_loss, 4)}</td>
                          <td className="tabular text-right text-muted">{num(b.market.log_loss, 4)}</td>
                          <td className="tabular text-right"><Delta value={delta} /></td>
                          <td className="tabular text-right text-lime">{num(b.model.ece, 4)}</td>
                          <td className="tabular text-right text-muted">{num(b.market.ece, 4)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* xG & J1 */}
      <section>
        <SectionTitle index="05" title="xG model & J1 external validation" sub="Two side studies: a simple shot xG model on StatsBomb open data, and a closing-odds check on J1 League using the same modelling code without opening odds." />
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Eyebrow>Shot expected goals</Eyebrow>
                <h3 className="mt-1.5 text-[18px] font-medium tracking-[-0.02em] text-chalk">Logistic xG vs StatsBomb xG</h3>
              </div>
              <Chip>{xg.n_shots ? `${Number(xg.n_shots).toLocaleString()} shots` : "—"}</Chip>
            </div>
            {xg.metrics ? (
              <>
                <div className="mt-4 overflow-hidden rounded-xl border border-line/70">
                  <table className="table-base">
                    <thead><tr><th>Holdout metric</th><th className="text-right">LineProof xG</th><th className="text-right">StatsBomb xG</th></tr></thead>
                    <tbody>
                      <tr><td>Log loss</td><td className="tabular text-right text-chalk">{num(xg.metrics.model.log_loss, 4)}</td><td className="tabular text-right text-lime">{num(xg.metrics.statsbomb.log_loss, 4)}</td></tr>
                      <tr><td>Brier</td><td className="tabular text-right text-chalk">{num(xg.metrics.model.brier, 4)}</td><td className="tabular text-right text-lime">{num(xg.metrics.statsbomb.brier, 4)}</td></tr>
                      <tr><td>AUC</td><td className="tabular text-right text-chalk">{num(xg.metrics.model.auc, 3)}</td><td className="tabular text-right text-lime">{num(xg.metrics.statsbomb.auc, 3)}</td></tr>
                      <tr><td>ECE</td><td className="tabular text-right text-chalk">{num(xg.metrics.model.ece, 4)}</td><td className="tabular text-right text-muted">{num(xg.metrics.statsbomb.ece, 4)}</td></tr>
                      <tr><td>Holdout shots</td><td className="tabular text-right text-muted" colSpan={2}>{xg.n_test} of {Number(xg.n_shots).toLocaleString()} · {xg.n_matches} matches</td></tr>
                    </tbody>
                  </table>
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-faint">
                  The simple geometry model is calibrated but clearly below proprietary StatsBomb xG (AUC {num(xg.metrics.model.auc, 2)} vs {num(xg.metrics.statsbomb.auc, 2)}). It is shown as replay context, not used as a pre-match league feature.
                </p>
              </>
            ) : <p className="mt-4 text-sm text-muted">xG artifact not loaded.</p>}
          </div>

          <div className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Eyebrow>Asian league check</Eyebrow>
                <h3 className="mt-1.5 text-[18px] font-medium tracking-[-0.02em] text-chalk">J1 League · 2022–2024</h3>
              </div>
              <Chip>{j1 ? `${j1["1x2"]?.n_market ?? 0} matches` : "—"}</Chip>
            </div>
            {j1 ? (
              <>
                <div className="mt-4 grid grid-cols-3 gap-3">
                  <StatBlock label="Model log loss" value={num(j1["1x2"]?.model_vs_market?.log_loss, 4)} sub={`ECE ${num(j1["1x2"]?.model_vs_market?.ece, 3)}`} />
                  <StatBlock label="Market log loss" value={num(j1["1x2"]?.market?.log_loss, 4)} sub={`ECE ${num(j1["1x2"]?.market?.ece, 3)}`} tone="amber" />
                  <StatBlock label="Gap" value={num((j1["1x2"]?.model_vs_market?.log_loss ?? 0) - (j1["1x2"]?.market?.log_loss ?? 0), 4)} sub="positive = market sharper" />
                </div>
                <div className="mt-4 space-y-1">
                  {Object.entries(j1["1x2"]?.by_season ?? {}).map(([season, b]: [string, any]) => (
                    <KeyValue key={season} k={`${season} · n=${b.n}`} v={`model ${num(b.model.log_loss, 4)} · market ${num(b.market.log_loss, 4)}`} />
                  ))}
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-faint">
                  Closing-only 1X2 data (no opening prices, O/U or AH), trained from 2015 with rolling validation. The model calibrates well (ECE {num(j1["1x2"]?.model_vs_market?.ece, 3)}) but the closing market is sharper — the same pattern as the European leagues. No CLV is measurable here.
                </p>
              </>
            ) : <p className="mt-4 text-sm text-muted">J1 external validation not available.</p>}
          </div>
        </div>
      </section>

      {/* Folds + methodology */}
      <section>
        <SectionTitle index="06" title="Folds, promotion & limitations" sub="How each test season was produced, and what this project deliberately does not claim." />
        <div className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
          <div className="panel overflow-hidden">
            <div className="overflow-x-auto">
              <table className="table-base min-w-[760px]">
                <thead>
                  <tr><th>Test</th><th>Train seasons</th><th>Validation</th><th className="text-right">Train / test rows</th><th>1X2 pool weights (DC / Log / LGBM)</th><th>O/U weights</th><th className="text-right">Temp</th></tr>
                </thead>
                <tbody>
                  {(bt.folds ?? []).map((f) => (
                    <tr key={f.test_season}>
                      <td className="text-chalk">{f.test_season}</td>
                      <td className="text-muted">{f.train_seasons?.join(", ")}</td>
                      <td className="text-muted">{f.validation_season}</td>
                      <td className="tabular text-right text-muted">{Number(f.train_rows).toLocaleString()} / {Number(f.test_rows).toLocaleString()}</td>
                      <td className="tabular text-muted">{Math.round((f.weights_1x2?.dc ?? 0) * 100)} / {Math.round((f.weights_1x2?.logistic ?? 0) * 100)} / {Math.round((f.weights_1x2?.lgbm ?? 0) * 100)}</td>
                      <td className="tabular text-muted">{Math.round((f.weights_ou25?.dc ?? 0) * 100)} / {Math.round((f.weights_ou25?.lgbm ?? 0) * 100)}</td>
                      <td className="tabular text-right text-muted">{num(f.temperature_1x2, 3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="panel p-5">
            <div className="flex items-center gap-2"><Warning size={17} className="text-amber" /><Eyebrow>Limitations & non-claims</Eyebrow></div>
            <ul className="mt-3 space-y-2.5 text-[12.5px] leading-relaxed text-muted">
              <li>• The closing market is sharper on log loss in 1X2, O/U 2.5 and AH. This is a calibrated fundamental model, not a money-printing machine.</li>
              <li>• No lineup, injury or weather feeds; features use results, shots, cards, rest and ratings only.</li>
              <li>• 2025-26 is excluded because closing 1X2/AH columns in the mirror are partial.</li>
              <li>• The paper strategy ignores stake sizing, limits, line movement execution and taxes.</li>
              <li>• J1 uses closing-only odds; no CLV is possible there.</li>
            </ul>
            <div className="mt-4 border-t border-line/70 pt-4">
              <Eyebrow>Methodology notes</Eyebrow>
              <ul className="mt-2.5 space-y-2 text-[12px] leading-relaxed text-faint">
                {(bt.methodology?.notes ?? []).map((n: string, i: number) => <li key={i}>— {n}</li>)}
              </ul>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
