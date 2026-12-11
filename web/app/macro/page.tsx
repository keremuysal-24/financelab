"use client";

import { AXIS, LABEL } from "@/lib/chart";
import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import HousePrices from "./HousePrices";
import { SECTIONS } from "@/lib/sections";
import { FormEvent, useCallback, useEffect, useState, ViewTransition } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Tagged = { value: string | null; display: string | null; provenance: string; missing_reason: string | null; source?: string | null };
type RealRate = { as_of: string; policy_rate: Tagged; expected_inflation: Tagged; real_rate: Tagged };
type Curve = { curve_date: string; points: { maturity: string; spot: Tagged }[]; slope_10y_2y: Tagged };
type Curves = { latest: Curve; year_earlier: Curve | null };
type Spreads = { source: string; months: { day: string; slope_10y_2y: Tagged }[] };
type Comparison = { indicator: string; frequency: string; source: string; period: string | null; nl: Tagged; euro_area: Tagged; gap: Tagged;
  history: { period: string; nl: string; euro_area: string }[] };
type Rate = { value: string; display: string };
type RealLong = { month: string; deflator: string; nl_nominal: Tagged; euro_area_nominal: Tagged; expected_inflation: Tagged; nl_real: Tagged;
  euro_area_real: Tagged; breakeven: { day: string; maturity: string; nominal: Tagged; real: Tagged; breakeven: Tagged } | null;
  history: { month: string; expected_inflation: Rate; nl_real: Rate | null; euro_area_real: Rate | null }[] };
type Taylor = { month: string; measure: string; inflation: Tagged; inflation_target: Tagged; neutral_rate: Tagged; neutral_rate_high: Tagged;
  output_gap: Tagged; rule_rate: Tagged; rule_rate_high: Tagged;
  actual_rate: Tagged; actual_minus_rule: Tagged; sensitivity: { neutral_rate: Rate; cells: { output_gap: Rate; rule: Rate }[] }[];
  history: { month: string; rule: Rate; rule_high: Rate; actual: Rate | null }[] };
type DebtYear = { year: number; debt_ratio: Rate; interest_rate: Rate; growth: Rate; r_minus_g: Rate; primary_balance: Rate; change: Rate; snowball: Rate; stock_flow: Rate };
type Debt = { geo: string; name: string; latest_year: number; debt_ratio: Tagged; interest_rate: Tagged; growth: Tagged; primary_balance: Tagged;
  stabilising_balance: Tagged; path: { year: number; debt_ratio: Rate }[]; history: DebtYear[]; sources: string };
type Stats = { count: number; mean_error: Rate; mean_absolute_error: Rate; rmse: Rate };
type TaggedStats = { value: Stats | null; missing_reason: string | null };
type Track = { variable: string; horizon: number; stats_first: TaggedStats; stats_latest: TaggedStats; naive_stats: TaggedStats; theil_u: Tagged;
  rows: { year: number; forecast: Tagged; outcome_first: Tagged; outcome_latest: Tagged; error_first: Tagged; error_latest: Tagged; naive: Tagged; naive_error: Tagged }[] };
type Month = { month: string; cpi: Tagged; published: Tagged; ours: Tagged; agrees: boolean | null };
type Inflation = { source: string; unit: string; loaded_at: string; months: Month[] };

const HERO = SECTIONS.find((s) => s.slug === "macro")!.hero!;

// "2026-10" -> "Oct 2026"
const monthName = (ym: string) =>
  new Date(`${ym}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });

export default function MacroPage() {
  const [data, setData] = useState<Inflation | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/inflation")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setData(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load inflation data.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const latest = data?.months[0];
  const latestWithIndex = data?.months.find((m) => m.cpi.value !== null);

  return (
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
      {/* Photo: cleo beater on Pexels (pexels.com/photo/33488092), free under the Pexels licence */}
      <ToolHero src={HERO} title="macro" kind="Inflation and rates" tag="CBS · ECB · Eurostat · CPB" />

      <main className="tool-body">
        <section className="tool-intro">
          <div>
            <p className="tool-label">What it answers:</p>
            <p className="tool-summary">
              How fast are prices rising in the Netherlands? The consumer price index (CPI) tracks the cost of a fixed
              basket of goods and services an average Dutch household buys. Inflation is how much that index changed
              over the last twelve months. Below, CBS&apos;s published rate sits next to the rate recomputed here from
              the index, so you can see the two agree, the way an analyst checks a model against reported figures.
            </p>
            <p className="tool-summary"><Link href="/macro/memo">One-page memo of the key figures →</Link> (prints on one A4 page)</p>
          </div>
          <div>
            <p className="tool-label">Inputs:</p>
            <p className="tool-list">CPI index (2025=100)<br />CBS inflation rate<br />Source: CBS StatLine</p>
          </div>
          <div>
            <p className="tool-label">Output:</p>
            <p className="tool-list">Year-on-year inflation<br />Reconciliation check</p>
          </div>
        </section>

        <section className="tool-calc" aria-labelledby="latest-title">
          <p className="tool-label" id="latest-title">Latest:</p>
          {error && <p className="tool-error" role="alert">{error}</p>}
          {!data && !error && <p className="tool-hint">Loading…</p>}
          {latest && latestWithIndex && (
            <div className="tool-results" aria-live="polite">
              <Figure label={`Inflation, ${monthName(latest.month)} (CBS)`} formula="published year-on-year change" t={latest.published} />
              <Figure label={`Recomputed, ${monthName(latestWithIndex.month)}`} formula="P_t / P_(t−12) − 1" t={latestWithIndex.ours} />
              <Figure label={`CPI, ${monthName(latestWithIndex.month)}`} formula={`index, ${data.unit}`} t={latestWithIndex.cpi} />
            </div>
          )}
        </section>

        {data && (
          <section className="tool-calc" aria-labelledby="table-title">
            <p className="tool-label" id="table-title">Last {data.months.length} months:</p>
            <p className="tool-hint">
              CBS works from the unrounded index and publishes to 0.1 point; the index here has 2 decimals, so a gap of
              up to 0.1 point is rounding, not an error. A month with a rate but no index is a CBS flash estimate.
            </p>
            <table className="tool-table">
              <thead>
                <tr><th scope="col">Month</th><th scope="col">CPI</th><th scope="col">CBS</th><th scope="col">Recomputed</th><th scope="col">Check</th></tr>
              </thead>
              <tbody>
                {data.months.map((m) => (
                  <tr key={m.month}>
                    <th scope="row">{monthName(m.month)}</th>
                    <td>{m.cpi.display ?? "–"}</td>
                    <td>{m.published.display}</td>
                    <td>{m.ours.display ?? "–"}</td>
                    <td>{m.agrees === null ? "no index yet" : m.agrees ? "agrees" : "differs"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="tool-meta">
              Source: {data.source}, credit: CBS · loaded {new Date(data.loaded_at).toLocaleDateString("en-GB")} ·
              refresh with python -m financelab.ingestion.cbs
            </p>
          </section>
        )}

        <HousePrices />
        <NlVsEuroArea />
        <RealPolicyRate />
        <RealLongRates />
        <TaylorRule />
        <DebtDynamics />
        <CpbForecasts />
        <YieldCurve />
        <TermSpread />

        <p className="tool-foot"><Link href="/">All tools</Link></p>
      </main>
    </div>
    </ViewTransition>
  );
}

function Figure({ label, formula, t }: { label: string; formula: string; t: Tagged }) {
  return (
    <div>
      <p className="tool-label">{label}</p>
      {t.display === null ? (
        <p className="tool-missing">Not available: {t.missing_reason}</p>
      ) : (
        <p className="tool-figure">{t.display}</p>
      )}
      <p className="tool-meta">{formula} · {t.provenance.toLowerCase()}</p>
    </div>
  );
}

// The ECB deposit rate deflated by the inflation forecasters expect: is policy tight or loose in real terms?
function RealPolicyRate() {
  const [r, setR] = useState<RealRate | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/real-policy-rate")
      .then(async (res) => (res.ok ? setR(await res.json()) : setError("Could not load the ECB rates.")))
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  return (
    <section className="tool-calc" aria-labelledby="real-rate-title">
      <p className="tool-label" id="real-rate-title">Real ECB policy rate:</p>
      <p className="tool-hint">
        The deposit facility rate is what banks earn overnight at the ECB, and it steers euro money-market rates.
        Subtracting the inflation professional forecasters expect for next year shows whether policy is tight or loose
        in real terms.
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!r && !error && <p className="tool-hint">Loading…</p>}
      {r && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="Deposit facility rate" formula="ECB policy rate in force" t={r.policy_rate} />
            <Figure label="Expected inflation" formula="SPF, euro area HICP next year" t={r.expected_inflation} />
            <Figure label="Real policy rate" formula="(1 + i) / (1 + πᵉ) − 1" t={r.real_rate} />
          </div>
          <p className="tool-meta">
            As of {r.as_of} · {[r.policy_rate.source, r.expected_inflation.source].filter(Boolean).join(" · ")} ·
            refresh with python -m financelab.ingestion.ecb
          </p>
        </>
      )}
    </section>
  );
}

// Dutch and euro area 10-year yields deflated by long-term expected inflation (a labelled proxy). Every figure comes
// from the API; Number() only places points on the chart.
function RealLongRates() {
  const [r, setR] = useState<RealLong | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deflator, setDeflator] = useState("market");

  useEffect(() => {
    fetch(`/api/macro/real-long-rates?deflator=${deflator}`)
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) { setR(body); setError(null); }
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the 10-year yields.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, [deflator]);

  const h = r?.history ?? [];
  const vals = h.flatMap((p) => [p.nl_real, p.euro_area_real].flatMap((v) => (v ? [Number(v.value) * 100] : [])));
  const lo = Math.floor(Math.min(0, ...vals)), hi = Math.ceil(Math.max(...vals, 1));
  const x = (i: number) => TP.left + (i / Math.max(1, h.length - 1)) * (TW - TP.left - TP.right);
  const y = (v: number) => TP.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (TH - TP.top - TP.bottom);
  const line = (k: "nl_real" | "euro_area_real") =>
    h.flatMap((p, i) => (p[k] ? [`${x(i)},${y(Number(p[k]!.value))}`] : [])).join(" ");
  const last = h[h.length - 1];

  return (
    <section className="tool-calc" aria-labelledby="real-long-title">
      <p className="tool-label" id="real-long-title">Real 10-year yield, Netherlands vs euro area:</p>
      <p className="tool-hint">
        The 10-year government bond yield minus the inflation expected over its life: the real cost of long-term
        borrowing and the real return on safe long-term saving. Expected inflation comes from the market (breakeven
        inflation priced in German inflation-linked bonds) or from a survey (the ECB forecasters&apos; longer-term
        expectation). Both are euro area measures and the same for both lines.
      </p>
      <form className="tool-form" onSubmit={(e) => e.preventDefault()}>
        <label className="tool-field">
          Expected inflation from
          <select value={deflator} onChange={(e) => setDeflator(e.target.value)}>
            <option value="market">Market: breakeven from inflation-linked Bunds</option>
            <option value="survey">Survey: ECB SPF, longer term</option>
          </select>
        </label>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!r && !error && <p className="tool-hint">Loading…</p>}
      {r && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="NL 10y, real" formula={`nominal ${r.nl_nominal.display}`} t={r.nl_real} />
            <Figure label="Euro area 10y, real" formula={`nominal ${r.euro_area_nominal.display}`} t={r.euro_area_real} />
            <Figure label={r.deflator === "market" ? "Breakeven inflation" : "Expected inflation (survey)"}
                    formula={r.breakeven ? `(1 + ${r.breakeven.nominal.display}) / (1 + ${r.breakeven.real.display}) − 1` : "SPF longer term, euro area"}
                    t={r.expected_inflation} />
          </div>
          <p className="tool-meta">
            {monthName(r.month.slice(0, 7))} · real = (1 + i) / (1 + πᵉ) − 1 · {r.nl_nominal.source} · {r.euro_area_nominal.source}
            · {r.expected_inflation.source}
            {r.breakeven && <> · nominal: {r.breakeven.nominal.source} · real: {r.breakeven.real.source}</>}
          </p>
          {h.length > 1 && (
            <svg viewBox={`0 0 ${TW} ${TH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: TW, marginTop: "1rem" }} role="img"
                 aria-label={`Real 10-year yields, Netherlands and euro area, monthly, ${monthName(h[0].month.slice(0, 7))} to ${monthName(last.month.slice(0, 7))}`}>
              {Array.from({ length: hi - lo + 1 }, (_, i) => lo + i).map((v) => (
                <g key={v}>
                  <line x1={TP.left} x2={TW - TP.right} y1={y(v / 100)} y2={y(v / 100)} stroke="currentColor" strokeOpacity={v === 0 ? 0.45 : 0.12} />
                  <text x={TP.left - 8} y={y(v / 100) + 4} textAnchor="end" {...AXIS}>{v}%</text>
                </g>
              ))}
              {h.map((p, i) => p.month.endsWith("-01-01") && (
                <text key={p.month} x={x(i)} y={TH - 8} textAnchor="middle" {...AXIS}>{p.month.slice(0, 4)}</text>
              ))}
              <polyline points={line("euro_area_real")} fill="none" stroke="currentColor" strokeOpacity={0.5} strokeWidth={1.5} strokeDasharray="5 4" />
              <polyline points={line("nl_real")} fill="none" stroke="currentColor" strokeWidth={2.5} />
              {h.map((p, i) => (
                <rect key={p.month} x={x(i) - 3} y={TP.top} width={6} height={TH - TP.top - TP.bottom} fill="transparent">
                  <title>{`${monthName(p.month.slice(0, 7))}: NL ${p.nl_real?.display ?? "n/a"}, euro area ${p.euro_area_real?.display ?? "n/a"}, πᵉ ${p.expected_inflation.display}`}</title>
                </rect>
              ))}
              {last.nl_real && <text x={x(h.length - 1) + 8} y={y(Number(last.nl_real.value)) + 4} {...LABEL}>NL {last.nl_real.display}</text>}
              {last.euro_area_real && <text x={x(h.length - 1) + 8} y={y(Number(last.euro_area_real.value)) + 4} {...LABEL} fillOpacity={0.65}>EA {last.euro_area_real.display}</text>}
            </svg>
          )}
          <p className="tool-meta">
            Monthly, from the first month with {deflator === "market" ? "a breakeven (month-end)" : "an SPF round"} · solid = Netherlands, dashed = euro area · both use the same
            deflator, so the gap is the nominal spread · hover for values
          </p>
        </>
      )}
    </section>
  );
}

const dayName = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

const CW = 720, CH = 300, PAD = { top: 20, right: 110, bottom: 36, left: 48 };

// The euro AAA spot curve now and a year earlier. Number() only places points on the chart; every value a reader
// sees as text comes from the API's own display strings.
function YieldCurve() {
  const [c, setC] = useState<Curves | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/yield-curve")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setC(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the yield curve.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const curves = c ? [c.latest, ...(c.year_earlier ? [c.year_earlier] : [])] : [];
  const tenors = c ? c.latest.points.map((p) => p.maturity) : [];
  const values = curves.flatMap((k) => k.points.filter((p) => p.spot.value !== null).map((p) => Number(p.spot.value)));
  // axis furniture: round out to the nearest 0.5 point
  const lo = Math.floor((Math.min(...values) * 100) / 0.5) * 0.5, hi = Math.ceil((Math.max(...values) * 100) / 0.5) * 0.5;
  const x = (i: number) => PAD.left + (i / Math.max(1, tenors.length - 1)) * (CW - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (CH - PAD.top - PAD.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / 0.5) + 1 }, (_, i) => lo + i * 0.5);
  const line = (k: Curve) => k.points.flatMap((p, i) => (p.spot.value === null ? [] : [`${x(i)},${y(Number(p.spot.value))}`])).join(" ");

  return (
    <section className="tool-calc" aria-labelledby="curve-title">
      <p className="tool-label" id="curve-title">Euro yield curve:</p>
      <p className="tool-hint">
        Yields on AAA-rated euro area government bonds, from 3 months to 30 years. An upward slope is normal; a flat
        or inverted curve means markets expect rates to fall.
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!c && !error && <p className="tool-hint">Loading…</p>}
      {c && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label={`Slope 10y − 2y, ${dayName(c.latest.curve_date)}`} formula="y(10Y) − y(2Y)" t={c.latest.slope_10y_2y} />
            {c.year_earlier && (
              <Figure label={`A year earlier, ${dayName(c.year_earlier.curve_date)}`} formula="y(10Y) − y(2Y)" t={c.year_earlier.slope_10y_2y} />
            )}
          </div>
          <svg viewBox={`0 0 ${CW} ${CH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: CW }} role="img"
               aria-label={`Euro AAA spot yield curve on ${dayName(c.latest.curve_date)}${c.year_earlier ? ` and ${dayName(c.year_earlier.curve_date)}` : ""}`}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={CW - PAD.right} y1={y(t / 100)} y2={y(t / 100)} stroke="currentColor" strokeOpacity={0.12} />
                <text x={PAD.left - 8} y={y(t / 100) + 4} textAnchor="end" {...AXIS}>{t.toFixed(1)}%</text>
              </g>
            ))}
            {tenors.map((m, i) => (
              <text key={m} x={x(i)} y={CH - PAD.bottom + 18} textAnchor="middle" {...AXIS}>{m}</text>
            ))}
            {curves.map((k, n) => {
              const last = [...k.points].reverse().find((p) => p.spot.value !== null);
              const lastI = k.points.lastIndexOf(last!);
              return (
                <g key={k.curve_date} opacity={n === 0 ? 1 : 0.45}>
                  <polyline points={line(k)} fill="none" stroke="currentColor" strokeWidth={n === 0 ? 2.5 : 1.5} strokeDasharray={n === 0 ? undefined : "5 4"} />
                  {k.points.map((p, i) => p.spot.value !== null && (
                    <circle key={p.maturity} cx={x(i)} cy={y(Number(p.spot.value))} r={n === 0 ? 3.5 : 2.5} fill="currentColor">
                      <title>{`${p.maturity}, ${dayName(k.curve_date)}: ${p.spot.display}`}</title>
                    </circle>
                  ))}
                  {last && (
                    <text x={x(lastI) + 10} y={y(Number(last.spot.value)) + 4} {...LABEL}>
                      {dayName(k.curve_date)} · {last.spot.display}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
          <p className="tool-meta">
            Spot rates, annually compounded (e^r − 1 of the ECB&apos;s continuously compounded rate) · maturities evenly
            spaced, not to time scale · hover a point for its value · Source: ECB statistics, euro area AAA yield curve
            (Svensson) · refresh with python -m financelab.ingestion.ecb
          </p>
        </>
      )}
    </section>
  );
}

// "2026-07-01" -> "Q3 2026" or "Jul 2026"
const periodName = (iso: string, frequency: string) =>
  frequency === "quarterly" ? `Q${Math.floor(Number(iso.slice(5, 7)) / 3) + 1} ${iso.slice(0, 4)}` : monthName(iso.slice(0, 7));

// Inflation, unemployment and GDP growth for NL and the euro area, one definition per indicator (Eurostat), with the gap.
const GW = 720, GH = 240, GP = { top: 16, right: 80, bottom: 30, left: 52 };

// The 10y − 2y spread at each month's end; months below zero (inverted curve) are shaded.
// Values come from the API as strings; Number() only places points on the chart.
function TermSpread() {
  const [d, setD] = useState<Spreads | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/term-spread")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setD(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the term spread.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const m = d?.months ?? [];
  const bp = m.map((p) => Number(p.slope_10y_2y.value) * 10000);
  const lo = Math.min(-50, Math.floor(Math.min(...bp) / 50) * 50), hi = Math.max(50, Math.ceil(Math.max(...bp) / 50) * 50);
  const x = (i: number) => GP.left + (i / Math.max(1, m.length - 1)) * (GW - GP.left - GP.right);
  const y = (v: number) => GP.top + (1 - (v - lo) / (hi - lo || 1)) * (GH - GP.top - GP.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / 50) + 1 }, (_, i) => lo + i * 50);
  const inverted = m.filter((p) => Number(p.slope_10y_2y.value) < 0).length;
  const last = m[m.length - 1];

  return (
    <section className="tool-calc" aria-labelledby="spread-title">
      <p className="tool-label" id="spread-title">Term spread over time (10y − 2y):</p>
      <p className="tool-hint">
        The gap between 10-year and 2-year euro AAA yields at each month&apos;s end. Below zero the curve is inverted:
        markets expect short rates to fall, which has often come before a slowdown, though not reliably in the euro area.
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!d && !error && <p className="tool-hint">Loading…</p>}
      {d && m.length > 1 && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label={`Spread, ${dayName(last.day)}`} formula="y(10Y) − y(2Y)" t={last.slope_10y_2y} />
          </div>
          <svg viewBox={`0 0 ${GW} ${GH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: GW }} role="img"
               aria-label={`10-year minus 2-year euro AAA spread, month-end, ${monthName(m[0].day.slice(0, 7))} to ${monthName(last.day.slice(0, 7))}; ${inverted} of ${m.length} months inverted`}>
            {m.map((p, i) => Number(p.slope_10y_2y.value) < 0 && (
              <rect key={`inv-${p.day}`} x={x(i) - (GW - GP.left - GP.right) / Math.max(1, m.length - 1) / 2} y={GP.top}
                    width={(GW - GP.left - GP.right) / Math.max(1, m.length - 1)} height={GH - GP.top - GP.bottom} fill="currentColor" fillOpacity={0.06} />
            ))}
            {ticks.map((v) => (
              <g key={v}>
                <line x1={GP.left} x2={GW - GP.right} y1={y(v)} y2={y(v)} stroke="currentColor" strokeOpacity={v === 0 ? 0.45 : 0.12} />
                <text x={GP.left - 8} y={y(v) + 4} textAnchor="end" {...AXIS}>{v > 0 ? `+${v}` : v} bp</text>
              </g>
            ))}
            {m.map((p, i) => p.day.slice(5, 7) === "01" && (
              <text key={p.day} x={x(i)} y={GH - 8} textAnchor="middle" {...AXIS}>{p.day.slice(0, 4)}</text>
            ))}
            <polyline points={m.map((p, i) => `${x(i)},${y(bp[i])}`).join(" ")} fill="none" stroke="currentColor" strokeWidth={2.5} />
            {m.map((p, i) => (
              <rect key={p.day} x={x(i) - 3} y={GP.top} width={6} height={GH - GP.top - GP.bottom} fill="transparent">
                <title>{`${dayName(p.day)}: ${p.slope_10y_2y.display}`}</title>
              </rect>
            ))}
            <text x={x(m.length - 1) + 8} y={y(bp[bp.length - 1]) + 4} {...LABEL}>{last.slope_10y_2y.display}</text>
          </svg>
          <p className="tool-meta">
            Month-end · shaded = inverted ({inverted} of {m.length} months) · hover for values · history covers what is stored
            (refresh: python -m financelab.ingestion.ecb) · Source: {d.source}
          </p>
        </>
      )}
    </section>
  );
}

function NlVsEuroArea() {
  const [rows, setRows] = useState<Comparison[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/nl-vs-euro-area")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setRows(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the Eurostat data.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  return (
    <section className="tool-calc" aria-labelledby="nl-ea-title">
      <p className="tool-label" id="nl-ea-title">Netherlands vs euro area:</p>
      <p className="tool-hint">
        One ECB rate fits all 21 euro countries. The gap shows whether the Dutch economy runs hotter or cooler than the
        average member. Both sides use the same Eurostat definition and the same period, and inflation is HICP on both
        sides (not the CBS CPI above, which also counts owner-occupied housing).
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!rows && !error && <p className="tool-hint">Loading…</p>}
      {rows && (
        <>
          <table className="tool-table">
            <thead>
              <tr><th scope="col">Indicator</th><th scope="col">Period</th><th scope="col">Netherlands</th><th scope="col">Euro area</th><th scope="col">Gap (NL − EA)</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.indicator}>
                  <th scope="row">{r.indicator}</th>
                  {r.period === null ? (
                    <td colSpan={4}>Not available: {r.gap.missing_reason}</td>
                  ) : (
                    <>
                      <td>{periodName(r.period, r.frequency)}</td>
                      <td>{r.nl.display}</td>
                      <td>{r.euro_area.display}</td>
                      <td>{r.gap.display}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "1.5rem", marginTop: "1.5rem" }}>
            {rows.filter((r) => r.history.length > 1).map((r) => <SmallChart key={r.indicator} c={r} />)}
          </div>
          <p className="tool-meta">
            Euro area = EA21 (today&apos;s 21 members over the whole history) · gap = NL − euro area, same period, in
            percentage points (calculated) · NL and euro area values sourced · Source: Eurostat (prc_hicp_minr,
            une_rt_m, namq_10_gdp), CC BY 4.0 · refresh with python -m financelab.ingestion.eurostat
          </p>
        </>
      )}
    </section>
  );
}

const SW = 300, SH = 170, SP = { top: 12, right: 44, bottom: 24, left: 34 };

// One indicator over time: NL solid, euro area dashed. Number() only places points; labels use API display strings.
function SmallChart({ c }: { c: Comparison }) {
  const nl = c.history.map((h) => Number(h.nl)), ea = c.history.map((h) => Number(h.euro_area));
  const all = [...nl, ...ea].map((v) => v * 100);
  const step = Math.max(...all) - Math.min(...all) > 6 ? 2 : 1;
  const lo = Math.floor(Math.min(...all) / step) * step, hi = Math.ceil(Math.max(...all) / step) * step;
  const x = (i: number) => SP.left + (i / (c.history.length - 1)) * (SW - SP.left - SP.right);
  const y = (v: number) => SP.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (SH - SP.top - SP.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => lo + i * step);
  const line = (vs: number[]) => vs.map((v, i) => `${x(i)},${y(v)}`).join(" ");
  const last = c.history.length - 1;
  const [first, end] = [c.history[0].period, c.history[last].period];

  return (
    <figure style={{ margin: 0 }}>
      <figcaption className="tool-label">{c.indicator}</figcaption>
      <svg viewBox={`0 0 ${SW} ${SH}`} width="100%" style={{ display: "block", overflow: "visible" }} role="img"
           aria-label={`${c.indicator}, Netherlands vs euro area, ${periodName(first, c.frequency)} to ${periodName(end, c.frequency)}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={SP.left} x2={SW - SP.right} y1={y(t / 100)} y2={y(t / 100)} stroke="currentColor" strokeOpacity={0.12} />
            <text x={SP.left - 6} y={y(t / 100) + 4} textAnchor="end" fontSize="10" fill="currentColor" fillOpacity={0.65}>{t}%</text>
          </g>
        ))}
        <text x={SP.left} y={SH - 6} fontSize="10" fill="currentColor" fillOpacity={0.65}>{periodName(first, c.frequency)}</text>
        <text x={SW - SP.right} y={SH - 6} textAnchor="end" fontSize="10" fill="currentColor" fillOpacity={0.65}>{periodName(end, c.frequency)}</text>
        <polyline points={line(ea)} fill="none" stroke="currentColor" strokeOpacity={0.45} strokeWidth={1.5} strokeDasharray="4 3" />
        <polyline points={line(nl)} fill="none" stroke="currentColor" strokeWidth={2} />
        {/* direct labels instead of a legend; nudged apart when the two end values are close */}
        {(() => {
          const [yn, ye] = [y(nl[last]), y(ea[last])];
          const shift = Math.abs(yn - ye) < 12 ? (12 - Math.abs(yn - ye)) / 2 : 0;
          const [an, ae] = yn <= ye ? [yn - shift, ye + shift] : [yn + shift, ye - shift];
          return (
            <>
              <text x={x(last) + 5} y={an + 4} fontSize="10" fill="currentColor">NL</text>
              <text x={x(last) + 5} y={ae + 4} fontSize="10" fill="currentColor" fillOpacity={0.6}>EA</text>
            </>
          );
        })()}
      </svg>
    </figure>
  );
}

const TW = 720, TH = 280, TP = { top: 16, right: 90, bottom: 30, left: 44 };

// The Taylor rule on euro area inflation vs the ECB deposit rate. r* and the output gap are the reader's assumptions;
// every figure is computed by the API, Number() only places points on the chart.
function TaylorRule() {
  const [t, setT] = useState<Taylor | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);

  // state is only set in the callbacks, so the first load can run from an effect
  const load = useCallback((params: Record<string, string>) => {
    fetch(`/api/macro/taylor-rule?${new URLSearchParams(params)}`)
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) { setT(body); setError(null); }
        else setError(typeof body.detail === "string" ? body.detail : "Could not compute the Taylor rule.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"))
      .finally(() => setBusy(false));
  }, []);

  useEffect(() => { load({ neutral_rate: "0.5", output_gap: "0" }); }, [load]);

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    load(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
  }

  const h = t?.history ?? [];
  const vals = h.flatMap((p) => [Number(p.rule.value), Number(p.rule_high.value), ...(p.actual ? [Number(p.actual.value)] : [])]).map((v) => v * 100);
  const step = Math.max(...vals) - Math.min(...vals) > 10 ? 4 : 2;
  const lo = Math.floor(Math.min(...vals) / step) * step, hi = Math.ceil(Math.max(...vals) / step) * step;
  const x = (i: number) => TP.left + (i / Math.max(1, h.length - 1)) * (TW - TP.left - TP.right);
  const y = (v: number) => TP.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (TH - TP.top - TP.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => lo + i * step);
  const ruleLine = h.map((p, i) => `${x(i)},${y(Number(p.rule.value))}`).join(" ");
  const band = t && t.rule_rate_high.value !== t.rule_rate.value;
  const bandArea = [...h.map((p, i) => `${x(i)},${y(Number(p.rule_high.value))}`), ...h.map((p, i) => `${x(i)},${y(Number(p.rule.value))}`).reverse()].join(" ");
  const actualLine = h.flatMap((p, i) => (p.actual ? [`${x(i)},${y(Number(p.actual.value))}`] : [])).join(" ");
  const last = h[h.length - 1];

  return (
    <section className="tool-calc" aria-labelledby="taylor-title">
      <p className="tool-label" id="taylor-title">Taylor rule vs the ECB rate:</p>
      <p className="tool-hint">
        i = r* + π + 0.5(π − π*) + 0.5y. The rule raises the policy rate when inflation is above the 2% target or the
        economy runs above potential. r* and the output gap y can&apos;t be observed: they are your assumptions, and
        the starting values are illustrative, not estimates.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Inflation measure
          <select name="measure" defaultValue="headline">
            <option value="headline">Headline HICP</option>
            <option value="core">Core HICP (excl. energy, food, alcohol, tobacco)</option>
          </select>
        </label>
        <label className="tool-field">
          Neutral real rate r* (%)
          <input name="neutral_rate" defaultValue="0.5" inputMode="decimal" autoComplete="off" required />
        </label>
        <label className="tool-field">
          r* high end, for a band (%)
          <input name="neutral_rate_high" placeholder="blank = no band" inputMode="decimal" autoComplete="off" />
        </label>
        <label className="tool-field">
          Output gap y (% of potential GDP)
          <input name="output_gap" defaultValue="0" inputMode="decimal" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!t && !error && <p className="tool-hint">Loading…</p>}
      {t && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label={`Taylor rule, ${monthName(t.month.slice(0, 7))} ${t.measure} inflation${band ? ", low r*" : ""}`} formula="r* + π + 0.5(π − π*) + 0.5y" t={t.rule_rate} />
            {band && <Figure label="Taylor rule, high r*" formula={`r* = ${t.neutral_rate_high.display}`} t={t.rule_rate_high} />}
            <Figure label="ECB deposit rate" formula="in force today" t={t.actual_rate} />
            <Figure label="Actual − rule" formula="negative = looser than the rule" t={t.actual_minus_rule} />
          </div>
          <p className="tool-meta">
            π {t.inflation.display} ({t.inflation.source}) · π* {t.inflation_target.display}{" "}
            ({t.inflation_target.source}) · r* {t.neutral_rate.display}{band ? ` to ${t.neutral_rate_high.display}` : ""} and y {t.output_gap.display} (assumptions) · 0.5 weights: Taylor (1993)
          </p>

          <p className="tool-label" style={{ marginTop: "1.5rem" }}>Sensitivity: rule rate by r* (rows) and output gap (columns), {monthName(t.month.slice(0, 7))} inflation</p>
          <table className="tool-table">
            <thead>
              <tr><th scope="col">r* \ y</th>{t.sensitivity[0].cells.map((c) => <th scope="col" key={c.output_gap.value}>{c.output_gap.display}</th>)}</tr>
            </thead>
            <tbody>
              {t.sensitivity.map((r) => (
                <tr key={r.neutral_rate.value}>
                  <th scope="row">{r.neutral_rate.display}</th>
                  {r.cells.map((c) => {
                    const mine = r.neutral_rate.value === t.neutral_rate.value && c.output_gap.value === t.output_gap.value;
                    return <td key={c.output_gap.value} style={mine ? { fontWeight: 700 } : undefined}>{c.rule.display}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">Bold = your inputs, when they fall on the grid. Compare every cell with the deposit rate of {t.actual_rate.display}.</p>

          {h.length > 1 && (
            <>
              <p className="tool-label" style={{ marginTop: "1.5rem" }}>Since {h[0].month.slice(0, 4)}: rule vs deposit rate</p>
              <svg viewBox={`0 0 ${TW} ${TH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: TW }} role="img"
                   aria-label={`Taylor rule rate and ECB deposit rate, monthly, ${monthName(h[0].month.slice(0, 7))} to ${monthName(last.month.slice(0, 7))}`}>
                {ticks.map((v) => (
                  <g key={v}>
                    <line x1={TP.left} x2={TW - TP.right} y1={y(v / 100)} y2={y(v / 100)} stroke="currentColor" strokeOpacity={v === 0 ? 0.45 : 0.12} />
                    <text x={TP.left - 8} y={y(v / 100) + 4} textAnchor="end" {...AXIS}>{v}%</text>
                  </g>
                ))}
                {h.map((p, i) => p.month.endsWith("-01-01") && Number(p.month.slice(0, 4)) % 2 === 1 && (
                  <text key={p.month} x={x(i)} y={TH - 8} textAnchor="middle" {...AXIS}>{p.month.slice(0, 4)}</text>
                ))}
                {band && <polygon points={bandArea} fill="currentColor" fillOpacity={0.12} stroke="none" />}
                <polyline points={ruleLine} fill="none" stroke="currentColor" strokeOpacity={0.5} strokeWidth={1.5} strokeDasharray="5 4" />
                <polyline points={actualLine} fill="none" stroke="currentColor" strokeWidth={2.5} />
                {h.map((p, i) => (
                  <rect key={p.month} x={x(i) - 2} y={TP.top} width={4} height={TH - TP.top - TP.bottom} fill="transparent">
                    <title>{`${monthName(p.month.slice(0, 7))}: rule ${p.rule.display}${band ? ` to ${p.rule_high.display}` : ""}, deposit rate ${p.actual?.display ?? "n/a"}`}</title>
                  </rect>
                ))}
                {(() => {
                  const yr = y(Number(last.rule.value)), ya = last.actual ? y(Number(last.actual.value)) : yr + 40;
                  const shift = Math.abs(yr - ya) < 14 ? (14 - Math.abs(yr - ya)) / 2 : 0;
                  const [ar, aa] = yr <= ya ? [yr - shift, ya + shift] : [yr + shift, ya - shift];
                  return (
                    <>
                      <text x={x(h.length - 1) + 8} y={ar + 4} {...LABEL} fillOpacity={0.65}>Rule {last.rule.display}</text>
                      {last.actual && <text x={x(h.length - 1) + 8} y={aa + 4} {...LABEL}>ECB {last.actual.display}</text>}
                    </>
                  );
                })()}
              </svg>
              <p className="tool-meta">
                Monthly · rule uses each month&apos;s euro area {t.measure} HICP with r* and the output gap held at your inputs (in reality
                both move) · deposit rate in force at each month&apos;s end · hover for values · Source: Eurostat
                prc_hicp_minr (EA21), ECB statistics (deposit facility rate)
              </p>
            </>
          )}
        </>
      )}
    </section>
  );
}

const DEBT_GEOS: [string, string][] = [["NL", "Netherlands"], ["EA21", "Euro area"], ["DE", "Germany"], ["FR", "France"], ["IT", "Italy"], ["ES", "Spain"]];
const DW = 720, DH = 280, DP = { top: 16, right: 96, bottom: 30, left: 44 };

// Government debt / GDP: each year's change split into snowball (r − g), primary balance and stock-flow, then a
// 10-year path on the reader's r, g, pb. Every figure comes from the API; Number() only places points on the chart.
function DebtDynamics() {
  const [d, setD] = useState<Debt | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);

  // state is only set in the callbacks, so the first load can run from an effect
  const load = useCallback((params: Record<string, string>) => {
    fetch(`/api/macro/debt-dynamics?${new URLSearchParams(params)}`)
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) { setD(body); setError(null); }
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the debt data.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"))
      .finally(() => setBusy(false));
  }, []);

  useEffect(() => { load({ geo: "NL" }); }, [load]);

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    load(Object.fromEntries(["geo", "r", "g", "pb"].map((k) => [k, String(f.get(k) ?? "")])));
  }

  const hist = d?.history ?? [];
  const pts = [...hist.map((h) => ({ year: h.year, v: Number(h.debt_ratio.value) })), ...(d?.path ?? []).map((p) => ({ year: p.year, v: Number(p.debt_ratio.value) }))];
  const vals = pts.map((p) => p.v * 100);
  const step = Math.max(...vals) - Math.min(...vals) > 40 ? 20 : 10;
  const lo = Math.max(0, Math.floor(Math.min(...vals) / step) * step), hi = Math.ceil(Math.max(...vals) / step) * step;
  const x0 = pts[0]?.year ?? 0, x1 = pts[pts.length - 1]?.year ?? 1;
  const x = (yr: number) => DP.left + ((yr - x0) / Math.max(1, x1 - x0)) * (DW - DP.left - DP.right);
  const y = (v: number) => DP.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (DH - DP.top - DP.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => lo + i * step);
  const last = hist[hist.length - 1];
  const histLine = hist.map((h) => `${x(h.year)},${y(Number(h.debt_ratio.value))}`).join(" ");
  const pathLine = d && last ? [`${x(last.year)},${y(Number(last.debt_ratio.value))}`, ...d.path.map((p) => `${x(p.year)},${y(Number(p.debt_ratio.value))}`)].join(" ") : "";
  const end = d?.path[d.path.length - 1];

  return (
    <section className="tool-calc" aria-labelledby="debt-title">
      <p className="tool-label" id="debt-title">Debt dynamics, r − g:</p>
      <p className="tool-hint">
        The debt ratio rises with interest (r), falls with nominal GDP growth (g), and moves with the budget before
        interest (the primary balance, pb). When g is above r, debt shrinks relative to GDP without any surplus.
        Leave r, g or pb blank to hold last year&apos;s value constant.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Country
          <select name="geo" defaultValue="NL">{DEBT_GEOS.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
        </label>
        <label className="tool-field">
          Interest rate r (%)
          <input name="r" placeholder={d?.interest_rate.display ?? ""} inputMode="decimal" autoComplete="off" />
        </label>
        <label className="tool-field">
          Nominal growth g (%)
          <input name="g" placeholder={d?.growth.display ?? ""} inputMode="decimal" autoComplete="off" />
        </label>
        <label className="tool-field">
          Primary balance pb (% GDP)
          <input name="pb" placeholder={d?.primary_balance.display ?? ""} inputMode="decimal" autoComplete="off" />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!d && !error && <p className="tool-hint">Loading…</p>}
      {d && end && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label={`${d.name}, debt / GDP ${d.latest_year}`} formula="gross debt / nominal GDP" t={d.debt_ratio} />
            <Figure label="Debt-stabilising primary balance" formula="pb* = (r − g) / (1 + g) × d" t={d.stabilising_balance} />
            <Figure label={`Debt / GDP in ${end.year}`} formula="d(1 + r) / (1 + g) − pb, 10 years" t={{ value: end.debt_ratio.value, display: end.debt_ratio.display, provenance: "CALCULATED", missing_reason: null }} />
          </div>
          <p className="tool-meta">
            Assumptions: {([["r", d.interest_rate], ["g", d.growth], ["pb", d.primary_balance]] as [string, Tagged][])
              .map(([k, t]) => `${k} ${t.display} (${t.source})`).join(", ")} · a primary balance above pb* makes the ratio fall
          </p>

          <svg viewBox={`0 0 ${DW} ${DH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: DW, marginTop: "1rem" }} role="img"
               aria-label={`${d.name} government debt as a share of GDP, ${hist[0].year} to ${last.year}, projected to ${end.year}`}>
            {ticks.map((v) => (
              <g key={v}>
                <line x1={DP.left} x2={DW - DP.right} y1={y(v / 100)} y2={y(v / 100)} stroke="currentColor" strokeOpacity={0.12} />
                <text x={DP.left - 8} y={y(v / 100) + 4} textAnchor="end" {...AXIS}>{v}%</text>
              </g>
            ))}
            {pts.filter((p) => p.year % 5 === 0).map((p) => (
              <text key={p.year} x={x(p.year)} y={DH - 8} textAnchor="middle" {...AXIS}>{p.year}</text>
            ))}
            <line x1={x(last.year)} x2={x(last.year)} y1={DP.top} y2={DH - DP.bottom} stroke="currentColor" strokeOpacity={0.2} />
            <polyline points={histLine} fill="none" stroke="currentColor" strokeWidth={2.5} />
            <polyline points={pathLine} fill="none" stroke="currentColor" strokeOpacity={0.55} strokeWidth={1.5} strokeDasharray="5 4" />
            {hist.map((h) => (
              <circle key={h.year} cx={x(h.year)} cy={y(Number(h.debt_ratio.value))} r={6} fill="transparent">
                <title>{`${h.year}: debt ${h.debt_ratio.display} of GDP, r ${h.interest_rate.display}, g ${h.growth.display}`}</title>
              </circle>
            ))}
            <text x={x(last.year) - 6} y={DP.top + 10} textAnchor="end" {...AXIS}>Eurostat</text>
            <text x={x(last.year) + 6} y={DP.top + 10} {...AXIS}>projection</text>
            <text x={x(end.year) + 8} y={y(Number(end.debt_ratio.value)) + 4} {...LABEL}>{end.year} · {end.debt_ratio.display}</text>
          </svg>

          <p className="tool-label" style={{ marginTop: "1.5rem" }}>Why the ratio moved (percentage points of GDP): Δd = snowball − pb + stock-flow</p>
          <table className="tool-table">
            <thead>
              <tr><th scope="col">Year</th><th scope="col">Debt / GDP</th><th scope="col">r</th><th scope="col">g</th><th scope="col">r − g</th><th scope="col">Δd</th><th scope="col">Snowball</th><th scope="col">Primary bal.</th><th scope="col">Stock-flow</th></tr>
            </thead>
            <tbody>
              {hist.slice(-10).reverse().map((h) => (
                <tr key={h.year}>
                  <th scope="row">{h.year}</th>
                  <td>{h.debt_ratio.display}</td><td>{h.interest_rate.display}</td><td>{h.growth.display}</td><td>{h.r_minus_g.display}</td>
                  <td>{h.change.display}</td><td>{h.snowball.display}</td><td>{h.primary_balance.display}</td><td>{h.stock_flow.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            All calculated from euro amounts: r = interest paid / last year&apos;s debt, g = nominal GDP growth, pb = (budget
            balance + interest) / GDP; a positive pb lowers debt · the latest year is often provisional · {d.sources} ·
            refresh with python -m financelab.ingestion.eurostat
          </p>
        </>
      )}
    </section>
  );
}

const HORIZON = ["current year", "next year"];
const FW = 720, FH = 260, FP = { top: 16, right: 110, bottom: 30, left: 44 };

// CPB's September forecasts against what happened. Errors and statistics come from the API; the chart only
// places points with Number().
function CpbForecasts() {
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pick, setPick] = useState(1);  // next-year GDP: the headline forecast

  useEffect(() => {
    fetch("/api/macro/cpb-forecasts")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setTracks(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the CPB forecasts.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const t = tracks?.[pick];
  const rows = t?.rows ?? [];
  const vals = rows.flatMap((r) => [r.forecast.value, r.outcome_first.value].filter((v): v is string => v !== null).map((v) => Number(v) * 100));
  const step = Math.max(...vals) - Math.min(...vals) > 8 ? 2 : 1;
  const lo = Math.floor(Math.min(...vals) / step) * step, hi = Math.ceil(Math.max(...vals) / step) * step;
  const x = (i: number) => FP.left + ((i + 0.5) / Math.max(1, rows.length)) * (FW - FP.left - FP.right);
  const y = (v: number) => FP.top + (1 - (v * 100 - lo) / (hi - lo || 1)) * (FH - FP.top - FP.bottom);
  const ticks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => lo + i * step);
  const label = (k: Track) => `${k.variable}, ${HORIZON[k.horizon]}`;

  return (
    <section className="tool-calc" aria-labelledby="cpb-title">
      <p className="tool-label" id="cpb-title">CPB forecasts vs outcomes:</p>
      <p className="tool-hint">
        Every September CPB forecasts the current year and the next; the budget is built on it. Error = outcome −
        forecast, so positive means CPB was too low. &quot;First published&quot; compares with the figure as CBS first
        reported it, on the basis the forecasters had; &quot;latest&quot; uses today&apos;s revised figures.
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!tracks && !error && <p className="tool-hint">Loading…</p>}
      {tracks && t && (
        <>
          {/* shown only once the same data has loaded, so the download won't hit an empty database */}
          <p><a className="tool-button" href="/api/macro/cpb-forecasts.xlsx" download>Download Excel (formulas)</a></p>
          <table className="tool-table">
            <thead>
              <tr><th scope="col">Forecast</th><th scope="col">n</th><th scope="col">Bias (ME)</th><th scope="col">MAE</th><th scope="col">RMSE</th><th scope="col">Naive RMSE</th><th scope="col">Theil&apos;s U</th><th scope="col">RMSE vs latest</th></tr>
            </thead>
            <tbody>
              {tracks.map((k, i) => {
                const s = k.stats_first.value, l = k.stats_latest.value;
                return (
                  <tr key={label(k)} style={i === pick ? { fontWeight: 700 } : undefined}>
                    <th scope="row"><button type="button" onClick={() => setPick(i)} style={{ font: "inherit", color: "inherit", background: "none", border: 0, padding: 0, cursor: "pointer", textDecoration: "underline", textAlign: "left" }}>{label(k)}</button></th>
                    {s ? <><td>{s.count}</td><td>{s.mean_error.display}</td><td>{s.mean_absolute_error.display}</td><td>{s.rmse.display}</td></>
                       : <td colSpan={4}>{k.stats_first.missing_reason}</td>}
                    <td>{k.naive_stats.value?.rmse.display ?? "–"}</td>
                    <td title={k.theil_u.missing_reason ?? ""}>{k.theil_u.display ?? "–"}</td>
                    <td>{l?.rmse.display ?? "–"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="tool-meta">
            Against first-published outcomes unless marked · naive forecast = the last full year&apos;s outcome as first
            published, i.e. &quot;no change&quot; · Theil&apos;s U = CPB RMSE ÷ naive RMSE on the same years; below 1 means CPB
            beats it · click a row for its years · calculated
          </p>

          <p className="tool-label" style={{ marginTop: "1.5rem" }}>{label(t)}: forecast vs first-published outcome</p>
          <svg viewBox={`0 0 ${FW} ${FH}`} width="100%" style={{ display: "block", overflow: "visible", maxWidth: FW }} role="img"
               aria-label={`${label(t)}: CPB September forecast and first-published outcome by year`}>
            {ticks.map((v) => (
              <g key={v}>
                <line x1={FP.left} x2={FW - FP.right} y1={y(v / 100)} y2={y(v / 100)} stroke="currentColor" strokeOpacity={v === 0 ? 0.45 : 0.12} />
                <text x={FP.left - 8} y={y(v / 100) + 4} textAnchor="end" {...AXIS}>{v}%</text>
              </g>
            ))}
            {rows.map((r, i) => {
              const f = r.forecast.value === null ? null : Number(r.forecast.value), o = r.outcome_first.value === null ? null : Number(r.outcome_first.value);
              return (
                <g key={r.year}>
                  <text x={x(i)} y={FH - 8} textAnchor="middle" {...AXIS}>{r.year}</text>
                  {f !== null && o !== null && <line x1={x(i)} x2={x(i)} y1={y(f)} y2={y(o)} stroke="currentColor" strokeOpacity={0.35} strokeWidth={2} />}
                  {f !== null && <circle cx={x(i)} cy={y(f)} r={5} fill="none" stroke="currentColor" strokeWidth={1.5}><title>{`${r.year} forecast ${r.forecast.display} (${r.forecast.source})`}</title></circle>}
                  {o !== null && <circle cx={x(i)} cy={y(o)} r={5} fill="currentColor"><title>{`${r.year} outcome ${r.outcome_first.display}, error ${r.error_first.display ?? "n/a"}`}</title></circle>}
                </g>
              );
            })}
            <circle cx={FW - FP.right + 18} cy={FP.top + 6} r={5} fill="none" stroke="currentColor" strokeWidth={1.5} />
            <text x={FW - FP.right + 28} y={FP.top + 10} {...LABEL}>CPB forecast</text>
            <circle cx={FW - FP.right + 18} cy={FP.top + 26} r={5} fill="currentColor" />
            <text x={FW - FP.right + 28} y={FP.top + 30} {...LABEL}>Outcome</text>
          </svg>

          <table className="tool-table" style={{ marginTop: "1rem" }}>
            <thead>
              <tr><th scope="col">Year</th><th scope="col">CPB forecast</th><th scope="col">First published</th><th scope="col">Error</th><th scope="col">Latest</th><th scope="col">Error</th><th scope="col">Naive</th><th scope="col">Naive error</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.year}>
                  <th scope="row">{r.year}</th>
                  <td title={r.forecast.source ?? r.forecast.missing_reason ?? ""}>{r.forecast.display ?? "–"}</td>
                  <td>{r.outcome_first.display ?? "–"}</td><td>{r.error_first.display ?? "–"}</td>
                  <td>{r.outcome_latest.display ?? "–"}</td><td>{r.error_latest.display ?? "–"}</td>
                  <td title={r.naive.source ?? r.naive.missing_reason ?? ""}>{r.naive.display ?? "–"}</td><td>{r.naive_error.display ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            &quot;–&quot; = missing: MEV 2024 (Sep 2023) was published as PDF only; recent years are not realised yet · hover a
            forecast for its round · Source: CPB, Macro Economische Verkenning 2018–2027, Bijlage 1 (CC BY 3.0 NL); outcomes
            are CBS figures as published by CPB · refresh with python -m financelab.ingestion.cpb
          </p>
        </>
      )}
    </section>
  );
}
