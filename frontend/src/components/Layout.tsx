import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  ArrowSquareOut,
  BookOpen,
  Broadcast,
  Calculator,
  ChartLineUp,
  House,
  List,
  SoccerBall,
  Stack,
  X,
} from "@phosphor-icons/react";

const NAV = [
  { to: "/", label: "Overview", icon: House, end: true, num: "00" },
  { to: "/matches", label: "Match Lab", icon: SoccerBall, end: false, num: "01" },
  { to: "/live", label: "Live Replay", icon: Broadcast, end: false, num: "02" },
  { to: "/backtest", label: "Backtest", icon: ChartLineUp, end: false, num: "03" },
  { to: "/lab", label: "Odds Lab", icon: Calculator, end: false, num: "04" },
  { to: "/model", label: "Model & Ops", icon: Stack, end: false, num: "05" },
];

export function Brand() {
  return (
    <NavLink to="/" className="group flex items-center gap-3" aria-label="LineProof home">
      <span className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-lime text-[13px] font-bold tracking-tight text-ink shadow-[0_0_28px_-6px_rgba(200,255,61,0.55)]">
        LP
      </span>
      <span className="leading-none">
        <span className="block text-[17px] font-semibold tracking-[-0.03em] text-chalk">LineProof</span>
        <span className="mt-1 block font-mono text-[9px] uppercase tracking-[0.18em] text-faint">Football pricing lab</span>
      </span>
    </NavLink>
  );
}

function SideNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-1" aria-label="Primary">
      {NAV.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              `group relative flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-[13.5px] transition-colors ${
                isActive ? "bg-lime/[0.09] text-chalk" : "text-muted hover:bg-white/[0.03] hover:text-chalk"
              }`
            }
          >
            {({ isActive }) => (
              <>
                <span className={`absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-full bg-lime transition-opacity ${isActive ? "opacity-100" : "opacity-0"}`} />
                <Icon size={17} weight={isActive ? "fill" : "regular"} className={isActive ? "text-lime" : "text-faint group-hover:text-muted"} />
                <span className="flex-1">{item.label}</span>
                <span className={`font-mono text-[10px] ${isActive ? "text-lime/80" : "text-faint"}`}>{item.num}</span>
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );
}

function Footer() {
  return (
    <footer className="mt-auto border-t border-line/70 px-5 py-6 sm:px-8 lg:px-10">
      <div className="mx-auto flex max-w-[1440px] flex-col gap-4 text-[12px] leading-relaxed text-faint lg:flex-row lg:items-start lg:justify-between">
        <div className="max-w-2xl">
          <span className="font-medium text-muted">LineProof</span> is a research and portfolio project. It is not betting advice, accepts no
          wagers, and makes no claim of profitable betting. Odds and results via football-data.co.uk (GitHub mirror); event replays via
          StatsBomb Open Data. Model outputs are historical and out-of-sample unless stated otherwise.
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <a href="/docs" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-chalk">
            <BookOpen size={14} /> API docs <ArrowSquareOut size={11} />
          </a>
          <a href="https://github.com/Irfandroid/lineproof" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-chalk">
            GitHub <ArrowSquareOut size={11} />
          </a>
          <a href="https://www.football-data.co.uk/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-chalk">
            football-data.co.uk <ArrowSquareOut size={11} />
          </a>
          <a href="https://github.com/statsbomb/open-data" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 hover:text-chalk">
            StatsBomb open data <ArrowSquareOut size={11} />
          </a>
        </div>
      </div>
    </footer>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setOpen(false);
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [location.pathname]);

  return (
    <div className="min-h-screen lg:flex">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[236px] flex-col border-r border-line/80 bg-ink/80 px-5 py-6 backdrop-blur-xl lg:flex">
        <Brand />
        <div className="mt-9 flex-1">
          <div className="eyebrow mb-3 px-3">Workspace</div>
          <SideNav />
        </div>
        <div className="space-y-3">
          <div className="panel-soft p-3.5">
            <div className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-lime live-dot" />
              <span className="eyebrow !text-chalk">Research preview</span>
            </div>
            <p className="mt-2 text-[11.5px] leading-relaxed text-muted">
              Three walk-forward seasons, 5,330 out-of-sample matches. Negative results included.
            </p>
          </div>
          <div className="flex items-center justify-between px-1">
            <a href="/docs" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-mono text-[11px] text-muted hover:text-lime">
              <BookOpen size={13} /> /docs
            </a>
            <span className="font-mono text-[10px] text-faint">v0.1.0</span>
          </div>
        </div>
      </aside>

      <div className="flex min-h-screen min-w-0 flex-1 flex-col lg:pl-[236px]">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-line/70 bg-ink/85 px-4 py-3 backdrop-blur-xl lg:hidden">
          <Brand />
          <button
            type="button"
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-line text-chalk"
            onClick={() => setOpen((v) => !v)}
            aria-label={open ? "Close navigation" : "Open navigation"}
            aria-expanded={open}
          >
            {open ? <X size={18} /> : <List size={18} />}
          </button>
        </header>

        {open && (
          <div className="border-b border-line/70 bg-ink/95 px-4 py-4 backdrop-blur-xl lg:hidden">
            <SideNav onNavigate={() => setOpen(false)} />
            <div className="mt-4 border-t border-line/60 pt-3">
              <a href="/docs" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 font-mono text-[11px] text-muted">
                <BookOpen size={13} /> API docs /docs
              </a>
            </div>
          </div>
        )}

        <main className="mx-auto w-full min-w-0 max-w-[1440px] flex-1 px-5 py-7 sm:px-8 lg:px-10 lg:py-10">
          <Outlet />
        </main>
        <Footer />
      </div>
    </div>
  );
}
