import { ArrowSquareOut, CheckCircle, Info, ShieldCheck, Warning } from "@phosphor-icons/react";
import { useApi } from "../hooks";
import type { ModelsResponse, MonitoringResponse } from "../types";
import { num, pct } from "../format";
import { Chip, ErrorBox, Eyebrow, KeyValue, Loading, PageHeader, SectionTitle, StatBlock } from "../components/ui";

const FEATURE_LABEL: Record<string, string> = {
  distance: "Shot distance", angle: "Goal-mouth angle", log_distance: "Log distance", header: "Header",
  right_foot: "Right foot", left_foot: "Left foot", first_time: "First-time shot", under_pressure: "Under pressure",
  is_penalty: "Penalty", is_free_kick: "Free kick", is_corner: "Corner", is_open_play: "Open play", is_volley: "Volley / half volley",
};

const MULT_LABEL: Record<string, string> = {
  home_lead_1: "Home leads by 1", draw: "Level score", away_lead_1: "Away leads by 1",
  home_lead_2plus: "Home leads by 2+", away_lead_2plus: "Away leads by 2+",
};

export default function Model() {
  const models = useApi<ModelsResponse>("/api/models");
  const mon = useApi<MonitoringResponse>("/api/monitoring/overview");

  if (models.loading || mon.loading) return <Loading label="Loading model card and ops snapshot" />;
  if (models.error || mon.error || !models.data || !mon.data) return <ErrorBox message={models.error || mon.error || "Model artifacts unavailable"} onRetry={() => { models.reload(); mon.reload(); }} />;

  const mm = models.data;
  const mo = mon.data;
  const champion = mm.champion;
  const xg = mm.xg ?? {};
  const coefficients = [...(mm.xg_coefficients ?? [])].sort((a, b) => Math.abs(b.coef) - Math.abs(a.coef));
  const maxCoef = Math.max(...coefficients.map((c) => Math.abs(c.coef)), 0.0001);
  const params = mm.inplay_params ?? {};
  const multipliers = params.state_multipliers ?? {};
  const bench = mo.benchmark ?? {};
  const reg = mo.monitoring ?? {};
  const drift = reg.feature_drift ?? {};
  const calSeason = reg.calibration_by_season ?? {};
  const alerts: string[] = reg.alerts ?? [];

  return (
    <div className="space-y-12">
      <PageHeader
        index="05"
        eyebrow="Model card · registry · monitoring"
        title="Model & Ops"
        lede="What is deployed, how it was validated, how fast the in-play engine reprices, and what the drift and calibration screens currently say. This is a lightweight registry and evaluation trail, not a trading system."
      >
        <Chip tone="lime">Champion: {champion?.version ?? "—"}</Chip>
        <a href="/docs" target="_blank" rel="noreferrer" className="btn btn-ghost btn-sm">Swagger API <ArrowSquareOut size={13} /></a>
      </PageHeader>

      {/* Champion + registry */}
      <section>
        <SectionTitle index="01" title="Champion model & registry" sub="The registry stores artifact hash, metric scope, fold weights and promotion gate result. Folds are trained once per walk-forward season; the champion entry summarises the walk-forward evidence." />
        <div className="grid gap-4 xl:grid-cols-[1.05fr_0.95fr]">
          <div className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Eyebrow>Champion</Eyebrow>
                <h2 className="mt-1.5 text-[26px] font-medium tracking-[-0.03em] text-chalk">{champion?.version ?? "Not registered"}</h2>
              </div>
              <Chip tone="lime"><ShieldCheck size={12} /> {champion?.status ?? "—"}</Chip>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
              <StatBlock label="1X2 log loss (vs market)" value={num(champion?.metrics?.log_loss, 4)} sub="3-season out-of-sample" />
              <StatBlock label="1X2 calibration ECE" value={num(champion?.metrics?.ece, 4)} sub="lower is better" tone="lime" />
              <StatBlock label="Artifact SHA-256" value={<span className="text-[13px]">{String(champion?.artifact_sha256 ?? "—").slice(0, 12)}…</span>} sub="folds.joblib" />
            </div>
            <div className="mt-5 space-y-1">
              <KeyValue k="Metric scope" v={<span className="text-[11.5px]">{champion?.metric_scope ?? "—"}</span>} />
              <KeyValue k="Folds" v={(champion?.folds ?? []).join(" · ") || "—"} />
              <KeyValue k="Promotion gate" v={champion?.gate?.promote ? "Promoted — meets gate" : `Challenger — ${(champion?.gate?.reasons ?? []).join("; ")}`} />
              <KeyValue k="Registered" v={champion?.registered_at ? new Date(champion.registered_at).toLocaleString("en-GB") : "—"} />
            </div>
            <p className="mt-4 text-[11.5px] leading-relaxed text-faint">
              Promotion gate: candidate log loss must not regress versus the incumbent and ECE must stay ≤ max(0.06, incumbent ECE + 0.015). The first model was promoted as champion with no incumbent.
            </p>
          </div>

          <div className="panel overflow-hidden">
            <div className="border-b border-line px-5 py-3.5"><Eyebrow>Registry history</Eyebrow></div>
            <div className="overflow-x-auto">
              <table className="table-base">
                <thead><tr><th>Version</th><th>Status</th><th className="text-right">Log loss</th><th className="text-right">ECE</th><th>Artifact</th><th>Registered</th></tr></thead>
                <tbody>
                  {(mm.registry?.models ?? []).map((m) => (
                    <tr key={m.version}>
                      <td className="font-medium text-chalk">{m.version}</td>
                      <td><Chip tone={m.status === "champion" ? "lime" : "default"}>{m.status}</Chip></td>
                      <td className="tabular text-right">{num(m.metrics?.log_loss, 4)}</td>
                      <td className="tabular text-right text-lime">{num(m.metrics?.ece, 4)}</td>
                      <td className="tabular text-[11px] text-faint">{m.artifact}</td>
                      <td className="text-[11px] text-muted">{m.registered_at ? new Date(m.registered_at).toLocaleDateString("en-GB") : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="border-t border-line px-5 py-4">
              <Eyebrow>Feature groups in the pre-match model</Eyebrow>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {["Elo", "Glicko-1 rating & RD", "Rolling 5/10 form", "Goals for/against", "Shots & shots on target", "Rest days", "Fixture congestion", "Cards", "Dixon-Coles λ & DC probabilities"].map((f) => (
                  <span key={f} className="rounded-md border border-line/80 bg-ink/45 px-2 py-1 text-[11px] text-muted">{f}</span>
                ))}
              </div>
              <p className="mt-3 text-[11.5px] leading-relaxed text-faint">No closing odds, no opening odds, no result information from the fixture itself enters the feature matrix.</p>
            </div>
          </div>
        </div>
      </section>

      {/* xG + in-play */}
      <section>
        <SectionTitle index="02" title="xG model & in-play engine" sub="Two supporting models: a transparent logistic shot xG model evaluated on a match-grouped holdout, and the empirical in-play repricing parameters plus latency benchmark." />
        <div className="grid gap-4 xl:grid-cols-2">
          <div className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Eyebrow>Shot xG model</Eyebrow>
                <h3 className="mt-1.5 text-[19px] font-medium tracking-[-0.02em] text-chalk">Logistic xG · StatsBomb shots</h3>
              </div>
              <Chip>{xg.n_shots ? `${Number(xg.n_shots).toLocaleString()} shots` : "—"}</Chip>
            </div>
            {xg.metrics && (
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                <StatBlock label="xG log loss" value={num(xg.metrics.model.log_loss, 3)} sub={`StatsBomb ${num(xg.metrics.statsbomb.log_loss, 3)}`} />
                <StatBlock label="xG AUC" value={num(xg.metrics.model.auc, 3)} sub={`StatsBomb ${num(xg.metrics.statsbomb.auc, 3)}`} tone="sky" />
                <StatBlock label="xG Brier" value={num(xg.metrics.model.brier, 3)} sub={`StatsBomb ${num(xg.metrics.statsbomb.brier, 3)}`} />
                <StatBlock label="xG ECE" value={num(xg.metrics.model.ece, 3)} sub={`StatsBomb ${num(xg.metrics.statsbomb.ece, 3)}`} tone="lime" />
              </div>
            )}
            <div className="mt-5">
              <Eyebrow>Largest standardized coefficients</Eyebrow>
              <div className="mt-3 space-y-2">
                {coefficients.slice(0, 8).map((c) => (
                  <div key={c.feature} className="flex items-center gap-3">
                    <span className="w-32 shrink-0 text-[11.5px] text-muted sm:w-36">{FEATURE_LABEL[c.feature] ?? c.feature}</span>
                    <div className="relative h-1.5 flex-1 rounded-full bg-ink/80">
                      <div className={`absolute top-0 h-full rounded-full ${c.coef >= 0 ? "left-0 bg-lime" : "right-0 bg-coral"}`} style={{ width: `${(Math.abs(c.coef) / maxCoef) * 50}%` }} />
                      <span className="absolute left-1/2 top-1/2 h-2.5 w-px -translate-y-1/2 bg-line-strong" />
                    </div>
                    <span className={`tabular w-12 shrink-0 text-right text-[11px] ${c.coef >= 0 ? "text-lime" : "text-coral"}`}>{c.coef >= 0 ? "+" : ""}{c.coef.toFixed(2)}</span>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-[11.5px] leading-relaxed text-faint">
                Holdout split by match (not by shot) across {xg.n_matches ?? "—"} matches. The simple model uses distance, angle, body part, set piece and first-time flags; it underperforms StatsBomb&apos;s proprietary xG while staying calibrated.
              </p>
            </div>
          </div>

          <div className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <Eyebrow>In-play engine</Eyebrow>
                <h3 className="mt-1.5 text-[19px] font-medium tracking-[-0.02em] text-chalk">Score-state multipliers & latency</h3>
              </div>
              <Chip tone={bench.meets_target ? "lime" : "amber"}>{bench.meets_target ? "p99 target met" : "benchmark pending"}</Chip>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <StatBlock label="p50" value={`${num(bench.p50_ms, 2)} ms`} />
              <StatBlock label="p95" value={`${num(bench.p95_ms, 2)} ms`} />
              <StatBlock label="p99" value={`${num(bench.p99_ms, 2)} ms`} tone="lime" sub={`target < ${bench.target_p99_ms ?? 50} ms`} />
              <StatBlock label="Max" value={`${num(bench.max_ms, 2)} ms`} sub={`${bench.n_ticks ?? "—"} ticks · ${bench.replays ?? "—"} replays`} />
            </div>
            <div className="mt-5 grid gap-5 sm:grid-cols-2">
              <div>
                <Eyebrow>Second-half goal multipliers</Eyebrow>
                <div className="mt-3 space-y-2.5">
                  {Object.entries(MULT_LABEL).map(([key, label]) => {
                    const v = Number(multipliers[key] ?? 1);
                    return (
                      <div key={key}>
                        <div className="mb-1 flex items-center justify-between text-[11.5px]">
                          <span className="text-muted">{label}</span>
                          <span className="tabular text-chalk">{v.toFixed(3)}×</span>
                        </div>
                        <div className="h-1.5 overflow-hidden rounded-full bg-ink/80">
                          <div className="h-full rounded-full bg-amber/80" style={{ width: `${Math.min(100, (v / 1.3) * 100)}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
              <div>
                <Eyebrow>Model parameters</Eyebrow>
                <div className="mt-2 space-y-1">
                  <KeyValue k="Red card: team attack ×" v={num(params.red_card_attack, 2)} />
                  <KeyValue k="Red card: opponent attack ×" v={num(params.red_card_opponent_boost, 2)} />
                  <KeyValue k="Suspension window" v={`${num(params.suspension_minutes, 1)} match minutes`} />
                  <KeyValue k="Estimated from" v={`${Number(params.source_matches ?? 0).toLocaleString()} matches with HT scores`} />
                  <KeyValue k="Base 2H goals / match" v={num(params.base_second_half_goals, 3)} />
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-faint">Multipliers are empirical ratios of second-half goals by half-time score state; red-card effects are documented priors. Latency measured in-process, excluding network and cold start.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Monitoring */}
      <section>
        <SectionTitle index="03" title="Drift & calibration watch" sub="A lightweight monitoring snapshot: feature PSI between the reference window (2019-20 → 2021-22) and the latest test season (2024-25), plus 1X2 market-calibration tracking by season." />
        <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
          <div className="panel overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <Eyebrow>Feature drift · PSI</Eyebrow>
              <Chip tone={alerts.length ? "amber" : "lime"}>{alerts.length ? `${alerts.length} watch item(s)` : "No active alerts"}</Chip>
            </div>
            <table className="table-base">
              <thead><tr><th>Feature</th><th className="text-right">PSI</th><th className="text-right">Status</th></tr></thead>
              <tbody>
                {Object.entries(drift).map(([name, item]: [string, any]) => (
                  <tr key={name}>
                    <td className="text-chalk">{name.replace(/_/g, " ")}</td>
                    <td className="tabular text-right">{num(item.psi, 4)}</td>
                    <td className="text-right"><Chip tone={item.status === "watch" ? "amber" : "lime"}>{item.status}</Chip></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="border-t border-line px-5 py-3 text-[11px] text-faint">PSI ≥ 0.25 triggers a watch item. Thresholds are heuristic screens, not automated retraining triggers.</div>
          </div>

          <div className="space-y-4">
            <div className="panel overflow-hidden">
              <div className="border-b border-line px-5 py-3.5"><Eyebrow>1X2 calibration by test season</Eyebrow></div>
              <table className="table-base">
                <thead><tr><th>Season</th><th className="text-right">Model log loss</th><th className="text-right">Market log loss</th><th className="text-right">Market ECE</th></tr></thead>
                <tbody>
                  {Object.entries(calSeason).map(([season, item]: [string, any]) => (
                    <tr key={season}>
                      <td className="text-chalk">{season}</td>
                      <td className="tabular text-right text-chalk">{num(item["1x2_log_loss_model"], 4)}</td>
                      <td className="tabular text-right text-muted">{num(item["1x2_log_loss_market"], 4)}</td>
                      <td className="text-right"><Chip tone={(item["1x2_ece_market"] ?? 0) > 0.06 ? "amber" : "lime"}>{num(item["1x2_ece_market"], 4)}</Chip></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="panel p-5">
              <div className="flex items-center gap-2"><Info size={16} className={alerts.length ? "text-amber" : "text-lime"} /><Eyebrow>Alerts</Eyebrow></div>
              {alerts.length === 0 ? (
                <div className="mt-3 flex items-center gap-2 text-[13px] text-muted"><CheckCircle size={16} className="text-lime" /> No drift or calibration watch items triggered in the latest snapshot.</div>
              ) : (
                <ul className="mt-3 space-y-2 text-[13px] text-amber">{alerts.map((a, i) => <li key={i} className="flex gap-2"><Warning size={15} className="mt-0.5 shrink-0" />{a}</li>)}</ul>
              )}
              <p className="mt-3 text-[11.5px] leading-relaxed text-faint">Retraining is a scheduled/manual workflow: fetch → train → backtest → promotion gate → upload artifacts. Serving uses the champion artifact; challengers are shadow-evaluated in the report rather than traffic-split.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Provenance & limits */}
      <section className="panel p-6 lg:p-8">
        <div className="grid gap-8 lg:grid-cols-3">
          <div>
            <Eyebrow>Data provenance</Eyebrow>
            <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-muted">
              <li>• Five European leagues (EPL, La Liga, Serie A, Bundesliga, Ligue 1), seasons 2019-20 → 2024-25, via the GitHub mirror of football-data.co.uk.</li>
              <li>• 10,707 matches, including 10,706 with half-time scores used for in-play multipliers.</li>
              <li>• StatsBomb Open Data: 3,685 shots across 147 matches (Ligue 1 2022/23, World Cup 2022, Euro 2024); 32 Ligue 1 matches feed in-play replays.</li>
              <li>• J1 League 2015–2024, 3,225 matches, closing 1X2 only, for external validation.</li>
            </ul>
          </div>
          <div>
            <Eyebrow>What is deliberately missing</Eyebrow>
            <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-muted">
              <li>• No lineup, injury, suspension or weather feeds; no free reliable historical source was available in this build.</li>
              <li>• No live odds or event feed; replay is historical simulation with an accelerated clock.</li>
              <li>• No real-money wagering, staking execution, affiliate links or profit claims.</li>
              <li>• No Redis/Kafka/Kubernetes; sessions live in process memory and artifacts are versioned files.</li>
            </ul>
          </div>
          <div>
            <Eyebrow>Reproduce & inspect</Eyebrow>
            <ul className="mt-3 space-y-2.5 text-[13px] leading-relaxed text-muted">
              <li>• <code className="rounded bg-ink/70 px-1.5 py-0.5 font-mono text-[11.5px] text-chalk">lineproof all</code> runs train → xG → replays → benchmark.</li>
              <li>• <code className="rounded bg-ink/70 px-1.5 py-0.5 font-mono text-[11.5px] text-chalk">pytest</code> covers odds maths, leakage, models, live engine, verifier and API.</li>
              <li>• Artifacts: <code className="rounded bg-ink/70 px-1.5 py-0.5 font-mono text-[11.5px] text-chalk">artifacts/</code> · reports: <code className="rounded bg-ink/70 px-1.5 py-0.5 font-mono text-[11.5px] text-chalk">reports/</code>.</li>
              <li>• API: <a className="link-lime" href="/docs" target="_blank" rel="noreferrer">/docs</a> · <a className="link-lime" href="/openapi.json" target="_blank" rel="noreferrer">/openapi.json</a>.</li>
            </ul>
          </div>
        </div>
        <div className="mt-7 flex flex-wrap items-center gap-2 border-t border-line/70 pt-5 text-[11.5px] text-faint">
          <span>Model version {champion?.version ?? "—"}</span><span>·</span><span>Artifact SHA-256 {String(champion?.artifact_sha256 ?? "").slice(0, 16)}…</span><span>·</span><span>Generated {reg.generated_at ? new Date(reg.generated_at).toLocaleString("en-GB") : "—"}</span>
        </div>
      </section>
    </div>
  );
}
