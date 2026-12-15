import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Broadcast,
  CheckCircle,
  Info,
  ShieldCheck,
  Warning,
} from "@phosphor-icons/react";
import { useApi } from "../hooks";
import type { MatchDetail as MatchDetailType, Preview, ReplaySummary } from "../types";
import { dateFmt, lineFmt, num, odds, pct, pp, signedOdds } from "../format";
import { Chip, ErrorBox, Eyebrow, KeyValue, Loading, ProbBar, SectionTitle, TwoWayBar } from "../components/ui";
import { ScorelineHeatmap } from "../components/charts";

function GeneratorChip({ generator }: { generator: string }) {
  if (generator === "llm") return <Chip tone="lime">LLM · verified</Chip>;
  if (generator === "template_fallback") return <Chip tone="amber">Template fallback</Chip>;
  return <Chip tone="sky">Grounded template</Chip>;
}

export default function MatchDetail() {
  const { matchId } = useParams<{ matchId: string }>();
  const navigate = useNavigate();
  const detail = useApi<MatchDetailType>(matchId ? `/api/matches/${encodeURIComponent(matchId)}` : null);
  const preview = useApi<Preview>(matchId ? `/api/matches/${encodeURIComponent(matchId)}/preview` : null);
  const replays = useApi<{ items: ReplaySummary[] }>("/api/live/replays");

  if (detail.loading) return <Loading label="Loading match breakdown" />;
  if (detail.error || !detail.data) return <ErrorBox message={detail.error ?? "Match not found"} onRetry={detail.reload} />;
  const m = detail.data;
  const edge = m.edge;
  const mkt = m.market ?? {};
  const ah = m.ah ?? {};
  const ratings = m.ratings ?? {};
  const stats = m.market_stats ?? {};
  const replay = replays.data?.items?.find((r) => r.match_id === m.match_id);
  const mk = mkt.close_1x2_probs as number[] | null | undefined;
  const mkOu = mkt.close_ou25_probs as number[] | null | undefined;
  const open1 = mkt.open_1x2 as number[] | null | undefined;
  const close1 = mkt.close_1x2 as number[] | null | undefined;
  const ahModel = ah.model_home_prob as number | null | undefined;
  const ahMarket = ah.market_home_prob as number | null | undefined;
  const ahEdge = ahModel != null && ahMarket != null ? ahModel - ahMarket : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/matches" className="inline-flex items-center gap-2 text-[13px] text-muted hover:text-chalk">
          <ArrowLeft size={15} /> Back to Match Lab
        </Link>
        <div className="flex flex-wrap gap-2">
          <Chip>Out-of-sample test fixture</Chip>
          <Chip tone="lime">{m.league_name} · {m.season}</Chip>
        </div>
      </div>

      {/* Fixture header */}
      <section className="panel overflow-hidden fade-in">
        <div className="grid gap-6 p-6 lg:grid-cols-[1fr_auto_1fr] lg:items-center lg:p-8">
          <div>
            <Eyebrow>Home</Eyebrow>
            <div className="display mt-2 text-[32px] sm:text-[42px]">{m.home_team}</div>
            <div className="mt-2 font-mono text-[11px] text-faint">Elo {num(ratings.elo_home, 1)} · Glicko {num(ratings.glicko_home, 1)}</div>
          </div>
          <div className="flex flex-col items-center justify-center">
            <div className="rounded-2xl border border-line bg-ink/70 px-6 py-4 text-center">
              <div className="tabular text-[38px] leading-none text-chalk sm:text-[46px]">
                {m.home_goals}<span className="mx-2 text-faint">–</span>{m.away_goals}
              </div>
              <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-faint">Actual result</div>
            </div>
            <div className="tabular mt-3 text-[11px] text-faint">{dateFmt(m.date)}</div>
          </div>
          <div className="lg:text-right">
            <Eyebrow>Away</Eyebrow>
            <div className="display mt-2 text-[32px] sm:text-[42px]">{m.away_team}</div>
            <div className="mt-2 font-mono text-[11px] text-faint">Elo {num(ratings.elo_away, 1)} · Glicko {num(ratings.glicko_away, 1)}</div>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-px border-t border-line bg-line/60 sm:grid-cols-4">
          {[
            { label: "Model 1X2", value: `${pct(m.probs.home, 0)} / ${pct(m.probs.draw, 0)} / ${pct(m.probs.away, 0)}`, sub: "home / draw / away" },
            { label: "Fair home odds", value: odds(m.fair_odds.home), sub: `implied ${pct(m.probs.home)}` },
            { label: "Market close home", value: mk ? pct(mk[0]) : "—", sub: mk ? "no-vig Pinnacle/average" : "no quote" },
            { label: "Model − market", value: edge ? pp(edge.home) : "—", sub: "home side; not proof of value" },
          ].map((s) => (
            <div key={s.label} className="bg-ink/70 px-5 py-4">
              <div className="eyebrow">{s.label}</div>
              <div className="tabular mt-1.5 text-[17px] text-chalk">{s.value}</div>
              <div className="mt-1 text-[11px] text-faint">{s.sub}</div>
            </div>
          ))}
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[1.45fr_1fr]">
        {/* Left: pricing */}
        <div className="space-y-5">
          {/* 1X2 */}
          <section className="panel p-5 lg:p-6">
            <SectionTitle index="01" title="1X2 probability" sub="Model vs margin-free closing market. Fair odds are 1 / probability before bookmaker margin." />
            <ProbBar home={m.probs.home} draw={m.probs.draw} away={m.probs.away} height={13} />
            <div className="mt-6 overflow-x-auto">
              <table className="table-base min-w-[560px]">
                <thead>
                  <tr>
                    <th>Outcome</th>
                    <th className="text-right">Model</th>
                    <th className="text-right">Fair odds</th>
                    <th className="text-right">Market close</th>
                    <th className="text-right">Edge</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    { label: `${m.home_team} win`, p: m.probs.home, fo: m.fair_odds.home, mk: mk?.[0], e: edge?.home, color: "#c8ff3d" },
                    { label: "Draw", p: m.probs.draw, fo: m.fair_odds.draw, mk: mk?.[1], e: edge?.draw, color: "#ffb454" },
                    { label: `${m.away_team} win`, p: m.probs.away, fo: m.fair_odds.away, mk: mk?.[2], e: edge?.away, color: "#7dd3fc" },
                  ].map((r) => (
                    <tr key={r.label}>
                      <td>
                        <span className="inline-flex items-center gap-2 text-chalk">
                          <span className="h-2 w-2 rounded-full" style={{ background: r.color }} /> {r.label}
                        </span>
                      </td>
                      <td className="tabular text-right text-chalk">{pct(r.p)}</td>
                      <td className="tabular text-right text-muted">{odds(r.fo)}</td>
                      <td className="tabular text-right text-muted">{r.mk !== undefined ? pct(r.mk) : "—"}</td>
                      <td className={`tabular text-right ${(r.e ?? 0) >= 0 ? "text-lime" : "text-coral"}`}>{r.e !== undefined ? pp(r.e) : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {mk && (
              <div className="mt-4">
                <div className="mb-2 flex items-center justify-between text-[11px] text-faint">
                  <span>Closing market distribution</span>
                  <span className="font-mono">source: {String(mkt.source_1x2 ?? "closing")}</span>
                </div>
                <ProbBar home={mk[0]} draw={mk[1]} away={mk[2]} height={7} />
              </div>
            )}
          </section>

          {/* O/U + AH */}
          <div className="grid gap-5 lg:grid-cols-2">
            <section className="panel p-5">
              <Eyebrow>02 · Over / Under 2.5</Eyebrow>
              <div className="mt-4 flex items-end justify-between">
                <div>
                  <div className="tabular text-[32px] leading-none text-lime">{pct(m.probs.over25)}</div>
                  <div className="mt-1.5 font-mono text-[10.5px] uppercase tracking-[0.1em] text-faint">Over 2.5 · fair {odds(m.fair_odds.over25)}</div>
                </div>
                <div className="text-right">
                  <div className="tabular text-[22px] leading-none text-chalk">{pct(m.probs.under25)}</div>
                  <div className="mt-1.5 font-mono text-[10.5px] uppercase tracking-[0.1em] text-faint">Under 2.5 · fair {odds(m.fair_odds.under25)}</div>
                </div>
              </div>
              <div className="mt-4">
                <TwoWayBar left={m.probs.over25} right={m.probs.under25} leftColor="#c8ff3d" rightColor="#36594a" />
              </div>
              <div className="mt-5 space-y-1">
                <KeyValue k="Market closing over" v={mkOu ? pct(mkOu[0]) : "—"} />
                <KeyValue k="Model − market" v={mkOu ? pp(m.probs.over25 - mkOu[0]) : "—"} />
                <KeyValue k="Fair under odds" v={odds(m.fair_odds.under25)} />
              </div>
            </section>

            <section className="panel p-5">
              <Eyebrow>03 · Asian Handicap</Eyebrow>
              <div className="mt-4 flex items-end justify-between gap-3">
                <div>
                  <div className="tabular text-[32px] leading-none text-chalk">{lineFmt(ah.model_line)}</div>
                  <div className="mt-1.5 font-mono text-[10.5px] uppercase tracking-[0.1em] text-faint">home line · effective cover</div>
                </div>
                <Chip tone={(ahEdge ?? 0) >= 0 ? "lime" : "amber"}>{ahEdge !== null ? `${pp(ahEdge)} vs close` : "no close quote"}</Chip>
              </div>
              <div className="mt-4 space-y-1">
                <KeyValue k="Model home cover" v={ahModel != null ? pct(ahModel) : "—"} />
                <KeyValue k="Fair home odds" v={ahModel != null ? odds(1 / ahModel) : "—"} />
                <KeyValue k="Market close home cover" v={ahMarket != null ? pct(ahMarket) : "—"} />
                <KeyValue k="Model away cover" v={ah.model_away_prob != null ? pct(ah.model_away_prob) : "—"} />
                <KeyValue k="Opening → closing line" v={`${lineFmt(ah.open_line)} → ${lineFmt(ah.close_line)}`} />
              </div>
              <p className="mt-3 text-[11px] leading-relaxed text-faint">
                Push mass is excluded from effective cover probability; quarter lines produce half-win and half-loss outcomes.
              </p>
            </section>
          </div>

          {/* Scoreline + ratings */}
          <div className="grid gap-5 lg:grid-cols-[1.05fr_0.95fr]">
            <section className="panel p-5">
              <Eyebrow>04 · Scoreline grid</Eyebrow>
              <p className="mt-1.5 text-[12px] text-faint">Dixon-Coles probabilities for {m.home_team} vs {m.away_team} (λ {num(m.model.lambda_home, 2)} – {num(m.model.lambda_away, 2)}, ρ {num(m.model.rho, 2)}).</p>
              <div className="mt-4">
                <ScorelineHeatmap matrix={m.scorelines} homeTeam={m.home_team} awayTeam={m.away_team} />
              </div>
            </section>

            <section className="panel p-5">
              <Eyebrow>05 · Ratings, form & rest</Eyebrow>
              <div className="mt-4 space-y-4">
                {[
                  { label: "Elo rating", h: num(ratings.elo_home, 0), a: num(ratings.elo_away, 0), hv: ratings.elo_home ?? 0, av: ratings.elo_away ?? 0 },
                  { label: "Glicko-1 rating", h: num(ratings.glicko_home, 0), a: num(ratings.glicko_away, 0), hv: ratings.glicko_home ?? 0, av: ratings.glicko_away ?? 0 },
                  { label: "Last-5 points / game", h: num(ratings.form5_points_home, 2), a: num(ratings.form5_points_away, 2), hv: ratings.form5_points_home ?? 0, av: ratings.form5_points_away ?? 0 },
                  { label: "Rest days", h: String(ratings.rest_days_home ?? "—"), a: String(ratings.rest_days_away ?? "—"), hv: ratings.rest_days_home ?? 0, av: ratings.rest_days_away ?? 0 },
                ].map((row) => {
                  const total = row.hv + row.av || 1;
                  return (
                    <div key={row.label}>
                      <div className="mb-1.5 flex items-center justify-between text-[11.5px] text-muted">
                        <span className="tabular text-chalk">{row.h}</span>
                        <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-faint">{row.label}</span>
                        <span className="tabular text-chalk">{row.a}</span>
                      </div>
                      <div className="flex h-1.5 gap-1 overflow-hidden rounded-full">
                        <div className="rounded-full bg-lime/80" style={{ width: `${(row.hv / total) * 100}%` }} />
                        <div className="rounded-full bg-sky/70" style={{ width: `${(row.av / total) * 100}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-5 grid grid-cols-2 gap-3 border-t border-line/70 pt-4 text-[12px]">
                <div>
                  <div className="eyebrow !text-[9.5px]">Goals for (last 5 avg)</div>
                  <div className="tabular mt-1 text-chalk">{num(ratings.form5_gf_home, 2)} <span className="text-faint">vs</span> {num(ratings.form5_gf_away, 2)}</div>
                </div>
                <div>
                  <div className="eyebrow !text-[9.5px]">Goals against (last 5 avg)</div>
                  <div className="tabular mt-1 text-chalk">{num(ratings.form5_ga_home, 2)} <span className="text-faint">vs</span> {num(ratings.form5_ga_away, 2)}</div>
                </div>
              </div>
            </section>
          </div>

          {/* Market movement & flags */}
          <section className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <Eyebrow>06 · Market movement & heuristic flags</Eyebrow>
                <p className="mt-1.5 text-[12px] text-faint">Opening to closing line at Pinnacle (where quoted). Flags are a screen for analyst review, never evidence of integrity risk.</p>
              </div>
              <Chip>Heuristic only</Chip>
            </div>
            <div className="mt-4 grid gap-5 lg:grid-cols-2">
              <div>
                <div className="grid grid-cols-4 gap-2 font-mono text-[10px] uppercase tracking-[0.08em] text-faint">
                  <span>Outcome</span><span className="text-right">Open</span><span className="text-right">Close</span><span className="text-right">No-vig move</span>
                </div>
                {[
                  { label: "Home", o: open1?.[0], c: close1?.[0], mv: stats.open_to_close_move?.home },
                  { label: "Draw", o: open1?.[1], c: close1?.[1], mv: stats.open_to_close_move?.draw },
                  { label: "Away", o: open1?.[2], c: close1?.[2], mv: stats.open_to_close_move?.away },
                ].map((r) => (
                  <div key={r.label} className="tabular grid grid-cols-4 gap-2 border-b border-line/60 py-2.5 text-[12.5px] last:border-b-0">
                    <span className="text-muted">{r.label}</span>
                    <span className="text-right text-chalk">{r.o != null ? r.o.toFixed(2) : "—"}</span>
                    <span className="text-right text-chalk">{r.c != null ? r.c.toFixed(2) : "—"}</span>
                    <span className={`text-right ${(r.mv ?? 0) >= 0 ? "text-lime" : "text-coral"}`}>{r.mv != null ? `${r.mv >= 0 ? "+" : ""}${(r.mv * 100).toFixed(1)} pts` : "—"}</span>
                  </div>
                ))}
                <div className="tabular mt-3 flex items-center justify-between text-[11.5px] text-faint">
                  <span>Closing 1X2 overround</span>
                  <span className="text-chalk">{stats.overround_1x2_close != null ? `${(stats.overround_1x2_close * 100).toFixed(2)}%` : "—"}</span>
                </div>
              </div>
              <div>
                {m.flags.length === 0 ? (
                  <div className="flex items-start gap-2.5 rounded-xl border border-line/70 bg-ink/40 p-4 text-[12.5px] text-muted">
                    <CheckCircle size={17} className="mt-0.5 shrink-0 text-lime" />
                    No heuristic flags triggered for this fixture.
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {m.flags.map((f) => (
                      <div key={f.code} className="flex items-start gap-2.5 rounded-xl border border-amber/25 bg-amber/[0.05] p-3.5 text-[12.5px] text-chalk">
                        <Warning size={16} className="mt-0.5 shrink-0 text-amber" />
                        <div>
                          <div className="font-medium">{f.label}</div>
                          <div className="mt-0.5 font-mono text-[10px] uppercase tracking-[0.08em] text-faint">{f.code} · {f.severity}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                <p className="mt-3 text-[11px] leading-relaxed text-faint">{m.flags_note}</p>
              </div>
            </div>
          </section>
        </div>

        {/* Right: preview & replay */}
        <aside className="space-y-5">
          {replay && (
            <section className="panel border-lime/25 p-5">
              <div className="flex items-center gap-2 text-lime">
                <Broadcast size={18} />
                <span className="eyebrow !text-lime">Event replay available</span>
              </div>
              <p className="mt-2 text-[13px] leading-relaxed text-muted">
                This fixture is one of the StatsBomb Ligue 1 2022-23 replays. Step through its goals, penalties and red cards with the in-play engine.
              </p>
              <button className="btn btn-primary btn-sm mt-4 w-full" onClick={() => navigate(`/live?replay=${replay.replay_id}`)}>
                Open in Live Replay <ArrowRight size={14} />
              </button>
            </section>
          )}

          <section className="panel p-5 lg:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Eyebrow>Grounded preview</Eyebrow>
              {preview.data && <GeneratorChip generator={preview.data.generator} />}
            </div>

            {preview.loading && <div className="mt-5 space-y-3"><div className="skeleton h-5 w-2/3" /><div className="skeleton h-3 w-full" /><div className="skeleton h-3 w-11/12" /><div className="skeleton h-3 w-4/5" /></div>}
            {preview.error && <div className="mt-4 text-sm text-coral">{preview.error}</div>}
            {preview.data && (
              <>
                <div className={`mt-4 flex items-center gap-2 rounded-xl border px-3.5 py-2.5 text-[12px] ${preview.data.verification.valid ? "border-lime/25 bg-lime/[0.05] text-lime" : "border-coral/30 bg-coral/[0.06] text-coral"}`}>
                  {preview.data.verification.valid ? <ShieldCheck size={16} /> : <Warning size={16} />}
                  {preview.data.verification.valid
                    ? `Verified · ${preview.data.verification.checked_numbers} numeric claims match cited facts`
                    : `Verification failed · ${preview.data.verification.errors.length} issue(s)`}
                </div>
                {preview.data.fallback_reason && (
                  <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber/25 bg-amber/[0.05] p-3 text-[11.5px] leading-relaxed text-amber">
                    <Info size={15} className="mt-0.5 shrink-0" />
                    <span>LLM output was rejected and replaced by the deterministic template: {preview.data.fallback_reason}</span>
                  </div>
                )}
                <h2 className="mt-4 text-[22px] font-medium leading-tight tracking-[-0.025em] text-chalk">{preview.data.headline}</h2>
                <div className="mt-4 space-y-3.5">
                  {preview.data.paragraphs.map((p, i) => (
                    <div key={i}>
                      <p className="text-[13.5px] leading-relaxed text-muted">{p.text}</p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {p.fact_ids.map((fid) => (
                          <span key={fid} className="rounded-md border border-line/80 bg-ink/50 px-1.5 py-0.5 font-mono text-[9.5px] text-faint">{fid}</span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-6 border-t border-line/70 pt-4">
                  <Eyebrow>Citations · BM25 retrieval corpus</Eyebrow>
                  <div className="mt-3 space-y-2">
                    {preview.data.citations.map((c) => (
                      <details key={c.id} className="group rounded-xl border border-line/70 bg-ink/35 px-3.5 py-2.5">
                        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-[12.5px] text-chalk">
                          <span>{c.title}</span>
                          <span className="font-mono text-[9.5px] text-faint">{c.id}</span>
                        </summary>
                        <p className="mt-2 text-[12px] leading-relaxed text-muted">{c.text}</p>
                      </details>
                    ))}
                  </div>
                </div>
                <p className="mt-5 text-[11px] leading-relaxed text-faint">{preview.data.disclaimer}</p>
              </>
            )}
          </section>

          <section className="panel-soft p-5">
            <Eyebrow>Data notes</Eyebrow>
            <div className="mt-3 space-y-1">
              <KeyValue k="Closing market source" v={String(mkt.source_1x2 ?? "n/a")} />
              <KeyValue k="Closing AH source" v={String(mkt.source_ah ?? "n/a")} />
              <KeyValue k="Actual score" v={`${m.home_goals}–${m.away_goals} (${m.result})`} />
              <KeyValue k="Fixture ID" v={<span className="break-all text-[11px]">{m.match_id}</span>} />
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-faint">
              Pre-match features use only earlier matches. The displayed score is included for review after the fact and never entered the prediction.
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
