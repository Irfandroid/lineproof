import { useId } from "react";

export interface Bin {
  lo: number;
  hi: number;
  count: number;
  mean_pred: number;
  frac_pos: number;
}

export interface Series {
  label: string;
  color: string;
  bins: Bin[];
}

export function ReliabilityChart({ series, caption }: { series: Series[]; caption?: string }) {
  const w = 320;
  const h = 250;
  const pad = { l: 36, r: 14, t: 14, b: 34 };
  const iw = w - pad.l - pad.r;
  const ih = h - pad.t - pad.b;
  const x = (v: number) => pad.l + v * iw;
  const y = (v: number) => pad.t + (1 - v) * ih;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  return (
    <div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-auto w-full" role="img" aria-label="Reliability diagram">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={pad.t} y2={pad.t + ih} stroke="rgba(214,255,181,0.08)" strokeWidth="1" />
            <line x1={pad.l} x2={pad.l + iw} y1={y(t)} y2={y(t)} stroke="rgba(214,255,181,0.08)" strokeWidth="1" />
            <text x={x(t)} y={h - 13} textAnchor="middle" fontSize="9.5" fill="#80958a" fontFamily="Geist Mono, monospace">{(t * 100).toFixed(0)}%</text>
            <text x={pad.l - 7} y={y(t) + 3} textAnchor="end" fontSize="9.5" fill="#80958a" fontFamily="Geist Mono, monospace">{(t * 100).toFixed(0)}%</text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="rgba(240,243,230,0.35)" strokeWidth="1.2" strokeDasharray="4 4" />
        {series.map((s) => {
          const pts = s.bins.filter((b) => b.count > 0).sort((a, b) => a.mean_pred - b.mean_pred);
          if (pts.length === 0) return null;
          const d = pts.map((b, i) => `${i === 0 ? "M" : "L"}${x(b.mean_pred).toFixed(1)},${y(b.frac_pos).toFixed(1)}`).join(" ");
          return (
            <g key={s.label}>
              <path d={d} fill="none" stroke={s.color} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" />
              {pts.map((b, i) => (
                <circle key={i} cx={x(b.mean_pred)} cy={y(b.frac_pos)} r={Math.max(2.2, Math.min(6, Math.sqrt(b.count) / 10))} fill={s.color} stroke="#08150f" strokeWidth="1">
                  <title>{`${s.label}: predicted ${(b.mean_pred * 100).toFixed(1)}% vs observed ${(b.frac_pos * 100).toFixed(1)}% (n=${b.count})`}</title>
                </circle>
              ))}
            </g>
          );
        })}
        <text x={pad.l + iw / 2} y={h - 1} textAnchor="middle" fontSize="8.5" fill="#607469" fontFamily="Geist Mono, monospace">PREDICTED PROBABILITY</text>
        <text x={10} y={pad.t + ih / 2} textAnchor="middle" fontSize="8.5" fill="#607469" fontFamily="Geist Mono, monospace" transform={`rotate(-90 10 ${pad.t + ih / 2})`}>OBSERVED FREQUENCY</text>
      </svg>
      {caption && <div className="mt-1 text-[11px] leading-relaxed text-faint">{caption}</div>}
    </div>
  );
}

export function ScorelineHeatmap({ matrix, homeTeam, awayTeam }: { matrix: number[][]; homeTeam: string; awayTeam: string }) {
  const max = Math.max(...matrix.flat(), 0.0001);
  return (
    <div>
      <div className="overflow-x-auto">
        <div className="inline-grid min-w-[300px]" style={{ gridTemplateColumns: "34px repeat(6, minmax(34px, 1fr))" }}>
          <div className="flex items-end justify-center pb-1 text-[9px] text-faint">H\A</div>
          {[0, 1, 2, 3, 4, 5].map((a) => (
            <div key={`c${a}`} className="pb-1 text-center text-[10px] tabular text-faint">{a}</div>
          ))}
          {matrix.map((row, h) => (
            <div key={`r${h}`} className="contents">
              <div className="flex items-center justify-center pr-1 text-[10px] tabular text-faint">{h}</div>
              {row.map((p, a) => {
                const t = Math.min(1, p / max);
                const alpha = 0.06 + t * 0.72;
                const textColor = t > 0.55 ? "#06110d" : "#dbe6d8";
                return (
                  <div
                    key={`${h}-${a}`}
                    className="m-[1.5px] flex aspect-square items-center justify-center rounded-[5px] text-[10px] tabular transition-colors"
                    style={{ background: `rgba(200, 255, 61, ${alpha})`, color: textColor }}
                    title={`${homeTeam} ${h}–${a} ${awayTeam}: ${(p * 100).toFixed(2)}%`}
                  >
                    {p >= 0.025 ? `${(p * 100).toFixed(1)}` : ""}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between text-[10.5px] text-faint">
        <span>Rows: {homeTeam} goals · Columns: {awayTeam} goals · %</span>
        <span className="inline-flex items-center gap-1.5">
          low <span className="inline-block h-2 w-12 rounded-full" style={{ background: "linear-gradient(90deg, rgba(200,255,61,.08), rgba(200,255,61,.8))" }} /> high
        </span>
      </div>
    </div>
  );
}

export interface LivePoint {
  minute: number;
  home: number;
  draw: number;
  away: number;
  over25: number;
}

export function LiveProbChart({ history, markers = [] }: { history: LivePoint[]; markers?: { minute: number; label: string }[] }) {
  const gradId = useId().replace(/:/g, "");
  const w = 760;
  const h = 270;
  const pad = { l: 40, r: 16, t: 18, b: 34 };
  const iw = w - pad.l - pad.r;
  const ih = h - pad.t - pad.b;
  const x = (m: number) => pad.l + Math.min(90, Math.max(0, m)) / 90 * iw;
  const y = (v: number) => pad.t + (1 - v) * ih;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const lines = [
    { key: "home" as const, color: "#c8ff3d", label: "Home" },
    { key: "draw" as const, color: "#ffb454", label: "Draw" },
    { key: "away" as const, color: "#7dd3fc", label: "Away" },
    { key: "over25" as const, color: "rgba(240,243,230,0.45)", label: "Over 2.5" },
  ];
  const pathFor = (key: keyof LivePoint) => {
    if (history.length === 0) return "";
    return history.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.minute).toFixed(1)},${y(p[key]).toFixed(1)}`).join(" ");
  };
  const areaFor = () => {
    if (history.length === 0) return "";
    const top = history.map((p, i) => `${i === 0 ? "M" : "L"}${x(p.minute).toFixed(1)},${y(p.home).toFixed(1)}`).join(" ");
    return `${top} L${x(history[history.length - 1].minute).toFixed(1)},${y(0).toFixed(1)} L${x(history[0].minute).toFixed(1)},${y(0).toFixed(1)} Z`;
  };
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted">
        {lines.map((l) => (
          <span key={l.key} className="inline-flex items-center gap-1.5">
            <span className={`inline-block h-[2px] w-4 ${l.key === "over25" ? "border-t border-dashed border-chalk/50" : ""}`} style={l.key === "over25" ? undefined : { background: l.color }} />
            {l.label}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-auto w-full" role="img" aria-label="Live probability chart">
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#c8ff3d" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#c8ff3d" stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={pad.l + iw} y1={y(t)} y2={y(t)} stroke="rgba(214,255,181,0.08)" strokeWidth="1" />
            <text x={pad.l - 8} y={y(t) + 3} textAnchor="end" fontSize="9.5" fill="#80958a" fontFamily="Geist Mono, monospace">{(t * 100).toFixed(0)}%</text>
          </g>
        ))}
        {[0, 15, 30, 45, 60, 75, 90].map((m) => (
          <g key={m}>
            <line x1={x(m)} x2={x(m)} y1={pad.t} y2={pad.t + ih} stroke="rgba(214,255,181,0.055)" strokeWidth="1" />
            <text x={x(m)} y={h - 13} textAnchor="middle" fontSize="9.5" fill="#80958a" fontFamily="Geist Mono, monospace">{m}&apos;</text>
          </g>
        ))}
        <line x1={x(45)} x2={x(45)} y1={pad.t} y2={pad.t + ih} stroke="rgba(240,243,230,0.2)" strokeDasharray="3 4" />
        {markers.map((mk, i) => (
          <g key={i}>
            <line x1={x(mk.minute)} x2={x(mk.minute)} y1={pad.t} y2={pad.t + ih} stroke="rgba(255,180,84,0.35)" strokeWidth="1" />
            <circle cx={x(mk.minute)} cy={pad.t} r="2.6" fill="#ffb454" />
          </g>
        ))}
        {history.length > 0 && <path d={areaFor()} fill={`url(#${gradId})`} />}
        {lines.map((l) => (
          <path
            key={l.key}
            d={pathFor(l.key)}
            fill="none"
            stroke={l.color}
            strokeWidth={l.key === "over25" ? 1.2 : 2.1}
            strokeDasharray={l.key === "over25" ? "4 4" : undefined}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        ))}
        {history.length > 0 && (["home", "draw", "away"] as const).map((k) => {
          const last = history[history.length - 1];
          const color = lines.find((l) => l.key === k)!.color;
          return <circle key={k} cx={x(last.minute)} cy={y(last[k])} r="3.2" fill={color} stroke="#06110d" strokeWidth="1.2" />;
        })}
      </svg>
    </div>
  );
}

export function MiniBars({ values, max }: { values: { label: string; value: number; color?: string }[]; max?: number }) {
  const m = max ?? Math.max(...values.map((v) => Math.abs(v.value)), 0.0001);
  return (
    <div className="space-y-2.5">
      {values.map((v) => (
        <div key={v.label}>
          <div className="mb-1 flex items-center justify-between text-[12px]">
            <span className="text-muted">{v.label}</span>
            <span className="tabular text-chalk">{(v.value * 100).toFixed(1)}%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-ink/80">
            <div className="h-full rounded-full" style={{ width: `${Math.max(0, Math.min(1, Math.abs(v.value) / m)) * 100}%`, background: v.color ?? "#c8ff3d" }} />
          </div>
        </div>
      ))}
    </div>
  );
}
