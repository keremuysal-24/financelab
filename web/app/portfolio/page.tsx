"use client";

import { apiFailure } from "@/lib/api";
import { AXIS } from "@/lib/chart";
import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import CurrencyHedge from "./CurrencyHedge";
import BondPricing from "./BondPricing";
import PensionFunding from "./PensionFunding";
import Rebalance from "./Rebalance";
import TrackingError from "./TrackingError";
import Attribution from "./Attribution";
import Frontier from "./Frontier";
import StressTest from "./StressTest";
import { SECTIONS } from "@/lib/sections";
import { useState, ViewTransition, type FormEvent, type MouseEvent } from "react";

const HERO = SECTIONS.find((s) => s.slug === "portfolio")!.hero!;

// Values arrive as strings from the API so they are never turned into floats.
type Tagged = { value: string | null; display: string | null; provenance: string; source: string | null; missing_reason: string | null };
type Drawdown = { depth: { value: string; display: string }; peak_date: string | null; trough_date: string | null; recovery_date: string | null };
type Risk = {
  symbol: string; start_date: string; end_date: string; observations: number;
  volatility: Tagged; risk_free: Tagged; sharpe: Tagged;
  max_drawdown: Omit<Tagged, "value"> & { value: Drawdown | null };
  confidence: { value: string; display: string };
  tail: Omit<Tagged, "value"> & { value: TailRisk | null };
  currency: string; conversion: string | null;
};
type Rate = { value: string; display: string };
type TailRisk = { var: Rate; expected_shortfall: Rate; tail_observations: number };

export default function PortfolioPage() {
  const [result, setResult] = useState<Risk | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/risk?${params}`);
      const data = await res.json();
      if (!res.ok) {
        setResult(null);
        setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
      } else {
        setResult(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  // The same figures as on screen, as an Excel workbook whose figures are formulas over the weekly closes.
  // report: risk alone (GET), or the monthly report with the last attribution and stress inputs run below (POST)
  async function onDownload(e: MouseEvent<HTMLButtonElement>, report = false) {
    setError(null);
    try {
      const form = Object.fromEntries(new FormData(e.currentTarget.form!)) as Record<string, string>;
      const saved = (k: string) => JSON.parse(sessionStorage.getItem(`report:${k}`) ?? "null");
      const res = report
        ? await fetch("/api/portfolio/report.xlsx", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...form, in_eur: form.in_eur === "true", attribution: saved("attribution")?.rows ?? "", stress: saved("stress") }),
          })
        : await fetch(`/api/portfolio/risk.xlsx?${new URLSearchParams(form)}`);
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "risk.xlsx";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    }
  }

  return (
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
      {/* Photo: Mohan Nannapaneni on Pexels (pexels.com/photo/13231557), free under the Pexels licence */}
      <ToolHero src={HERO} title="portfolio" kind="Risk metrics" tag="Stored weekly prices" />

      <main className="tool-body">
        <section className="tool-intro">
          <div>
            <p className="tool-label">What it answers:</p>
            <p className="tool-summary">
              How bumpy was the ride, how bad did it get, and was the return worth it? Volatility is how widely the weekly returns swung
              around their average, scaled to a year. The Sharpe ratio divides the return above a risk-free rate by
              that volatility: the extra return earned per unit of risk taken. Both use weekly total returns
              (dividends included) from the prices stored for a ticker.
            </p>
          </div>
          <div>
            <p className="tool-label">Inputs:</p>
            <p className="tool-list">Ticker (stored prices)<br />Years of history<br />Risk-free rate<br />Confidence level</p>
          </div>
          <div>
            <p className="tool-label">Output:</p>
            <p className="tool-list">Volatility, per year<br />Sharpe ratio<br />Max drawdown<br />VaR and expected shortfall<br />Minimum-variance weights<br />Factor regression<br />Tracking error<br />Hedged vs unhedged (EUR)<br />Bond price and duration<br />Pension funding ratio<br />Rebalancing trades</p>
          </div>
        </section>

        <section className="tool-calc" aria-labelledby="risk-title">
          <p className="tool-label" id="risk-title">Risk metrics:</p>
          <p className="tool-hint">
            Works for tickers already stored (fetch a new one on the Company page; the S&amp;P 500 is ^GSPC). Leave the
            risk-free rate blank to use the latest stored 10-year Treasury yield.
          </p>
          <form className="tool-form" onSubmit={onSubmit}>
            <label className="tool-field">
              Ticker
              <input name="symbol" placeholder="e.g. MSFT" autoComplete="off" required />
            </label>
            <label className="tool-field">
              Years
              <input name="years" defaultValue="5" inputMode="numeric" autoComplete="off" required />
            </label>
            <label className="tool-field">
              Risk-free rate (%)
              <input name="risk_free" placeholder="stored 10y yield" inputMode="decimal" autoComplete="off" />
            </label>
            <label className="tool-field">
              Confidence (%)
              <input name="confidence" defaultValue="95" inputMode="decimal" autoComplete="off" required />
            </label>
            <label className="tool-field">
              Measure in
              <select name="in_eur" defaultValue="false">
                <option value="false">Its own currency</option>
                <option value="true">Euros (a Dutch investor)</option>
              </select>
            </label>
            <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
            <button type="button" className="tool-button" disabled={busy || !result} onClick={onDownload}>Download Excel</button>
            <button type="button" className="tool-button" disabled={busy || !result} onClick={(e) => onDownload(e, true)}
              title="Risk, plus the last attribution and stress you ran below, in one workbook">Monthly report (Excel)</button>
          </form>

          {error && <p className="tool-error" role="alert">{error}</p>}

          {result && (
            <>
              <div className="tool-results" aria-live="polite">
                <Figure label="Volatility, per year" formula="sd(weekly R) × √52" t={result.volatility} />
                <Figure label="Sharpe ratio" formula="mean(R − r_f/52) / sd(R) × √52" t={result.sharpe} />
                <DrawdownFigure t={result.max_drawdown} />
                <TailFigure label="Value at risk, 1 week" r={result} pick={(v) => v.var}
                  formula={(v) => `loss not exceeded in ${result.confidence.display} of weeks · ${v.tail_observations} worst of ${result.observations}`} />
                <TailFigure label="Expected shortfall, 1 week" r={result} pick={(v) => v.expected_shortfall}
                  formula={(v) => `average loss of the ${v.tail_observations} worst weeks`} />
                <Figure label="Risk-free rate" formula={(result.risk_free.source ?? "").split(": http")[0] /* label only; the URL is in the API response */} t={result.risk_free} />
              </div>
              <p className="tool-meta">
                {result.symbol}: {result.observations} weekly returns in {result.currency}, closes {result.start_date} to {result.end_date}
              </p>
              {result.conversion && <p className="tool-meta">{result.conversion}</p>}
            </>
          )}
        </section>
        <MinVariance />
        <Frontier />
        <RollingRisk />
        <FactorRegression />
        <TrackingError />
        <Attribution />
        <CurrencyHedge />
        <BondPricing />
        <PensionFunding />
        <StressTest />
        <Rebalance />
        <p className="tool-foot"><Link href="/">All tools</Link></p>
      </main>
    </div>
    </ViewTransition>
  );
}

type Shown = { value: string; display: string };
type Rolling = {
  symbols: string[]; currency: string; conversion: string | null; window_months: number;
  volatility: Record<string, { month: string; volatility: Shown }[]>;
  correlation: { month: string; correlation: Shown }[];
};

const RW = 640, RH = 180, RL = 44, RB = 22, RT = 10;

// One small line chart: months along x, each series a line; y ticks are chart furniture, the shown values come from the API.
function Lines({ series, lo, hi, ticks, tick, label }: {
  series: { name: string; points: { month: string; value: string }[]; dash?: string }[];
  lo: number; hi: number; ticks: number[]; tick: (v: number) => string; label: string;
}) {
  const months = [...new Set(series.flatMap((s) => s.points.map((p) => p.month)))].sort();
  if (months.length < 2) return <p className="tool-meta">Not enough months to draw.</p>;
  const x = (m: string) => RL + (months.indexOf(m) / (months.length - 1)) * (RW - RL - 8);
  const y = (v: number) => RT + (1 - (v - lo) / (hi - lo)) * (RH - RT - RB);
  return (
    <svg viewBox={`0 0 ${RW} ${RH}`} width="100%" role="img" aria-label={label} style={{ display: "block", maxWidth: RW }}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={RL} x2={RW - 8} y1={y(t)} y2={y(t)} stroke="currentColor" strokeOpacity={t === 0 ? 0.4 : 0.12} />
          <text x={RL - 6} y={y(t) + 4} textAnchor="end" {...AXIS}>{tick(t)}</text>
        </g>
      ))}
      {[months[0], months[months.length - 1]].map((m, i) => (
        <text key={m} x={x(m)} y={RH - 6} textAnchor={i ? "end" : "start"} {...AXIS}>{m.slice(0, 7)}</text>
      ))}
      {series.map((s) => (
        <polyline key={s.name} fill="none" stroke="currentColor" strokeWidth={1.6} strokeDasharray={s.dash}
                  points={s.points.map((p) => `${x(p.month)},${y(Number(p.value))}`).join(" ")} />
      ))}
    </svg>
  );
}

function RollingRisk() {
  const [r, setR] = useState<Rolling | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/rolling?${params}`);
      const data = await res.json();
      setR(res.ok ? data : null);
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const vols = r ? r.symbols.map((s, i) => ({ name: s, dash: i ? "5 4" : undefined, points: r.volatility[s].map((p) => ({ month: p.month, value: p.volatility.value })) })) : [];
  const vmax = Math.max(0.05, ...vols.flatMap((s) => s.points.map((p) => Number(p.value))));
  const top = Math.ceil(vmax * 10) / 10;
  const last = <T,>(xs: T[]) => xs[xs.length - 1];
  return (
    <section className="tool-calc" aria-labelledby="rolling-title">
      <p className="tool-label" id="rolling-title">Rolling risk (36 months):</p>
      <p className="tool-hint">
        Volatility and correlation recomputed at every month-end over the 36 months before it, from month-end total-return
        closes. Watch whether correlation rises when volatility does: that is when diversification fails. A euro and a
        dollar ticker are compared in euros.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Two tickers (comma-separated)
          <input name="symbols" placeholder="e.g. KO, PEP" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {r && (
        <div aria-live="polite">
          <p className="tool-meta">
            Volatility per year: {r.symbols.map((s, i) => `${s} ${i ? "dashed" : "solid"}, latest ${last(r.volatility[s])?.volatility.display ?? "n/a"}`).join(" · ")}
          </p>
          <Lines series={vols} lo={0} hi={top} ticks={Array.from({ length: Math.round(top / 0.1) + 1 }, (_, i) => i / 10)}
                 tick={(v) => `${Math.round(v * 100)}%`} label={`Rolling ${r.window_months}-month volatility of ${r.symbols.join(" and ")}`} />
          <p className="tool-meta">
            Correlation {r.symbols.join(" / ")}: latest {last(r.correlation)?.correlation.display ?? "n/a"}
          </p>
          <Lines series={[{ name: "corr", points: r.correlation.map((p) => ({ month: p.month, value: p.correlation.value })) }]}
                 lo={-1} hi={1} ticks={[-1, -0.5, 0, 0.5, 1]} tick={(v) => v.toFixed(1)}
                 label={`Rolling ${r.window_months}-month correlation of ${r.symbols.join(" and ")}`} />
          <p className="tool-meta">
            {r.currency} returns · window {r.window_months} months · each point overlaps its neighbours, so the lines look smoother and surer than they are · past data, not a forecast
          </p>
          {r.conversion && <p className="tool-meta">{r.conversion}</p>}
        </div>
      )}
    </section>
  );
}

type MinVar = {
  start_date: string; end_date: string; observations: number;
  assets: { symbol: string; weight: Tagged; volatility: Tagged }[];
  portfolio_volatility: Tagged;
  currency: string; conversion: string | null;
};

function MinVariance() {
  const [result, setResult] = useState<MinVar | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/min-variance?${params}`);
      const data = await res.json();
      setResult(res.ok ? data : null);
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="tool-calc" aria-labelledby="minvar-title">
      <p className="tool-label" id="minvar-title">Minimum-variance portfolio:</p>
      <p className="tool-hint">
        The mix of these tickers with the lowest volatility, from how their weekly returns moved together
        (w = Σ⁻¹1 / 1ᵀΣ⁻¹1). It needs no return forecasts. Short sales are allowed, so a weight can be negative.
        Only weeks where every ticker has a close are used. Euro and dollar tickers can be mixed: returns are then
        measured in euros, with each dollar close converted at the ECB rate of its week.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Tickers (2 to 10, comma-separated)
          <input name="symbols" placeholder="e.g. MSFT, KO, ^GSPC" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Years
          <input name="years" defaultValue="5" inputMode="numeric" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}

      {result && (
        <div aria-live="polite">
          <table className="tool-table">
            <thead>
              <tr><th>Ticker</th><th>Weight</th><th>Volatility alone, per year</th></tr>
            </thead>
            <tbody>
              {result.assets.map((a) => (
                <tr key={a.symbol}>
                  <th scope="row">{a.symbol}</th>
                  <td>{a.weight.display ?? "n/a"}</td>
                  <td>{a.volatility.display}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">Portfolio</th>
                <td>100.00%</td>
                <td>{result.portfolio_volatility.display ?? "n/a"}</td>
              </tr>
            </tbody>
          </table>
          {result.portfolio_volatility.missing_reason && (
            <p className="tool-missing">Not available: {result.portfolio_volatility.missing_reason}</p>
          )}
          <p className="tool-meta">
            {result.observations} shared weekly returns in {result.currency}, closes {result.start_date} to {result.end_date} ·
            {" "}{result.portfolio_volatility.provenance.toLowerCase()} · rounded for display · past covariances, not a forecast
          </p>
          {result.conversion && <p className="tool-meta">{result.conversion}</p>}
        </div>
      )}
    </section>
  );
}

type Factors = {
  symbol: string; currency: string; region: string; start_month: string | null; end_month: string | null;
  observations: number | null; r_squared: string | null;
  terms: { name: string; estimate: string; t_stat: string | null }[];
  provenance: string; missing_reason: string | null; sources: string[]; warnings: string[];
};

function FactorRegression() {
  const [result, setResult] = useState<Factors | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/portfolio/factors", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
      const data = await res.json();
      setResult(res.ok ? data : null);
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="tool-calc" aria-labelledby="factors-title">
      <p className="tool-label" id="factors-title">Factor regression:</p>
      <p className="tool-hint">
        How much of a stock&rsquo;s monthly return comes from the market, from small companies beating big ones (SMB)
        and from cheap beating expensive ones (HML)? What is left over is alpha:
        R − R_f = α + β·MKT + s·SMB + h·HML + ε. Dollar stocks use US factors; euro stocks use European factors,
        with returns converted to dollars. Uses the last 5 years of monthly returns (at least 3 years).
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Ticker (USD or EUR)
          <input name="symbol" placeholder="e.g. AAPL or ASML.AS" autoComplete="off" required maxLength={16} />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Fetching…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}

      {result && (
        <div aria-live="polite">
          {result.missing_reason ? (
            <p className="tool-missing">Not available: {result.missing_reason}</p>
          ) : (
            <table className="tool-table">
              <thead>
                <tr><th>Term</th><th>Estimate</th><th>t-stat</th></tr>
              </thead>
              <tbody>
                {result.terms.map((t) => (
                  <tr key={t.name}>
                    <th scope="row">{t.name}</th>
                    <td>{t.estimate}</td>
                    <td>{t.t_stat ?? "n/a"}</td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">R²</th>
                  <td>{result.r_squared}</td>
                  <td />
                </tr>
              </tbody>
            </table>
          )}
          {result.warnings.map((w) => <p key={w} className="tool-missing">{w}</p>)}
          {result.start_month && (
            <p className="tool-meta">
              {result.symbol}: {result.region} factors, months {result.start_month} to {result.end_month}
              {result.observations ? ` (${result.observations})` : ""}
              {result.currency === "EUR" ? " · returns converted from EUR to USD" : ""} · {result.provenance.toLowerCase()}
            </p>
          )}
          <p className="tool-meta">
            A t-stat between −2 and 2 means the number could easily be luck. Alpha from five years is very noisy, and
            betas drift over time. A foreign company listed in the US gets US factors, which fit it poorly.
          </p>
          <p className="tool-meta">{result.sources.map((s) => s.split(", http")[0]).join(" · ")}</p>
        </div>
      )}
    </section>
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
      <p className="tool-meta">{formula} · {t.provenance.toLowerCase()} · rounded for display</p>
    </div>
  );
}

function DrawdownFigure({ t }: { t: Risk["max_drawdown"] }) {
  const d = t.value;
  return (
    <div>
      <p className="tool-label">Max drawdown</p>
      {d === null ? (
        <p className="tool-missing">Not available: {t.missing_reason}</p>
      ) : (
        <p className="tool-figure">{d.depth.display}</p>
      )}
      <p className="tool-meta">
        {d?.peak_date
          ? `peak ${d.peak_date} → trough ${d.trough_date} · ${d.recovery_date ? `back to the peak ${d.recovery_date}` : "not yet recovered"} · `
          : d ? "prices never fell below an earlier close · " : ""}
        min(P / running peak − 1) · {t.provenance.toLowerCase()}
      </p>
    </div>
  );
}

function TailFigure({ label, r, pick, formula }: {
  label: string; r: Risk; pick: (v: TailRisk) => Rate; formula: (v: TailRisk) => string;
}) {
  const v = r.tail.value;
  return (
    <div>
      <p className="tool-label">{label}</p>
      {v === null ? (
        <p className="tool-missing">Not available: {r.tail.missing_reason}</p>
      ) : (
        <p className="tool-figure">{pick(v).display}</p>
      )}
      {v && <p className="tool-meta">{formula(v)} · historical · {r.tail.provenance.toLowerCase()}</p>}
    </div>
  );
}
