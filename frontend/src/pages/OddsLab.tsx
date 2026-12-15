import { useEffect, useMemo, useState } from "react";
import { Plus, Trash } from "@phosphor-icons/react";
import { apiPost } from "../api";
import { lineFmt, num, odds as fmtOdds, pct } from "../format";
import { Chip, Eyebrow, PageHeader } from "../components/ui";

function useDebounced<T>(value: T, delay = 180): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return v;
}

function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null;
  return <div className="mt-3 rounded-lg border border-coral/30 bg-coral/[0.06] px-3 py-2 text-[12px] text-coral">{message}</div>;
}

function ResultTile({ label, value, sub, tone = "default" }: { label: string; value: string; sub?: string; tone?: "default" | "lime" | "amber" | "coral" | "sky" }) {
  const color = tone === "lime" ? "text-lime" : tone === "amber" ? "text-amber" : tone === "coral" ? "text-coral" : tone === "sky" ? "text-sky" : "text-chalk";
  return (
    <div className="panel-soft px-3.5 py-3">
      <div className="eyebrow !text-[9.5px]">{label}</div>
      <div className={`tabular mt-1.5 text-[20px] leading-none ${color}`}>{value}</div>
      {sub && <div className="mt-1.5 text-[11px] leading-relaxed text-faint">{sub}</div>}
    </div>
  );
}

function CardHeader({ index, title, sub }: { index: string; title: string; sub: string }) {
  return (
    <div className="mb-5">
      <Eyebrow><span className="text-lime">{index}</span> · {title}</Eyebrow>
      <p className="mt-1.5 text-[12.5px] leading-relaxed text-faint">{sub}</p>
    </div>
  );
}

function OddsConverter() {
  const [format, setFormat] = useState<"decimal" | "fractional" | "american">("decimal");
  const [input, setInput] = useState("2.50");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const debounced = useDebounced(input);

  useEffect(() => {
    let active = true;
    if (!debounced.trim()) { setResult(null); setError(null); return; }
    const payloadOdds = format === "decimal" || format === "american" ? Number(debounced) : debounced.trim();
    if ((format === "decimal" || format === "american") && Number.isNaN(payloadOdds)) {
      setError("Enter a number."); setResult(null); return;
    }
    apiPost<any>("/api/odds/convert", { odds: payloadOdds, format })
      .then((r) => { if (active) { setResult(r); setError(null); } })
      .catch((e) => { if (active) { setError(e.message); setResult(null); } });
    return () => { active = false; };
  }, [debounced, format]);

  const presets = ["1.50", "1.91", "2.50", "3.40"];
  return (
    <section className="panel p-5 lg:p-6">
      <CardHeader index="01" title="Odds converter" sub="Decimal ↔ fractional ↔ American, with raw implied probability. Decimal odds must be greater than 1.00." />
      <div className="grid grid-cols-[1fr_150px] gap-2">
        <div>
          <label className="label" htmlFor="conv-odds">Odds</label>
          <input id="conv-odds" className="field tabular" value={input} onChange={(e) => setInput(e.target.value)} inputMode={format === "fractional" ? "text" : "decimal"} placeholder={format === "fractional" ? "3/2" : format === "american" ? "-200" : "2.50"} />
        </div>
        <div>
          <label className="label" htmlFor="conv-format">Format</label>
          <select id="conv-format" className="field" value={format} onChange={(e) => setFormat(e.target.value as typeof format)}>
            <option value="decimal">Decimal</option>
            <option value="fractional">Fractional</option>
            <option value="american">American</option>
          </select>
        </div>
      </div>
      {format === "decimal" && (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {presets.map((p) => (
            <button key={p} type="button" onClick={() => setInput(p)} className={`rounded-md border px-2 py-1 font-mono text-[10.5px] ${input === p ? "border-lime/50 text-lime" : "border-line text-muted hover:text-chalk"}`}>{p}</button>
          ))}
        </div>
      )}
      <ErrorLine message={error} />
      {result && (
        <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <ResultTile label="Decimal" value={num(result.decimal, 4)} tone="lime" />
          <ResultTile label="Fractional" value={String(result.fractional)} />
          <ResultTile label="American" value={result.american > 0 ? `+${result.american}` : String(result.american)} />
          <ResultTile label="Implied prob." value={pct(result.implied_probability, 2)} sub="includes margin" />
        </div>
      )}
    </section>
  );
}

function MarginRemover() {
  const [prices, setPrices] = useState<string[]>(["2.10", "3.40", "3.60"]);
  const [method, setMethod] = useState<"multiplicative" | "power" | "shin">("multiplicative");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const debounced = useDebounced(prices);
  const debouncedMethod = useDebounced(method);

  useEffect(() => {
    let active = true;
    const nums = debounced.map((p) => Number(p));
    if (debounced.some((p) => !p.trim()) || nums.some((n) => Number.isNaN(n) || n <= 1)) {
      setError("Every price must be decimal odds greater than 1.00."); setResult(null); return;
    }
    apiPost<any>("/api/odds/margin", { odds: nums, method: debouncedMethod })
      .then((r) => { if (active) { setResult(r); setError(null); } })
      .catch((e) => { if (active) { setError(e.message); setResult(null); } });
    return () => { active = false; };
  }, [debounced, debouncedMethod]);

  const colors = ["#c8ff3d", "#ffb454", "#7dd3fc", "#f0a6ca", "#a7f3d0"];

  return (
    <section className="panel p-5 lg:p-6">
      <CardHeader index="02" title="Margin remover" sub="Turn bookmaker prices into fair probabilities. Multiplicative normalises, power solves for an exponent, Shin adjusts for favourite-longshot bias." />
      <div className="space-y-2">
        {prices.map((p, i) => (
          <div key={i} className="flex items-center gap-2">
            <span className="tabular w-14 text-[11px] text-faint">Price {i + 1}</span>
            <input className="field tabular !h-9" value={p} onChange={(e) => setPrices((prev) => prev.map((v, j) => (j === i ? e.target.value : v)))} inputMode="decimal" aria-label={`Price ${i + 1}`} />
            <button type="button" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-line text-faint hover:border-coral/40 hover:text-coral disabled:opacity-30" disabled={prices.length <= 2} onClick={() => setPrices((prev) => prev.filter((_, j) => j !== i))} aria-label={`Remove price ${i + 1}`}>
              <Trash size={14} />
            </button>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <button type="button" className="btn btn-ghost btn-sm" disabled={prices.length >= 5} onClick={() => setPrices((prev) => [...prev, ""])}>
          <Plus size={13} /> Add price
        </button>
        <div className="flex overflow-hidden rounded-lg border border-line">
          {(["multiplicative", "power", "shin"] as const).map((m) => (
            <button key={m} type="button" onClick={() => setMethod(m)} className={`h-8 px-2.5 font-mono text-[10.5px] capitalize transition-colors ${method === m ? "bg-lime text-ink" : "text-muted hover:bg-white/[0.04] hover:text-chalk"}`}>{m}</button>
          ))}
        </div>
      </div>
      <ErrorLine message={error} />
      {result && (
        <div className="mt-5">
          <div className="mb-3 flex flex-wrap gap-2">
            <Chip>Booksum {(result.booksum * 100).toFixed(2)}%</Chip>
            <Chip tone="amber">Margin {(result.margin * 100).toFixed(2)}%</Chip>
            <Chip tone="lime">Fair sum {pct(result.fair_probabilities.reduce((a: number, b: number) => a + b, 0), 2)}</Chip>
          </div>
          <div className="flex h-2.5 overflow-hidden rounded-full bg-ink/80">
            {result.fair_probabilities.map((p: number, i: number) => <div key={i} style={{ width: `${p * 100}%`, background: colors[i % colors.length] }} title={`${(p * 100).toFixed(2)}%`} />)}
          </div>
          <div className="mt-4 overflow-hidden rounded-xl border border-line/70">
            <table className="table-base">
              <thead><tr><th>Price</th><th className="text-right">Implied</th><th className="text-right">Fair prob.</th><th className="text-right">Fair odds</th></tr></thead>
              <tbody>
                {prices.map((p, i) => (
                  <tr key={i}>
                    <td className="tabular text-chalk">{Number(p).toFixed(2)}</td>
                    <td className="tabular text-right text-muted">{pct(result.implied_probabilities[i], 2)}</td>
                    <td className="tabular text-right text-lime">{pct(result.fair_probabilities[i], 2)}</td>
                    <td className="tabular text-right text-chalk">{fmtOdds(result.fair_odds[i], 3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}

function EvKelly() {
  const [probPct, setProbPct] = useState("55");
  const [oddsVal, setOddsVal] = useState("2.00");
  const [stake, setStake] = useState("1");
  const [bankroll, setBankroll] = useState("1000");
  const [kellyPct, setKellyPct] = useState("25");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const debounced = useDebounced({ probPct, oddsVal, stake, bankroll, kellyPct });

  useEffect(() => {
    let active = true;
    const p = Number(debounced.probPct) / 100;
    const o = Number(debounced.oddsVal);
    const s = Number(debounced.stake);
    const b = debounced.bankroll.trim() === "" ? null : Number(debounced.bankroll);
    const k = Number(debounced.kellyPct) / 100;
    if ([p, o, s, k].some((x) => Number.isNaN(x)) || p < 0 || p > 1 || o <= 1 || s <= 0 || k <= 0 || k > 1 || (b !== null && (Number.isNaN(b) || b < 0))) {
      setError("Use probability 0–100%, odds > 1, stake > 0, Kelly 1–100%, bankroll ≥ 0."); setResult(null); return;
    }
    apiPost<any>("/api/odds/ev", { probability: p, odds: o, stake: s, bankroll: b, kelly_fraction: k })
      .then((r) => { if (active) { setResult(r); setError(null); } })
      .catch((e) => { if (active) { setError(e.message); setResult(null); } });
    return () => { active = false; };
  }, [debounced]);

  const fields: { label: string; value: string; set: (v: string) => void; suffix?: string }[] = [
    { label: "Your probability", value: probPct, set: setProbPct, suffix: "%" },
    { label: "Decimal odds", value: oddsVal, set: setOddsVal },
    { label: "Stake", value: stake, set: setStake },
    { label: "Bankroll (optional)", value: bankroll, set: setBankroll },
  ];
  return (
    <section className="panel p-5 lg:p-6">
      <CardHeader index="03" title="Expected value & Kelly" sub="Compare your probability with the price. EV is only as good as the probability you feed it; full Kelly is shown for reference, never as advice." />
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {fields.map((f) => (
          <div key={f.label}>
            <label className="label">{f.label}</label>
            <div className="relative">
              <input className="field tabular !h-9" value={f.value} onChange={(e) => f.set(e.target.value)} inputMode="decimal" aria-label={f.label} />
              {f.suffix && <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 font-mono text-[11px] text-faint">{f.suffix}</span>}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2.5 flex flex-wrap items-center gap-2">
        <label className="label !mb-0" htmlFor="kelly-frac">Kelly fraction</label>
        <select id="kelly-frac" className="field !h-8 !w-24 !py-0 font-mono text-[12px]" value={kellyPct} onChange={(e) => setKellyPct(e.target.value)}>
          <option value="10">10%</option><option value="25">25%</option><option value="50">50%</option><option value="100">100%</option>
        </select>
        <span className="text-[11px] text-faint">of full Kelly, applied to bankroll</span>
      </div>
      <ErrorLine message={error} />
      {result && (
        <>
          <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <ResultTile label="Expected value" value={`${result.expected_value_per_unit >= 0 ? "+" : ""}${num(result.expected_value_per_unit, 4)}`} sub={`per unit staked · ${num(result.expected_value_pct, 2)}%`} tone={result.expected_value_per_unit > 0 ? "lime" : "coral"} />
            <ResultTile label="Fair odds" value={num(result.fair_odds, 3)} sub={`price implies ${pct(result.implied_probability, 2)}`} />
            <ResultTile label="Probability edge" value={`${result.probability_edge >= 0 ? "+" : ""}${(result.probability_edge * 100).toFixed(2)} pts`} sub="your p − implied p" tone={result.probability_edge > 0 ? "lime" : "coral"} />
            <ResultTile label={result.kelly_stake != null ? "Fractional Kelly stake" : "Full Kelly fraction"} value={result.kelly_stake != null ? num(result.kelly_stake, 2) : pct(result.kelly_full_fraction, 2)} sub={result.kelly_stake != null ? `${pct(result.kelly_full_fraction, 2)} full Kelly × ${pct(result.kelly_fraction_setting, 0)}` : "of bankroll"} tone="sky" />
          </div>
          <p className="mt-3 text-[11.5px] leading-relaxed text-faint">Positive EV ({num(result.expected_value, 3)} on a {Number(debounced.stake)} stake) is a statement about your probability, not a guarantee. If the model is miscalibrated, EV is illusory.</p>
        </>
      )}
    </section>
  );
}

function AhSettlement() {
  const [side, setSide] = useState<"home" | "away">("home");
  const [line, setLine] = useState("-0.75");
  const [homeGoals, setHomeGoals] = useState("1");
  const [awayGoals, setAwayGoals] = useState("0");
  const [oddsVal, setOddsVal] = useState("1.90");
  const [stake, setStake] = useState("10");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const debounced = useDebounced({ side, line, homeGoals, awayGoals, oddsVal, stake });

  const lineOptions = useMemo(() => {
    const out: number[] = [];
    for (let x = -3; x <= 3.0001; x += 0.25) out.push(Math.round(x * 100) / 100);
    return out;
  }, []);

  useEffect(() => {
    let active = true;
    const hg = Number(debounced.homeGoals);
    const ag = Number(debounced.awayGoals);
    const o = Number(debounced.oddsVal);
    const s = Number(debounced.stake);
    if (!Number.isInteger(hg) || !Number.isInteger(ag) || hg < 0 || ag < 0 || o <= 1 || s <= 0 || Number.isNaN(o) || Number.isNaN(s)) {
      setError("Goals must be non-negative integers; odds > 1; stake > 0."); setResult(null); return;
    }
    apiPost<any>("/api/odds/settle-ah", { side: debounced.side, line: Number(debounced.line), home_goals: hg, away_goals: ag, odds: o, stake: s })
      .then((r) => { if (active) { setResult(r); setError(null); } })
      .catch((e) => { if (active) { setError(e.message); setResult(null); } });
    return () => { active = false; };
  }, [debounced]);

  const lineNum = Number(line);
  const quarter = Math.abs(lineNum * 2 - Math.round(lineNum * 2)) > 1e-9;
  const resultLabel: Record<string, string> = { win: "Full win", half_win: "Half win", push: "Push · stake returned", half_loss: "Half loss", loss: "Full loss" };
  const resultTone: Record<string, "lime" | "amber" | "coral" | "sky" | "default"> = { win: "lime", half_win: "lime", push: "sky", half_loss: "amber", loss: "coral" };

  return (
    <section className="panel p-5 lg:p-6">
      <CardHeader index="04" title="Asian Handicap settlement" sub="The line is applied to the home team. Quarter lines split the stake across the two nearest half/whole lines, producing half-win, push or half-loss outcomes." />
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div>
          <label className="label">Side</label>
          <select className="field !h-9" value={side} onChange={(e) => setSide(e.target.value as "home" | "away")}>
            <option value="home">Home</option><option value="away">Away</option>
          </select>
        </div>
        <div>
          <label className="label">Home line</label>
          <select className="field tabular !h-9" value={line} onChange={(e) => setLine(e.target.value)}>
            {lineOptions.map((l) => <option key={l} value={String(l)}>{lineFmt(l)}</option>)}
          </select>
        </div>
        <div>
          <label className="label">Home goals</label>
          <input className="field tabular !h-9" value={homeGoals} onChange={(e) => setHomeGoals(e.target.value)} inputMode="numeric" />
        </div>
        <div>
          <label className="label">Away goals</label>
          <input className="field tabular !h-9" value={awayGoals} onChange={(e) => setAwayGoals(e.target.value)} inputMode="numeric" />
        </div>
        <div>
          <label className="label">Decimal odds</label>
          <input className="field tabular !h-9" value={oddsVal} onChange={(e) => setOddsVal(e.target.value)} inputMode="decimal" />
        </div>
        <div>
          <label className="label">Stake</label>
          <input className="field tabular !h-9" value={stake} onChange={(e) => setStake(e.target.value)} inputMode="decimal" />
        </div>
        <div className="col-span-2 flex items-end">
          <div className="rounded-lg border border-line/70 bg-ink/40 px-3 py-2 text-[11px] leading-relaxed text-faint">
            {quarter ? `Quarter line ${lineFmt(lineNum)} splits the home stake into ${lineFmt(lineNum - 0.25)} and ${lineFmt(lineNum + 0.25)}.` : `Whole/half line ${lineFmt(lineNum)}: win, push or lose.`}
          </div>
        </div>
      </div>
      <ErrorLine message={error} />
      {result && (
        <>
          <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <ResultTile label="Settlement" value={resultLabel[result.result] ?? result.result} sub={`${side === "home" ? "Home" : "Away"} ${lineFmt(lineNum)} · ${result.score.home}–${result.score.away}`} tone={resultTone[result.result] ?? "default"} />
            <ResultTile label="Profit" value={`${result.profit >= 0 ? "+" : ""}${num(result.profit, 2)}`} sub={`stake ${num(result.stake, 2)}`} tone={result.profit > 0 ? "lime" : result.profit < 0 ? "coral" : "sky"} />
            <ResultTile label="Returned" value={num(result.returned, 2)} sub="profit + stake" />
            <ResultTile label="ROI on stake" value={`${result.roi_pct >= 0 ? "+" : ""}${num(result.roi_pct, 2)}%`} sub="profit ÷ stake" tone={result.roi_pct > 0 ? "lime" : result.roi_pct < 0 ? "coral" : "sky"} />
          </div>
          <div className="mt-3 rounded-lg border border-line/70 bg-ink/35 px-3.5 py-2.5 text-[11.5px] leading-relaxed text-muted">
            {result.result === "half_win" && "Half the stake won and half pushed: profit is half of (odds − 1) × stake."}
            {result.result === "half_loss" && "Half the stake lost and half pushed: loss is half the stake."}
            {result.result === "push" && "The line landed exactly on the result: the full stake is returned."}
            {result.result === "win" && "The selected side covered the line: profit is (odds − 1) × stake."}
            {result.result === "loss" && "The selected side did not cover the line: the full stake is lost."}
          </div>
        </>
      )}
    </section>
  );
}

export default function OddsLab() {
  return (
    <div>
      <PageHeader
        index="04"
        eyebrow="Market maths · live calculators"
        title="Odds Lab"
        lede="Four tools from the quant toolkit: odds conversion, margin removal, expected value with Kelly sizing, and settlement-aware Asian Handicap maths including quarter lines. Everything runs against the live API."
      >
        <Chip tone="lime">4 calculators</Chip>
        <Chip>Same functions as the backend</Chip>
      </PageHeader>
      <div className="grid gap-5 xl:grid-cols-2">
        <OddsConverter />
        <MarginRemover />
        <EvKelly />
        <AhSettlement />
      </div>
      <p className="mt-5 text-[11.5px] leading-relaxed text-faint">
        Research and education only. Probabilities, EV and Kelly figures depend entirely on inputs you supply; the calculator does not recommend wagers.
      </p>
    </div>
  );
}
