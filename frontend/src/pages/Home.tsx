import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Brain,
  Broadcast,
  Calculator,
  ChartLineUp,
  ShieldCheck,
  Stack,
} from "@phosphor-icons/react";
import { useApi } from "../hooks";
import type { BacktestSummary, MatchSummary, Meta, MonitoringResponse } from "../types";
import { dateFmt, num, odds, pct, pp } from "../format";
import { Chip, Eyebrow, ErrorBox, Loading, ProbBar, SectionTitle } from "../components/ui";

const MARKET_LABEL: Record<string, string> = { "1x2": "1X2", ou25: "Over / Under 2.5", ah: "Asian Handicap" };
const MARKET_NOTE: Record<string, string> = {
  "1x2": "Three-way match result, calibrated with temperature scaling.",
  ou25: "Two-way total-goals market, calibrated with Platt scaling.",
  ah: "Closing-line cover probability, isotonic-calibrated; push mass excluded.",
};

export default function Home() {
  const meta = useApi<Meta>("/api/meta");
  const summary = useApi<BacktestSummary>("/api/backtest/summary");
  const monitoring = useApi<MonitoringResponse>("/api/monitoring/overview");
  const featured = useApi<{ items: MatchSummary[] }>("/api/matches?season=2024-25&page_size=1");

  if (meta.loading || summary.loading) return <Loading label="Loading LineProof overview" />;
  if (meta.error || summary.error || !meta.data || !summary.data) {
    return <ErrorBox message={meta.error || summary.error || "Missing overview data"} onRetry={() => { meta.reload(); summary.reload(); }} />;
  }

  const m = meta.data;
  const bt = summary.data;
  const bench = monitoring.data?.benchmark ?? {};
  const pen = bench.p99_ms;
  const fm = featured.data?.items?.[0];
  const marketKeys = ["1x2", "ou25", "ah"] as const;

  return (
    <div className="space-y-16 md:space-y-24">
      {/* Hero */}
      <section className="grid items-center gap-10 pt-2 lg:grid-cols-[1.12fr_0.88fr] lg:gap-14">
        <div className="fade-in">
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone="lime">Research-only pricing lab</Chip>
            <Chip>v{m.version}</Chip>
            <Chip>No wagers · no affiliate links</Chip>
          </div>
          <h1 className="display mt-6 text-[46px] sm:text-[64px] lg:text-[76px]">
            Probabilities
            <br />
            you can <span className="text-lime">audit.</span>
          </h1>
          <p className="mt-6 max-w-2xl text-[16px] leading-relaxed text-muted">
            LineProof prices <span className="text-chalk">1X2</span>, <span className="text-chalk">Over/Under 2.5</span> and{" "}
            <span className="text-chalk">Asian Handicap</span> across five European leagues, tests them walk-forward against sharp closing
            lines, and replays the same goal engine in-play. When the market wins, the dashboard says so.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/matches" className="btn btn-primary">
              Explore Match Lab <ArrowRight size={16} />
            </Link>
            <Link to="/live" className="btn btn-ghost">
              <Broadcast size={16} className="text-amber" /> Watch live replay
            </Link>
            <a href="/docs" target="_blank" rel="noreferrer" className="btn btn-ghost">
              <BookOpen size={16} /> API docs
            </a>
          </div>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-[12px] text-faint">
            <span className="inline-flex items-center gap-2"><ShieldCheck size={14} className="text-lime" /> Leakage-safe features</span>
            <span className="inline-flex items-center gap-2"><ShieldCheck size={14} className="text-lime" /> Walk-forward evaluation</span>
            <span className="inline-flex items-center gap-2"><ShieldCheck size={14} className="text-lime" /> Closing-line benchmark</span>
          </div>
        </div>

        {/* Featured fixture terminal */}
        <div className="panel overflow-hidden fade-in">
          <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
            <Eyebrow>Latest test-season fixture</Eyebrow>
            <span className="flex items-center gap-2 font-mono text-[10px] text-faint">
              <span className="h-1.5 w-1.5 rounded-full bg-lime live-dot" /> OUT-OF-SAMPLE
            </span>
          </div>
          {fm ? (
            <div className="p-5">
              <div className="flex items-center justify-between text-[11px] text-faint">
                <span>{fm.league_name} · {fm.season}</span>
                <span className="tabular">{dateFmt(fm.date)}</span>
              </div>
              <div className="mt-4 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="truncate text-[22px] font-medium tracking-[-0.03em] text-chalk">{fm.home_team}</div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-faint">Home</div>
                </div>
                <div className="shrink-0 rounded-xl border border-line bg-ink/70 px-4 py-2 text-center">
                  <div className="tabular text-[26px] leading-none text-chalk">{fm.home_goals}<span className="mx-1 text-faint">–</span>{fm.away_goals}</div>
                  <div className="mt-1.5 font-mono text-[9px] uppercase tracking-[0.14em] text-faint">Actual</div>
                </div>
                <div className="min-w-0 text-right">
                  <div className="truncate text-[22px] font-medium tracking-[-0.03em] text-chalk">{fm.away_team}</div>
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-[0.14em] text-faint">Away</div>
                </div>
              </div>
              <div className="mt-6">
                <div className="mb-2 flex items-center justify-between">
                  <span className="eyebrow">Pre-match 1X2 probability</span>
                  <span className="font-mono text-[10px] text-faint">model</span>
                </div>
                <ProbBar home={fm.probs.home} draw={fm.probs.draw} away={fm.probs.away} height={12} />
              </div>
              <div className="mt-5 grid grid-cols-3 gap-3">
                {[
                  { label: "Fair home", value: odds(fm.fair_odds.home), sub: `${pct(fm.probs.home)} model` },
                  { label: "Closing home", value: odds(fm.market_close_1x2_probs?.[0]), sub: fm.market_close_1x2_probs ? `${pct(fm.market_close_1x2_probs[0])} no-vig` : "no quote" },
                  { label: "Model − market", value: fm.edge_home !== null ? pp(fm.edge_home) : "—", sub: "home side" },
                ].map((s) => (
                  <div key={s.label} className="panel-soft px-3.5 py-3">
                    <div className="eyebrow !text-[9.5px]">{s.label}</div>
                    <div className="tabular mt-1.5 text-[19px] text-chalk">{s.value}</div>
                    <div className="mt-1 text-[10.5px] text-faint">{s.sub}</div>
                  </div>
                ))}
              </div>
              <Link to={`/matches/${fm.match_id}`} className="mt-5 inline-flex items-center gap-1.5 text-[12.5px] text-lime hover:underline">
                Open full match breakdown <ArrowUpRight size={13} />
              </Link>
            </div>
          ) : (
            <div className="p-5 text-sm text-muted">Fixture feed loading unavailable.</div>
          )}
          <div className="border-t border-line bg-ink/40 px-5 py-3 text-[11px] leading-relaxed text-faint">
            Every number is a historical out-of-sample prediction. Not a tip, not a guaranteed edge.
          </div>
        </div>
      </section>

      {/* Metric strip */}
      <section className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line/60 lg:grid-cols-4">
        {[
          { label: "Out-of-sample fixtures", value: Number(bt.metrics["1x2"]?.n_market ?? 0).toLocaleString(), sub: "2022-23 → 2024-25 · five leagues" },
          { label: "Walk-forward seasons", value: "3", sub: "Tune on validation, report on untouched test" },
          { label: "Markets priced", value: "3", sub: "1X2 · O/U 2.5 · Asian Handicap" },
          { label: "In-play repricing p99", value: pen !== undefined && pen !== null ? `${num(pen, 2)} ms` : "—", sub: `${bench.n_ticks ?? "—"} ticks in-process; network excluded` },
        ].map((s) => (
          <div key={s.label} className="bg-ink/70 px-5 py-5">
            <div className="eyebrow">{s.label}</div>
            <div className="tabular mt-2 text-[28px] leading-none text-chalk">{s.value}</div>
            <div className="mt-2 text-[11.5px] leading-relaxed text-faint">{s.sub}</div>
          </div>
        ))}
      </section>

      {/* Honest scorecard */}
      <section>
        <SectionTitle
          index="01"
          title="The honest scorecard"
          sub="Log loss against Pinnacle closing no-vig probabilities on identical out-of-sample rows. Lower is better. The closing line is sharp — beating it is hard, and this page does not hide that."
          right={<Link to="/backtest" className="btn btn-ghost btn-sm">Full backtest <ArrowUpRight size={14} /></Link>}
        />
        <div className="grid gap-4 lg:grid-cols-3">
          {marketKeys.map((key) => {
            const block = bt.metrics[key];
            const model = block?.model_vs_market;
            const market = block?.market;
            if (!model || !market) return null;
            const delta = (model.log_loss ?? 0) - (market.log_loss ?? 0);
            const maxLL = Math.max(model.log_loss ?? 0.001, market.log_loss ?? 0.001);
            const modelWins = delta <= 0;
            return (
              <div key={key} className="panel panel-hover p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <Eyebrow>{MARKET_LABEL[key]}</Eyebrow>
                    <div className="mt-2 text-[15px] font-medium text-chalk">
                      {modelWins ? `Model sharper by ${num(Math.abs(delta), 4)}` : `Market sharper by ${num(delta, 4)}`}
                    </div>
                  </div>
                  <Chip tone={modelWins ? "lime" : "amber"}>{modelWins ? "model edge" : "market edge"}</Chip>
                </div>
                <div className="mt-5 space-y-3">
                  <div>
                    <div className="mb-1 flex items-center justify-between text-[12px]">
                      <span className="text-muted">LineProof model</span>
                      <span className="tabular text-chalk">{num(model.log_loss, 4)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-ink/80">
                      <div className="h-full rounded-full bg-lime" style={{ width: `${(model.log_loss / maxLL) * 100}%` }} />
                    </div>
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between text-[12px]">
                      <span className="text-muted">Closing market (no-vig)</span>
                      <span className="tabular text-chalk">{num(market.log_loss, 4)}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-ink/80">
                      <div className="h-full rounded-full bg-chalk/55" style={{ width: `${(market.log_loss / maxLL) * 100}%` }} />
                    </div>
                  </div>
                </div>
                <div className="mt-5 grid grid-cols-3 gap-2 border-t border-line/70 pt-4 text-center">
                  <div>
                    <div className="eyebrow !text-[9.5px]">Brier</div>
                    <div className="tabular mt-1 text-sm text-chalk">{num(model.brier, 3)}</div>
                    <div className="tabular text-[10px] text-faint">mkt {num(market.brier, 3)}</div>
                  </div>
                  <div>
                    <div className="eyebrow !text-[9.5px]">ECE</div>
                    <div className="tabular mt-1 text-sm text-lime">{num(model.ece, 3)}</div>
                    <div className="tabular text-[10px] text-faint">mkt {num(market.ece, 3)}</div>
                  </div>
                  <div>
                    <div className="eyebrow !text-[9.5px]">Matches</div>
                    <div className="tabular mt-1 text-sm text-chalk">{Number(block.n_market ?? 0).toLocaleString()}</div>
                    <div className="text-[10px] text-faint">matched rows</div>
                  </div>
                </div>
                <p className="mt-4 text-[11.5px] leading-relaxed text-faint">{MARKET_NOTE[key]}</p>
              </div>
            );
          })}
        </div>
        <div className="mt-4 flex flex-col gap-2 rounded-xl border border-line/80 bg-ink/45 px-5 py-4 text-[12.5px] leading-relaxed text-muted sm:flex-row sm:items-center sm:justify-between">
          <span>
            <span className="text-chalk">How to read this:</span> calibration is strong (ECE 0.022–0.032), while the closing market still wins on
            log loss in all three markets. Asian Handicap is closest. The paper CLV strategy is reported in full — including negative ROI.
          </span>
          <Link to="/backtest" className="shrink-0 font-mono text-[11px] text-lime hover:underline">SEE STRATEGY RESULTS →</Link>
        </div>
      </section>

      {/* Inside the lab */}
      <section>
        <SectionTitle
          index="02"
          title="Inside the lab"
          sub="Six connected pieces: the pre-match model, the odds maths, the live engine, the explanation layer, the evaluation harness, and the MLOps trail."
        />
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[
            {
              icon: Brain, tone: "#c8ff3d", title: "Pre-match probability models",
              body: "Time-decayed Dixon-Coles Poisson per league, dynamic Elo and Glicko-1 ratings, rolling form, rest and congestion, plus logistic and LightGBM challengers.",
              stat: "1X2 · O/U 2.5 · AH", to: "/model", cta: "Model card",
            },
            {
              icon: Broadcast, tone: "#ffb454", title: "In-play replay engine",
              body: "Remaining-goals Poisson repricing with empirical score-state multipliers, red-card adjustments, automatic market suspension, and a WebSocket match clock.",
              stat: `${num(pen, 2)} ms p99 in-process`, to: "/live", cta: "Watch replay",
            },
            {
              icon: Calculator, tone: "#7dd3fc", title: "Odds & market maths",
              body: "Decimal, fractional and American conversion; multiplicative, power and Shin margin removal; EV, Kelly, AH quarter-line settlement and CLV utilities.",
              stat: "4 interactive tools", to: "/lab", cta: "Open Odds Lab",
            },
            {
              icon: ShieldCheck, tone: "#c8ff3d", title: "Grounded match previews",
              body: "Structured fact IDs, BM25 retrieval over a small methodology corpus, numeric and citation verification, banned-claim checks, and deterministic template fallback without an API key.",
              stat: "Verifier on every preview", to: "/matches", cta: "Read a preview",
            },
            {
              icon: ChartLineUp, tone: "#ffb454", title: "Leakage-free backtesting",
              body: "Three walk-forward folds, validation-only weights and calibration, no odds in features, reliability diagrams, per-league splits, and paper CLV/ROI at Pinnacle prices.",
              stat: `${bt.folds?.length ?? 3} walk-forward folds`, to: "/backtest", cta: "Audit the backtest",
            },
            {
              icon: Stack, tone: "#7dd3fc", title: "xG & external validation",
              body: "Shot xG logistic model on 3,685 StatsBomb shots, judged against StatsBomb xG, plus a J1 League closing-odds validation for an Asian league check.",
              stat: "StatsBomb + J1 League", to: "/model", cta: "See xG & ops",
            },
          ].map((c) => {
            const Icon = c.icon;
            return (
              <Link key={c.title} to={c.to} className="panel panel-hover group flex flex-col p-5">
                <div className="flex items-start justify-between">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-line" style={{ background: `${c.tone}12`, color: c.tone }}>
                    <Icon size={20} />
                  </span>
                  <ArrowUpRight size={17} className="text-faint transition-colors group-hover:text-lime" />
                </div>
                <h3 className="mt-5 text-[18px] font-medium tracking-[-0.02em] text-chalk">{c.title}</h3>
                <p className="mt-2.5 flex-1 text-[13px] leading-relaxed text-muted">{c.body}</p>
                <div className="mt-5 flex items-center justify-between border-t border-line/70 pt-3.5">
                  <span className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-faint">{c.stat}</span>
                  <span className="text-[12px] text-lime">{c.cta} →</span>
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Walk-forward design */}
      <section className="panel overflow-hidden">
        <div className="grid gap-0 lg:grid-cols-[0.9fr_1.1fr]">
          <div className="border-b border-line p-6 lg:border-b-0 lg:border-r lg:p-8">
            <Eyebrow>03 · Evaluation design</Eyebrow>
            <h2 className="display mt-3 text-[32px] sm:text-[38px]">Walk-forward,<br />not a lucky split.</h2>
            <p className="mt-4 text-[14px] leading-relaxed text-muted">
              Each test season is predicted by models fitted only on earlier seasons. Blend weights, temperature, Platt scaling and the AH
              isotonic calibrator are chosen on the season immediately before the test. Odds never enter the feature set.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Chip tone="lime">Train → validate → test</Chip>
              <Chip>Seasons 2019-20 → 2024-25</Chip>
              <Chip>No test tuning</Chip>
            </div>
            <Link to="/backtest" className="btn btn-ghost btn-sm mt-7">
              See folds, calibration & CLV <ArrowRight size={14} />
            </Link>
          </div>
          <div className="p-6 lg:p-8">
            <div className="space-y-3">
              {(bt.folds ?? []).map((fold, i) => (
                <div key={fold.test_season} className="panel-soft flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-4">
                    <span className="tabular text-[12px] text-faint">0{i + 1}</span>
                    <div>
                      <div className="text-[14px] text-chalk">
                        Test <span className="text-lime">{fold.test_season}</span>
                        <span className="mx-2 text-faint">·</span>
                        <span className="text-muted">validate {fold.validation_season}</span>
                      </div>
                      <div className="mt-1 font-mono text-[10.5px] text-faint">
                        train {fold.train_seasons?.join(", ")} · {Number(fold.train_rows).toLocaleString()} → {Number(fold.test_rows).toLocaleString()} matches
                      </div>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-1.5 font-mono text-[10px] text-faint">
                    <span className="rounded-md border border-line px-2 py-1">DC {Math.round((fold.weights_1x2?.dc ?? 0) * 100)}</span>
                    <span className="rounded-md border border-line px-2 py-1">LOG {Math.round((fold.weights_1x2?.logistic ?? 0) * 100)}</span>
                    <span className="rounded-md border border-line px-2 py-1">LGBM {Math.round((fold.weights_1x2?.lgbm ?? 0) * 100)}</span>
                    <span className="rounded-md border border-line px-2 py-1">T {num(fold.temperature_1x2, 2)}</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 text-[11.5px] leading-relaxed text-faint">
              DC = Dixon-Coles Poisson, LOG = multinomial logistic, LGBM = LightGBM. Weights shown are 1X2 pool weights; calibration
              parameters are stored per fold.
            </div>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="flex flex-col items-start justify-between gap-6 rounded-2xl border border-lime/25 bg-[linear-gradient(110deg,rgba(200,255,61,0.10),rgba(200,255,61,0.02)_55%,transparent)] p-7 sm:flex-row sm:items-center lg:p-9">
        <div>
          <Eyebrow>Open book</Eyebrow>
          <h2 className="display mt-2 text-[30px] sm:text-[38px]">Don&apos;t trust the summary. Check the numbers.</h2>
          <p className="mt-2 max-w-2xl text-sm text-muted">Every metric is reproducible from the repository, every prediction ships with fair odds and a closing-line comparison, and the API is public.</p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <Link to="/backtest" className="btn btn-primary">Backtest report <ArrowRight size={15} /></Link>
          <a href="/docs" target="_blank" rel="noreferrer" className="btn btn-ghost">Swagger /docs <ArrowUpRight size={14} /></a>
        </div>
      </section>
    </div>
  );
}
