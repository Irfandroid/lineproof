import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, CaretLeft, CaretRight, MagnifyingGlass, X } from "@phosphor-icons/react";
import { useApi } from "../hooks";
import type { MatchSummary, Meta } from "../types";
import { dateFmt, num, odds, pct, pp } from "../format";
import { Chip, ErrorBox, Eyebrow, Loading, PageHeader, ProbBar } from "../components/ui";

interface Page {
  items: MatchSummary[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export default function Matches() {
  const meta = useApi<Meta>("/api/meta");
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const league = params.get("league") ?? "";
  const season = params.get("season") ?? "";
  const q = params.get("q") ?? "";
  const page = Math.max(1, parseInt(params.get("page") ?? "1", 10) || 1);
  const [search, setSearch] = useState(q);

  useEffect(() => {
    setSearch(q);
  }, [q]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (search.trim() !== q) update({ q: search.trim(), page: "1" });
    }, 260);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  function update(patch: Record<string, string>) {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => {
      if (v) next.set(k, v);
      else next.delete(k);
    });
    setParams(next, { replace: true });
  }

  const path = useMemo(() => {
    const sp = new URLSearchParams();
    if (league) sp.set("league", league);
    if (season) sp.set("season", season);
    if (q) sp.set("q", q);
    sp.set("page", String(page));
    sp.set("page_size", "25");
    return `/api/matches?${sp.toString()}`;
  }, [league, season, q, page]);

  const { data, loading, error, reload } = useApi<Page>(path);
  const hasFilters = Boolean(league || season || q);
  const pageNumbers = useMemo(() => {
    const total = data?.pages ?? 1;
    const cur = data?.page ?? 1;
    const start = Math.max(1, Math.min(cur - 2, total - 4));
    const end = Math.min(total, start + 4);
    const out: number[] = [];
    for (let i = start; i <= end; i++) out.push(i);
    return out;
  }, [data]);

  return (
    <div>
      <PageHeader
        index="01"
        eyebrow="Historical out-of-sample fixtures"
        title="Match Lab"
        lede="Explore every walk-forward test fixture across five leagues. Model probabilities were produced before kickoff; closing market prices are shown beside them, never inside them."
      >
        <Chip tone="lime">{data ? `${data.total.toLocaleString()} fixtures` : "loading"}</Chip>
        <Chip>Seasons 2022-23 → 2024-25</Chip>
      </PageHeader>

      {/* Filters */}
      <div className="panel mb-5 grid gap-3 p-4 md:grid-cols-[1fr_1fr_1.4fr_auto]">
        <div>
          <label className="label" htmlFor="league">League</label>
          <select id="league" className="field" value={league} onChange={(e) => update({ league: e.target.value, page: "1" })}>
            <option value="">All leagues</option>
            {(meta.data?.leagues ?? []).map((l) => (
              <option key={l.code} value={l.code}>{l.name} · {l.country}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="season">Season</label>
          <select id="season" className="field" value={season} onChange={(e) => update({ season: e.target.value, page: "1" })}>
            <option value="">All test seasons</option>
            {["2024-25", "2023-24", "2022-23"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="team-search">Team</label>
          <div className="relative">
            <MagnifyingGlass size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
            <input
              id="team-search"
              className="field !pl-9"
              placeholder="Search Arsenal, PSG, Inter…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              autoComplete="off"
            />
            {search && (
              <button
                type="button"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-faint hover:text-chalk"
                onClick={() => setSearch("")}
                aria-label="Clear team search"
              >
                <X size={14} />
              </button>
            )}
          </div>
        </div>
        <div className="flex items-end">
          {hasFilters && (
            <button
              type="button"
              className="btn btn-ghost w-full md:w-auto"
              onClick={() => { setSearch(""); setParams(new URLSearchParams(), { replace: true }); }}
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data && <Loading label="Loading fixtures" />}

      {data && (
        <>
          {/* Desktop table */}
          <div className="panel hidden overflow-hidden lg:block">
            <div className="overflow-x-auto">
              <table className="table-base min-w-[980px]">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Fixture</th>
                    <th>Result</th>
                    <th>Model 1X2</th>
                    <th className="text-right">Fair home</th>
                    <th className="text-right">Market home</th>
                    <th className="text-right">Model − market</th>
                    <th className="text-right">AH cover edge</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((m) => {
                    const mkt = m.market_close_1x2_probs;
                    const ahEdge = m.ah_model_home !== null && m.ah_market_home !== null ? m.ah_model_home - m.ah_market_home : null;
                    return (
                      <tr key={m.match_id} className="cursor-pointer" onClick={() => navigate(`/matches/${m.match_id}`)}>
                        <td className="whitespace-nowrap text-faint">
                          <div className="tabular text-[12px] text-muted">{dateFmt(m.date)}</div>
                          <div className="mt-0.5 font-mono text-[10px] text-faint">{m.league} · {m.season}</div>
                        </td>
                        <td>
                          <Link to={`/matches/${m.match_id}`} className="block" onClick={(e) => e.stopPropagation()}>
                            <div className="font-medium text-chalk">{m.home_team} <span className="text-faint">vs</span> {m.away_team}</div>
                            <div className="mt-1 font-mono text-[10px] text-faint">{m.league_name}</div>
                          </Link>
                        </td>
                        <td>
                          <span className="tabular inline-flex items-center gap-1.5 rounded-lg border border-line bg-ink/60 px-2.5 py-1 text-[13px] text-chalk">
                            {m.home_goals}<span className="text-faint">–</span>{m.away_goals}
                          </span>
                        </td>
                        <td className="min-w-[180px]">
                          <ProbBar home={m.probs.home} draw={m.probs.draw} away={m.probs.away} height={6} showLegend={false} />
                          <div className="tabular mt-1.5 flex gap-2.5 text-[11px] text-muted">
                            <span className="text-lime">{pct(m.probs.home)}</span>
                            <span className="text-amber">{pct(m.probs.draw)}</span>
                            <span className="text-sky">{pct(m.probs.away)}</span>
                          </div>
                        </td>
                        <td className="tabular text-right text-chalk">{odds(m.fair_odds.home)}</td>
                        <td className="tabular text-right text-muted">{mkt ? pct(mkt[0]) : "—"}</td>
                        <td className={`tabular text-right ${(m.edge_home ?? 0) >= 0 ? "text-lime" : "text-coral"}`}>{m.edge_home !== null ? pp(m.edge_home) : "—"}</td>
                        <td className={`tabular text-right ${(ahEdge ?? 0) >= 0 ? "text-lime" : "text-coral"}`}>{ahEdge !== null ? pp(ahEdge) : "—"}</td>
                        <td className="text-right">
                          <Link to={`/matches/${m.match_id}`} className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line text-muted hover:border-lime/50 hover:text-lime" aria-label={`Open ${m.home_team} vs ${m.away_team}`} onClick={(e) => e.stopPropagation()}>
                            <ArrowRight size={15} />
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Mobile cards */}
          <div className="space-y-3 lg:hidden">
            {data.items.map((m) => (
              <Link key={m.match_id} to={`/matches/${m.match_id}`} className="panel block p-4">
                <div className="flex items-center justify-between text-[11px] text-faint">
                  <span>{m.league} · {m.season}</span>
                  <span className="tabular">{dateFmt(m.date)}</span>
                </div>
                <div className="mt-2 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="truncate font-medium text-chalk">{m.home_team} <span className="text-faint">vs</span> {m.away_team}</div>
                  </div>
                  <span className="tabular shrink-0 rounded-lg border border-line bg-ink/60 px-2.5 py-1 text-[13px]">{m.home_goals}–{m.away_goals}</span>
                </div>
                <div className="mt-3">
                  <ProbBar home={m.probs.home} draw={m.probs.draw} away={m.probs.away} height={7} />
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
                  <div><div className="eyebrow !text-[9px]">Fair home</div><div className="tabular mt-1 text-chalk">{odds(m.fair_odds.home)}</div></div>
                  <div><div className="eyebrow !text-[9px]">Market home</div><div className="tabular mt-1 text-chalk">{m.market_close_1x2_probs ? pct(m.market_close_1x2_probs[0]) : "—"}</div></div>
                  <div><div className="eyebrow !text-[9px]">Model − market</div><div className={`tabular mt-1 ${(m.edge_home ?? 0) >= 0 ? "text-lime" : "text-coral"}`}>{m.edge_home !== null ? pp(m.edge_home) : "—"}</div></div>
                </div>
              </Link>
            ))}
          </div>

          {data.items.length === 0 && (
            <div className="panel p-8 text-center text-sm text-muted">No fixtures match these filters. Try clearing the team search.</div>
          )}

          {/* Pagination */}
          {data.pages > 1 && (
            <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
              <div className="font-mono text-[11px] text-faint">
                Page {data.page} of {data.pages} · {data.total.toLocaleString()} fixtures
              </div>
              <div className="flex items-center gap-1.5">
                <button className="btn btn-ghost btn-sm !px-2.5" disabled={page <= 1} onClick={() => update({ page: String(page - 1) })} aria-label="Previous page">
                  <CaretLeft size={14} />
                </button>
                {pageNumbers.map((p) => (
                  <button
                    key={p}
                    className={`h-8 min-w-8 rounded-lg border px-2 font-mono text-[11px] transition-colors ${p === page ? "border-lime/60 bg-lime/10 text-lime" : "border-line text-muted hover:border-line-strong hover:text-chalk"}`}
                    onClick={() => update({ page: String(p) })}
                  >
                    {p}
                  </button>
                ))}
                <button className="btn btn-ghost btn-sm !px-2.5" disabled={page >= data.pages} onClick={() => update({ page: String(page + 1) })} aria-label="Next page">
                  <CaretRight size={14} />
                </button>
              </div>
            </div>
          )}
        </>
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-2 text-[11.5px] text-faint">
        <span>Edge = model probability minus margin-free closing market probability. Positive edge is not proof of value.</span>
        <span className="font-mono">Model version: {meta.data?.model_version ?? "lineproof-v1"}</span>
      </div>
    </div>
  );
}
