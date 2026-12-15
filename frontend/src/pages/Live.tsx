import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowClockwise,
  Broadcast,
  Pause,
  Play,
  SoccerBall,
  Warning,
} from "@phosphor-icons/react";
import { apiPost, websocketUrl } from "../api";
import { useApi } from "../hooks";
import type { LiveTick, ReplayEvent, ReplaySummary } from "../types";
import { dateFmt, lineFmt, num, odds, pct } from "../format";
import { Chip, ErrorBox, Eyebrow, KeyValue, Loading, PageHeader } from "../components/ui";
import { LiveProbChart, type LivePoint } from "../components/charts";

const SPEEDS = [2, 6, 12, 24];

function eventLabel(ev: ReplayEvent): string {
  switch (ev.type) {
    case "kickoff": return "Kick-off";
    case "goal": return ev.detail === "Own goal" ? "Own goal" : "Goal";
    case "penalty_goal": return "Penalty scored";
    case "penalty_missed": return "Penalty missed";
    case "penalty_awarded": return "Penalty awarded";
    case "red_card": return "Red card";
    case "half_time": return "Half-time";
    case "second_half": return "Second half";
    case "full_time": return "Full-time";
    case "goal_disallowed": return "Goal disallowed";
    default: return ev.type;
  }
}

function pointFromTick(t: LiveTick): LivePoint {
  return { minute: t.minute, home: t.probabilities.home, draw: t.probabilities.draw, away: t.probabilities.away, over25: t.probabilities.over25 };
}

export default function Live() {
  const replays = useApi<{ items: ReplaySummary[] }>("/api/live/replays");
  const [params, setParams] = useSearchParams();
  const initialParam = params.get("replay");
  const [selectedId, setSelectedId] = useState<string | null>(initialParam);
  const [tick, setTick] = useState<LiveTick | null>(null);
  const [replayMeta, setReplayMeta] = useState<ReplaySummary | null>(null);
  const [history, setHistory] = useState<LivePoint[]>([]);
  const [feed, setFeed] = useState<ReplayEvent[]>([]);
  const [markers, setMarkers] = useState<{ minute: number; label: string }[]>([]);
  const [speed, setSpeed] = useState(6);
  const [paused, setPaused] = useState(false);
  const [connected, setConnected] = useState(false);
  const [starting, setStarting] = useState(false);
  const [finished, setFinished] = useState(false);
  const [wsError, setWsError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const runIdRef = useRef(0);
  const autoStarted = useRef(false);

  const startReplay = useCallback(async (replayId: string, nextSpeed: number) => {
    const runId = ++runIdRef.current;
    if (wsRef.current) {
      try { wsRef.current.close(); } catch { /* ignore */ }
      wsRef.current = null;
    }
    setStarting(true);
    setWsError(null);
    setFinished(false);
    setPaused(false);
    setTick(null);
    setHistory([]);
    setFeed([]);
    setMarkers([]);
    setReplayMeta(replays.data?.items?.find((r) => r.replay_id === replayId) ?? null);
    try {
      const session = await apiPost<{ session_id: string; ws_url: string; speed: number }>("/api/live/sessions", { replay_id: replayId, speed: nextSpeed });
      if (runId !== runIdRef.current) return;
      const ws = new WebSocket(websocketUrl(session.ws_url));
      wsRef.current = ws;
      ws.onopen = () => {
        if (runId === runIdRef.current) setConnected(true);
      };
      ws.onerror = () => {
        if (runId === runIdRef.current) setWsError("Live replay connection error. The server may be waking up; try Restart.");
      };
      ws.onclose = () => {
        if (runId === runIdRef.current) setConnected(false);
      };
      ws.onmessage = (raw) => {
        if (runId !== runIdRef.current) return;
        let msg: LiveTick;
        try { msg = JSON.parse(raw.data) as LiveTick; } catch { return; }
        if (msg.type === "snapshot") {
          setTick(msg);
          if (msg.replay) setReplayMeta(msg.replay);
          setHistory([pointFromTick(msg)]);
          setFeed(msg.events ?? []);
          setMarkers([]);
          setPaused(false);
          setSpeed(msg.control?.speed ?? nextSpeed);
          setStarting(false);
          setFinished(false);
        } else if (msg.type === "tick") {
          setTick(msg);
          setHistory((prev) => [...prev, pointFromTick(msg)]);
          if (msg.events && msg.events.length > 0) {
            setFeed((prev) => [...prev, ...(msg.events ?? [])]);
            setMarkers((prev) => [
              ...prev,
              ...(msg.events ?? [])
                .filter((e) => ["goal", "penalty_goal", "penalty_missed", "red_card"].includes(e.type))
                .map((e) => ({ minute: Math.min(90, e.minute + e.second / 60), label: eventLabel(e) })),
            ]);
          }
        } else if (msg.type === "finished") {
          setTick(msg);
          setFinished(true);
          setPaused(true);
        } else if (msg.type === "control") {
          const ctrl = (msg.control ?? msg) as { paused?: boolean; speed?: number };
          if (typeof ctrl.paused === "boolean") setPaused(ctrl.paused);
          if (typeof ctrl.speed === "number") setSpeed(ctrl.speed);
        }
      };
    } catch (err: any) {
      if (runId === runIdRef.current) {
        setWsError(err?.message ?? "Could not start replay session");
        setStarting(false);
      }
    }
  }, [replays.data]);

  // Auto-start once when replay list arrives.
  useEffect(() => {
    if (!replays.data?.items?.length || autoStarted.current) return;
    autoStarted.current = true;
    const items = replays.data.items;
    const wanted = initialParam && items.some((r) => r.replay_id === initialParam) ? initialParam : items[0].replay_id;
    setSelectedId(wanted);
    void startReplay(wanted, speed);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [replays.data]);

  useEffect(() => {
    return () => {
      runIdRef.current += 1;
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  function selectReplay(id: string) {
    setSelectedId(id);
    const next = new URLSearchParams(params);
    next.set("replay", id);
    setParams(next, { replace: true });
    void startReplay(id, speed);
  }

  function sendControl(action: string, extra: Record<string, unknown> = {}) {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action, ...extra }));
    }
  }

  function togglePause() {
    if (finished) {
      if (selectedId) void startReplay(selectedId, speed);
      return;
    }
    const next = !paused;
    setPaused(next);
    sendControl(next ? "pause" : "resume");
  }

  function changeSpeed(s: number) {
    setSpeed(s);
    sendControl("set_speed", { speed: s });
  }

  function restart() {
    if (selectedId) void startReplay(selectedId, speed);
  }

  const sortedFeed = useMemo(() => [...feed].reverse(), [feed]);
  const status = tick?.status ?? "open";
  const minute = tick?.minute ?? 0;
  const progress = Math.min(100, (minute / 90) * 100);
  const activeReplay = replayMeta ?? replays.data?.items?.find((r) => r.replay_id === selectedId) ?? null;

  if (replays.loading) return <Loading label="Loading replay fixtures" />;
  if (replays.error || !replays.data) return <ErrorBox message={replays.error ?? "No replays available"} onRetry={replays.reload} />;

  const statusChip =
    status === "suspended" ? <Chip tone="amber"><span className="h-1.5 w-1.5 rounded-full bg-amber dot-pulse" /> Market suspended</Chip> :
    status === "halftime" ? <Chip tone="sky">Half-time</Chip> :
    status === "fulltime" ? <Chip>Full-time</Chip> :
    <Chip tone="lime"><span className="h-1.5 w-1.5 rounded-full bg-lime live-dot" /> Market open</Chip>;

  return (
    <div>
      <PageHeader
        index="02"
        eyebrow="In-play replay · simulated clock"
        title="Live in-play replay"
        lede="Eight real Ligue 1 2022-23 matches from StatsBomb Open Data, repriced minute by minute. The in-play engine updates 1X2, Over/Under 2.5 and Asian Handicap probabilities and suspends the market on goals, penalties and red cards. Historical simulation — not a live feed."
      >
        <Chip>WebSocket stream</Chip>
        <Chip tone="amber">Not a live feed</Chip>
      </PageHeader>

      {/* Replay picker */}
      <div className="mb-5 flex gap-3 overflow-x-auto pb-2">
        {replays.data.items.map((r) => {
          const active = r.replay_id === selectedId;
          return (
            <button
              key={r.replay_id}
              type="button"
              onClick={() => selectReplay(r.replay_id)}
              className={`panel panel-hover min-w-[230px] shrink-0 p-3.5 text-left ${active ? "!border-lime/55 bg-lime/[0.05]" : ""}`}
            >
              <div className="flex items-center justify-between text-[10px] text-faint">
                <span className="tabular">{dateFmt(r.date)}</span>
                {active && <span className="h-1.5 w-1.5 rounded-full bg-lime" />}
              </div>
              <div className="mt-2 text-[13.5px] font-medium text-chalk">{r.home_team} <span className="text-faint">vs</span> {r.away_team}</div>
              <div className="mt-2 flex items-center justify-between">
                <span className="tabular text-[12px] text-muted">{r.final_score.home}–{r.final_score.away} FT</span>
                <span className="flex gap-1.5 font-mono text-[9.5px] text-faint">
                  <span>{r.counts.goals}G</span>
                  {r.counts.penalties > 0 && <span className="text-amber">{r.counts.penalties}P</span>}
                  {r.counts.red_cards > 0 && <span className="text-coral">{r.counts.red_cards}R</span>}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {wsError && <div className="mb-5"><ErrorBox message={wsError} onRetry={restart} /></div>}

      {/* Scoreboard */}
      <section className="panel overflow-hidden">
        <div className="grid gap-6 p-5 sm:p-6 lg:grid-cols-[1fr_auto_1fr] lg:items-center">
          <div className="flex items-center justify-between gap-3 lg:justify-start">
            <div>
              <Eyebrow>Home</Eyebrow>
              <div className="mt-1.5 text-[26px] font-medium leading-none tracking-[-0.03em] text-chalk sm:text-[32px]">{activeReplay?.home_team ?? "—"}</div>
              {(tick?.red_cards.home ?? 0) > 0 && <div className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-coral/40 bg-coral/10 px-2 py-0.5 font-mono text-[10px] text-coral">RED × {tick?.red_cards.home}</div>}
            </div>
            <div className="tabular text-[42px] leading-none text-chalk lg:hidden">{tick?.score.home ?? 0}</div>
          </div>
          <div className="order-first flex flex-col items-center lg:order-none">
            <div className="flex items-center gap-2">{statusChip}</div>
            <div className="tabular mt-3 hidden items-center gap-5 text-[46px] leading-none text-chalk lg:flex">
              <span>{tick?.score.home ?? 0}</span>
              <span className="text-faint">–</span>
              <span>{tick?.score.away ?? 0}</span>
            </div>
            <div className="tabular mt-2 text-[26px] leading-none text-lime lg:text-[20px]">{Math.floor(minute)}&apos;<span className="ml-1 text-[13px] text-faint">/ 90&apos;</span></div>
            <div className="relative mt-3 h-1.5 w-full min-w-[220px] overflow-hidden rounded-full bg-ink/90 sm:min-w-[300px]">
              <div className="h-full rounded-full bg-lime transition-[width] duration-200" style={{ width: `${progress}%` }} />
              {markers.map((mk, i) => (
                <span key={i} className="absolute top-1/2 h-2.5 w-[2px] -translate-y-1/2 rounded bg-amber" style={{ left: `${Math.min(100, (mk.minute / 90) * 100)}%` }} title={mk.label} />
              ))}
              <span className="absolute left-1/2 top-1/2 h-2.5 w-[1.5px] -translate-y-1/2 bg-chalk/50" title="Half-time" />
            </div>
          </div>
          <div className="flex items-center justify-between gap-3 lg:justify-end">
            <div className="tabular text-[42px] leading-none text-chalk lg:hidden">{tick?.score.away ?? 0}</div>
            <div className="lg:text-right">
              <Eyebrow>Away</Eyebrow>
              <div className="mt-1.5 text-[26px] font-medium leading-none tracking-[-0.03em] text-chalk sm:text-[32px]">{activeReplay?.away_team ?? "—"}</div>
              {(tick?.red_cards.away ?? 0) > 0 && <div className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-coral/40 bg-coral/10 px-2 py-0.5 font-mono text-[10px] text-coral">RED × {tick?.red_cards.away}</div>}
            </div>
          </div>
        </div>

        {/* Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-ink/40 px-5 py-3.5 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn btn-primary btn-sm min-w-[112px]" onClick={togglePause} disabled={starting || !tick}>
              {finished ? <><ArrowClockwise size={15} /> Replay again</> : paused ? <><Play size={15} weight="fill" /> Resume</> : <><Pause size={15} weight="fill" /> Pause</>}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={restart} disabled={starting || !selectedId}>
              <ArrowClockwise size={15} /> Restart
            </button>
            {starting && <span className="font-mono text-[11px] text-amber live-dot">starting session…</span>}
            {!connected && !starting && !finished && tick && <span className="font-mono text-[11px] text-faint">disconnected</span>}
            {finished && <Chip tone="lime">Replay complete</Chip>}
          </div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-faint">Speed</span>
            <div className="flex overflow-hidden rounded-lg border border-line">
              {SPEEDS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => changeSpeed(s)}
                  className={`h-8 px-2.5 font-mono text-[11px] transition-colors ${speed === s ? "bg-lime text-ink" : "text-muted hover:bg-white/[0.04] hover:text-chalk"}`}
                  title={`${s} match minutes per real second`}
                >
                  {s}×
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {status === "suspended" && (
        <div className="mt-4 flex items-center gap-3 rounded-xl border border-amber/35 bg-amber/[0.07] px-4 py-3 text-[13px] text-amber">
          <Warning size={18} className="shrink-0 dot-pulse" />
          <span><span className="font-medium">Market suspended.</span> Critical event under review; prices will reopen automatically after the one-minute suspension window.</span>
        </div>
      )}

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.5fr_1fr]">
        {/* Left: chart + feed */}
        <div className="space-y-5">
          <section className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <Eyebrow>Live probability path</Eyebrow>
                <p className="mt-1.5 text-[12px] text-faint">Stacked outcome probabilities as the match clock advances · amber ticks mark goals, penalties and red cards.</p>
              </div>
              {tick && (
                <div className="flex flex-wrap gap-3 text-[12px]">
                  <span className="text-lime tabular">H {pct(tick.probabilities.home)}</span>
                  <span className="text-amber tabular">D {pct(tick.probabilities.draw)}</span>
                  <span className="text-sky tabular">A {pct(tick.probabilities.away)}</span>
                  <span className="text-muted tabular">O2.5 {pct(tick.probabilities.over25)}</span>
                </div>
              )}
            </div>
            <div className="mt-4">
              {history.length > 0 ? <LiveProbChart history={history} markers={markers} /> : <div className="skeleton h-[260px] w-full" />}
            </div>
          </section>

          <section className="panel p-5">
            <div className="flex items-center justify-between">
              <Eyebrow>Event feed</Eyebrow>
              <span className="font-mono text-[10px] text-faint">{feed.length} timeline events</span>
            </div>
            <div className="mt-4 max-h-[330px] space-y-2 overflow-y-auto pr-1">
              {sortedFeed.length === 0 && <div className="text-sm text-muted">Waiting for kick-off…</div>}
              {sortedFeed.map((ev, i) => {
                const critical = ["goal", "penalty_goal", "penalty_missed", "red_card"].includes(ev.type);
                const teamName = ev.team === "home" ? activeReplay?.home_team : ev.team === "away" ? activeReplay?.away_team : null;
                return (
                  <div key={`${ev.type}-${ev.minute}-${ev.second}-${i}`} className={`flex items-center gap-3 rounded-xl border px-3.5 py-2.5 ${critical ? "border-amber/25 bg-amber/[0.045]" : "border-line/60 bg-ink/30"}`}>
                    <span className="tabular w-11 shrink-0 text-[11px] text-faint">{ev.minute}&apos;</span>
                    <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${ev.type === "red_card" ? "bg-coral/15 text-coral" : critical ? "bg-amber/15 text-amber" : "bg-white/[0.04] text-muted"}`}>
                      {critical ? <SoccerBall size={15} /> : <Broadcast size={14} />}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13px] text-chalk">
                        {eventLabel(ev)}{teamName ? <span className="text-muted"> · {teamName}</span> : null}
                      </div>
                      {ev.player && <div className="truncate text-[11px] text-faint">{ev.player}{ev.detail && ev.detail !== "Penalty" ? ` · ${ev.detail}` : ""}</div>}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>

        {/* Right: live prices + baseline */}
        <div className="space-y-5">
          <section className="panel p-5">
            <div className="flex items-center justify-between">
              <Eyebrow>Live fair odds</Eyebrow>
              {tick && <span className="font-mono text-[10px] text-faint">last repricing <span className="text-lime">{num(tick.repricing_ms, 2)} ms</span></span>}
            </div>
            {tick ? (
              <>
                <div className="mt-4 overflow-hidden rounded-xl border border-line/70">
                  <table className="table-base">
                    <thead>
                      <tr><th>Market</th><th className="text-right">Probability</th><th className="text-right">Fair odds</th></tr>
                    </thead>
                    <tbody>
                      <tr><td className="text-chalk">{activeReplay?.home_team} win</td><td className="tabular text-right text-lime">{pct(tick.probabilities.home)}</td><td className="tabular text-right">{odds(tick.fair_odds.home)}</td></tr>
                      <tr><td className="text-chalk">Draw</td><td className="tabular text-right text-amber">{pct(tick.probabilities.draw)}</td><td className="tabular text-right">{odds(tick.fair_odds.draw)}</td></tr>
                      <tr><td className="text-chalk">{activeReplay?.away_team} win</td><td className="tabular text-right text-sky">{pct(tick.probabilities.away)}</td><td className="tabular text-right">{odds(tick.fair_odds.away)}</td></tr>
                      <tr><td className="text-chalk">Over 2.5</td><td className="tabular text-right">{pct(tick.probabilities.over25)}</td><td className="tabular text-right">{odds(tick.fair_odds.over25)}</td></tr>
                      <tr><td className="text-chalk">Under 2.5</td><td className="tabular text-right">{pct(tick.probabilities.under25)}</td><td className="tabular text-right">{odds(tick.fair_odds.under25)}</td></tr>
                      <tr><td className="text-chalk">AH {lineFmt(tick.ah_line)} · home cover</td><td className="tabular text-right">{pct(tick.probabilities.ah_home)}</td><td className="tabular text-right">{odds(tick.fair_odds.ah_home)}</td></tr>
                      <tr><td className="text-chalk">AH {lineFmt(tick.ah_line)} · away cover</td><td className="tabular text-right">{pct(tick.probabilities.ah_away)}</td><td className="tabular text-right">{odds(tick.fair_odds.ah_away)}</td></tr>
                    </tbody>
                  </table>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Chip>{status === "suspended" ? "Prices frozen" : "Prices live"}</Chip>
                  <Chip>remaining λ {num(tick.lambdas_remaining.home, 2)} – {num(tick.lambdas_remaining.away, 2)}</Chip>
                  {paused && !finished && <Chip tone="amber">Paused</Chip>}
                </div>
              </>
            ) : (
              <div className="mt-4 space-y-2.5"><div className="skeleton h-8 w-full" /><div className="skeleton h-8 w-full" /><div className="skeleton h-8 w-full" /></div>
            )}
          </section>

          <section className="panel-soft p-5">
            <Eyebrow>Replay baseline · pre-match</Eyebrow>
            {activeReplay ? (
              <>
                <div className="mt-4 grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-lg border border-line/70 bg-ink/40 px-2 py-2.5">
                    <div className="eyebrow !text-[9px]">λ home</div>
                    <div className="tabular mt-1 text-[17px] text-chalk">{num(activeReplay.baseline?.lambda_home, 2)}</div>
                  </div>
                  <div className="rounded-lg border border-line/70 bg-ink/40 px-2 py-2.5">
                    <div className="eyebrow !text-[9px]">λ away</div>
                    <div className="tabular mt-1 text-[17px] text-chalk">{num(activeReplay.baseline?.lambda_away, 2)}</div>
                  </div>
                  <div className="rounded-lg border border-line/70 bg-ink/40 px-2 py-2.5">
                    <div className="eyebrow !text-[9px]">AH line</div>
                    <div className="tabular mt-1 text-[17px] text-chalk">{lineFmt(activeReplay.baseline?.ah_line)}</div>
                  </div>
                </div>
                <div className="mt-4 space-y-1">
                  <KeyValue k="Model pre-match home" v={pct(activeReplay.pre_match_champion?.home)} />
                  <KeyValue k="Model pre-match over 2.5" v={pct(activeReplay.pre_match_champion?.over25)} />
                  {activeReplay.xg && (
                    <>
                      <KeyValue k="xG model · home / away" v={`${num(activeReplay.xg.model_xg?.home, 2)} / ${num(activeReplay.xg.model_xg?.away, 2)}`} />
                      <KeyValue k="StatsBomb xG · home / away" v={`${num(activeReplay.xg.statsbomb_xg?.home, 2)} / ${num(activeReplay.xg.statsbomb_xg?.away, 2)}`} />
                    </>
                  )}
                </div>
                <p className="mt-3 text-[11px] leading-relaxed text-faint">
                  The live engine starts from the out-of-sample Dixon-Coles goal rates (trained before 2022-23) and adds empirical score-state, red-card and time effects. xG totals are descriptive context from StatsBomb shot events.
                </p>
              </>
            ) : (
              <div className="mt-4 skeleton h-24 w-full" />
            )}
          </section>

          <div className="rounded-xl border border-line/70 bg-ink/35 px-4 py-3.5 text-[11.5px] leading-relaxed text-faint">
            <span className="text-muted">Simulation disclosure:</span> all timestamps, goals, penalties and cards come from historical StatsBomb Ligue 1 2022-23 event data. The clock is accelerated; the market is suspended for one match-minute after critical events. This is not a live sports feed and not betting advice.
          </div>
        </div>
      </div>
    </div>
  );
}
