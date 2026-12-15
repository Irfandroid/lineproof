import type { ReactNode } from "react";
import { WarningCircle, ArrowClockwise } from "@phosphor-icons/react";

export function Eyebrow({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`eyebrow ${className}`}>{children}</div>;
}

export function PageHeader({
  index,
  eyebrow,
  title,
  lede,
  children,
}: {
  index?: string;
  eyebrow?: string;
  title: string;
  lede?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="mb-8 md:mb-10 fade-in">
      <Eyebrow className="flex items-center gap-2">
        {index && <span className="text-lime">{index}</span>}
        {index && <span className="text-faint">/</span>}
        <span>{eyebrow ?? "LineProof"}</span>
      </Eyebrow>
      <div className="mt-3 flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-3xl">
          <h1 className="display text-[34px] sm:text-[44px] lg:text-[52px]">{title}</h1>
          {lede && <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-muted">{lede}</p>}
        </div>
        {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
      </div>
    </header>
  );
}

export function SectionTitle({
  index,
  title,
  sub,
  right,
}: {
  index?: string;
  title: string;
  sub?: ReactNode;
  right?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <Eyebrow>
          {index && <span className="text-lime">{index} · </span>}
          {title}
        </Eyebrow>
        {sub && <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function Chip({
  children,
  tone = "default",
  className = "",
}: {
  children: ReactNode;
  tone?: "default" | "lime" | "amber" | "coral" | "sky";
  className?: string;
}) {
  const toneClass = tone === "default" ? "" : `chip-${tone}`;
  return <span className={`chip ${toneClass} ${className}`}>{children}</span>;
}

export function Loading({ label = "Loading data" }: { label?: string }) {
  return (
    <div className="panel flex items-center gap-3 p-5 text-sm text-muted">
      <span className="h-2 w-2 rounded-full bg-lime live-dot" />
      {label}…
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="panel flex flex-wrap items-center justify-between gap-4 border-coral/30 p-5">
      <div className="flex items-start gap-3">
        <WarningCircle size={20} className="mt-0.5 shrink-0 text-coral" />
        <div>
          <div className="text-sm font-medium text-chalk">Could not load this view</div>
          <div className="mt-1 max-w-2xl break-words text-sm text-muted">{message}</div>
        </div>
      </div>
      {onRetry && (
        <button className="btn btn-ghost btn-sm" onClick={onRetry}>
          <ArrowClockwise size={15} /> Retry
        </button>
      )}
    </div>
  );
}

export function ProbBar({
  home,
  draw,
  away,
  height = 10,
  showLegend = true,
}: {
  home: number;
  draw: number;
  away: number;
  height?: number;
  showLegend?: boolean;
}) {
  const total = home + draw + away || 1;
  const segs = [
    { label: "Home", value: home, color: "#c8ff3d" },
    { label: "Draw", value: draw, color: "#ffb454" },
    { label: "Away", value: away, color: "#7dd3fc" },
  ];
  return (
    <div>
      <div className="flex w-full overflow-hidden rounded-full bg-ink/80" style={{ height }} role="img" aria-label={`Home ${(home * 100).toFixed(1)} percent, draw ${(draw * 100).toFixed(1)} percent, away ${(away * 100).toFixed(1)} percent`}>
        {segs.map((s) => (
          <div
            key={s.label}
            title={`${s.label} ${(s.value * 100).toFixed(1)}%`}
            style={{ width: `${(s.value / total) * 100}%`, background: s.color }}
          />
        ))}
      </div>
      {showLegend && (
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
          {segs.map((s) => (
            <span key={s.label} className="inline-flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: s.color }} />
              {s.label} <span className="tabular text-chalk">{(s.value * 100).toFixed(1)}%</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function TwoWayBar({ left, right, leftColor = "#c8ff3d", rightColor = "#7dd3fc" }: { left: number; right: number; leftColor?: string; rightColor?: string }) {
  const total = left + right || 1;
  return (
    <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-ink/80">
      <div style={{ width: `${(left / total) * 100}%`, background: leftColor }} title={`${(left * 100).toFixed(1)}%`} />
      <div style={{ width: `${(right / total) * 100}%`, background: rightColor }} title={`${(right * 100).toFixed(1)}%`} />
    </div>
  );
}

export function StatBlock({ label, value, sub, tone = "default" }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "default" | "lime" | "amber" | "coral" | "sky" }) {
  const valueClass = tone === "lime" ? "text-lime" : tone === "amber" ? "text-amber" : tone === "coral" ? "text-coral" : tone === "sky" ? "text-sky" : "text-chalk";
  return (
    <div>
      <div className="eyebrow">{label}</div>
      <div className={`tabular mt-1.5 text-[22px] leading-none ${valueClass}`}>{value}</div>
      {sub && <div className="mt-2 text-xs leading-relaxed text-muted">{sub}</div>}
    </div>
  );
}

export function KeyValue({ k, v, mono = true }: { k: string; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line/60 py-2.5 last:border-b-0">
      <span className="text-[13px] text-muted">{k}</span>
      <span className={`${mono ? "tabular" : ""} text-right text-[13px] text-chalk`}>{v}</span>
    </div>
  );
}

export function Progress({ value, color = "#c8ff3d" }: { value: number; color?: string }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ink/80">
      <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%`, background: color }} />
    </div>
  );
}
