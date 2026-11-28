"use client";

import Link from "next/link";
import Explainer from "./Explainer";
import { useState, type FormEvent } from "react";

// Every number arrives from the API as a string (never a float); this page only displays them.
type Tag = { value: unknown; display: string | null; provenance: string; source: string | null; missing_reason: string | null };
type MoneyOut = { value: string; display: string; currency: string };
type Shown = { value: string; display: string };
type Year = { period_end: string; figures: Record<string, Tag>; change_in_nwc: Tag; tax_rate: Tag; fcff: Tag };
type Dcf = { enterprise_value: MoneyOut; equity_value: MoneyOut; value_per_share: MoneyOut; terminal_share_of_ev: Shown };
type Valuation = {
  ticker: string; name: string; as_of: string; history: Year[]; drivers: Record<string, Tag>;
  growth_warning: string | null; date_warning: string | null; needs_input: string[];
  erp: Tag; terminal_growth: Tag; beta_used: Tag; risk_free: Tag; price: Tag; cost_of_equity: Tag;
  cost_of_debt: Tag; wacc: Tag; gross_debt: Tag; net_debt: Tag; minority_interest: Tag; diluted_shares: Tag;
  beta: Tag & { value: { beta: Shown; r_squared: Shown; observations: number } | null };
  forecast: Tag; dcf: Tag & { value: Dcf | null };
  sensitivity: Tag[][] | null; sensitivity_axes: { wacc: string[]; growth: string[] } | null;
};
type FetchSummary = { edgar: { name: string; cik: string; facts_inserted: number; facts_skipped: number }; market: Record<string, string> };

// Number cells never wrap (a figure and its tag stay together); the panel scrolls sideways instead.
const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

const TAG = { SOURCED: "S", CALCULATED: "C", ESTIMATED: "E", ASSUMPTION: "A" } as Record<string, string>;

// History rows: [key, label]; the last three are computed per year, the rest are 10-K figures.
const ROWS: [string, string][] = [
  ["revenue", "Revenue"], ["ebit", "Operating income (EBIT)"], ["pretax_income", "Pretax income"],
  ["income_tax", "Income tax"], ["d_and_a", "D&A"], ["capex", "CapEx"], ["long_term_debt", "Long-term debt"],
  ["commercial_paper", "Commercial paper"], ["short_term_borrowings", "Short-term borrowings"],
  ["finance_lease", "Finance leases"], ["cash", "Cash"], ["marketable_securities", "Marketable securities"],
  ["minority_interest", "Minority interest"], ["interest_expense", "Interest expense"],
  ["diluted_shares", "Diluted shares (millions)"],
];
const COMPUTED: [keyof Year, string][] = [["change_in_nwc", "ΔNWC"], ["tax_rate", "Effective tax rate"], ["fcff", "FCFF"]];

const DRIVERS: [string, string][] = [
  ["start_growth", "Starting revenue growth (%)"], ["ebit_margin", "EBIT margin (%)"], ["tax_rate", "Tax rate (%)"],
  ["d_and_a_pct", "D&A, % of revenue"], ["capex_pct", "CapEx, % of revenue"], ["nwc_pct_of_change", "ΔNWC, % of revenue change"],
];
// Inputs that already have a fetched or calculated default; blank keeps it.
// The fourth element marks amounts typed in millions, as shown everywhere else on the page.
const OTHERS: [keyof Valuation, string, string, boolean?][] = [
  ["beta_used", "beta", "Beta"], ["risk_free", "risk_free", "Risk-free rate (%)"],
  ["cost_of_debt", "cost_of_debt", "Pre-tax cost of debt (%)"], ["price", "price", "Share price (USD)"],
  ["net_debt", "net_debt", "Net debt (USD millions)", true],
  ["minority_interest", "minority_interest", "Minority interest (USD millions)", true],
  ["diluted_shares", "diluted_shares", "Diluted shares (millions)", true],
];

const NEEDS: Record<string, string> = {
  erp: "Equity risk premium", terminal_growth: "Terminal growth", price: "Share price", beta: "Beta",
  risk_free: "Risk-free rate", cost_of_debt: "Cost of debt (interest expense not reported)",
  net_debt: "Net debt (no debt or cash figures)", diluted_shares: "Diluted shares", revenue: "Last year's revenue",
  ...Object.fromEntries(DRIVERS.map(([k, l]) => [k, l.replace(/ \(%\)$/, "")])),
};

// Display only: a whole-dollar string to millions with exact integer (BigInt) rounding, never a float.
function millions(value: string): string {
  const n = BigInt(value.split(".")[0]);
  const million = BigInt(1000000); // BigInt() not 1000000n: tsconfig targets below ES2020
  const half = n < BigInt(0) ? -million / BigInt(2) : million / BigInt(2);
  return ((n + half) / million).toLocaleString("en-US");
}

function Cell({ t, k: key }: { t: Tag | undefined; k: string }) {
  if (!t || t.value === null) return <td style={NUM} title={t?.missing_reason ?? "not reported"}>—</td>;
  const text = key === "tax_rate" ? t.display : millions(raw(t));
  return <td style={NUM} title={t.source ?? t.provenance.toLowerCase()}>{text} <sup>{TAG[t.provenance]}</sup></td>;
}

async function post(url: string, body?: object) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The API answered ${res.status}.`);
  return data;
}

export default function CompanyValuationPage() {
  const [fetched, setFetched] = useState<FetchSummary | null>(null);
  const [v, setV] = useState<Valuation | null>(null);
  const [base, setBase] = useState<Valuation | null>(null); // the no-input run: its defaults and their reasoning
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function run(label: string, work: () => Promise<void>) {
    setBusy(label);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  function onFetch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const ticker = String(new FormData(e.currentTarget).get("ticker")).trim();
    run("Fetching…", async () => {
      setV(null);
      setBase(null);
      setFetched(null);
      setFetched(await post(`/api/companies/${encodeURIComponent(ticker)}/fetch`));
      const first = await post(`/api/companies/${encodeURIComponent(ticker)}/valuation`);
      setBase(first);
      setV(first);
    });
  }

  function onValue(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const body = { ...Object.fromEntries(form), adjusted_beta: form.has("adjusted_beta"), mid_year: form.has("mid_year") };
    run("Calculating…", async () => setV(await post(`/api/companies/${v!.ticker}/valuation`, body)));
  }

  const dcf = v?.dcf.value;
  const beta = v?.beta.value;

  return (
    <>
    <main className="sheet tone-valuation">
      <header className="sheet-head">
        <h1>(2) Company DCF</h1>
      </header>

      <form className="panel form" onSubmit={onFetch}>
        <label className="field">
          US ticker
          <input name="ticker" placeholder="e.g. AAPL" autoComplete="off" required maxLength={12} />
        </label>
        <div className="form-actions">
          <button className="button" disabled={busy !== null}>{busy === "Fetching…" ? busy : "Fetch data"}</button>
        </div>
        <p className="meta field-wide">Financials from SEC EDGAR 10-K filings; prices from Yahoo Finance (unofficial, personal use). Banks are out of scope.</p>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {fetched && (
        <div className="panel" role="status">
          <p className="eyebrow">{fetched.edgar.name} · CIK {fetched.edgar.cik}</p>
          <ul className="meta">
            <li>SEC figures: {fetched.edgar.facts_inserted} new, {fetched.edgar.facts_skipped} already stored</li>
            <li>Latest close: {fetched.market.price}</li>
            <li>Weekly prices for beta: {fetched.market.adjusted}</li>
            <li>10-year Treasury yield: {fetched.market.rate}</li>
          </ul>
        </div>
      )}

      {v && base && (
        <>
          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">{v.name} · 10-K history, USD millions · hover a figure for its source</p>
            <table className="ledger">
              <thead>
                <tr><th scope="col">Fiscal year ending</th>{v.history.map((y) => <td style={NUM} key={y.period_end}><b>{y.period_end}</b></td>)}</tr>
              </thead>
              <tbody>
                {ROWS.map(([key, label]) => (
                  <tr key={key}><th scope="row">{label}</th>{v.history.map((y) => <Cell key={y.period_end} t={y.figures[key]} k={key} />)}</tr>
                ))}
                {COMPUTED.map(([key, label]) => (
                  <tr key={key} className={key === "fcff" ? "ledger-total" : undefined}>
                    <th scope="row">{label}</th>{v.history.map((y) => <Cell key={y.period_end} t={y[key] as Tag} k={key} />)}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="meta">S sourced · C calculated · E estimated · A assumption · — not reported (hover for why). FCFF = EBIT × (1 − tax) + D&amp;A − CapEx − ΔNWC.</p>
          </div>

          <form className="panel form" onSubmit={onValue} key={v.ticker}>
            <p className="eyebrow field-wide">Your assumptions. Rates in percent (&quot;5&quot; = 5%). A blank box keeps the default shown in grey.</p>
            <label className="field">
              Equity risk premium (%) — required
              <input name="erp" inputMode="decimal" autoComplete="off" required />
            </label>
            <p className="meta">Reference: <a href="https://pages.stern.nyu.edu/~adamodar/" target="_blank" rel="noreferrer">Damodaran&apos;s implied ERP</a>, updated monthly.</p>
            <label className="field">
              Terminal growth (%) — required
              <input name="terminal_growth" inputMode="decimal" autoComplete="off" required />
            </label>
            <p className="meta">Must stay below WACC. 10-year Treasury: {v.risk_free.display ?? "not stored"}; long-run nominal growth rarely beats it.</p>

            {DRIVERS.map(([key, label]) => <Override key={key} name={key} label={label} t={base.drivers[key]} />)}
            {v.growth_warning && <p className="meta field-wide"><b>⚠ {v.growth_warning}</b></p>}
            {OTHERS.map(([field, name, label, m]) => <Override key={name} name={name} label={label} t={base[field] as Tag} m={m} />)}

            <label className="field field-check"><input type="checkbox" name="adjusted_beta" /> Blume-adjusted beta (0.67 × raw + 0.33)</label>
            <label className="field field-check"><input type="checkbox" name="mid_year" /> Mid-year discounting</label>
            <div className="form-actions">
              <button className="button" disabled={busy !== null}>{busy === "Calculating…" ? busy : "Value it"}</button>
            </div>
          </form>

          {v.needs_input.length > 0 ? (
            <div className="panel missing" role="status">
              <p className="eyebrow">To value {v.ticker}, enter:</p>
              <ul>{v.needs_input.map((n) => <li key={n}>{NEEDS[n] ?? n}</li>)}</ul>
            </div>
          ) : !dcf ? (
            <p className="panel missing" role="status">Not available: {v.dcf.missing_reason}</p>
          ) : (
            <>
              {v.date_warning && <p className="meta"><b>⚠ {v.date_warning}</b></p>}
              <section className="results" aria-live="polite">
                <Figure label="Value per share (USD)" value={dcf.value_per_share.display}
                  formula={`vs. price ${v.price.display} (${v.price.source ?? "your input"})`} />
                <Figure label="Enterprise value (USD millions)" value={millions(dcf.enterprise_value.value)} formula="Σ PV(FCFF) + PV(terminal value)" />
                <Figure label="Equity value (USD millions)" value={millions(dcf.equity_value.value)} formula="EV − net debt − minority interest" />
                <Figure label="Terminal value share of EV" value={dcf.terminal_share_of_ev.display} formula="PV(TV) / EV" />
              </section>

              <div className="panel">
                <p className="eyebrow">How the discount rate was built</p>
                <table className="ledger">
                  <tbody>
                    <Line label="Risk-free rate" t={v.risk_free} />
                    <Line label={`Beta (raw ${beta?.beta.display ?? "—"}, R² ${beta?.r_squared.display ?? "—"}, ${beta?.observations ?? 0} weeks)`} t={v.beta_used} />
                    <Line label="Equity risk premium" t={v.erp} />
                    <Line label="Cost of equity = rf + β × ERP" t={v.cost_of_equity} />
                    <Line label="Pre-tax cost of debt" t={v.cost_of_debt} />
                    <Line label="Tax rate" t={v.drivers.tax_rate} />
                    <Line label="Gross debt (USD millions)" t={v.gross_debt} m />
                    <Line label="Net debt (USD millions)" t={v.net_debt} m />
                    <Line label="Minority interest (USD millions)" t={v.minority_interest} m />
                    <Line label="Diluted shares (millions)" t={v.diluted_shares} m />
                    <tr className="ledger-total"><th scope="row">WACC = E/V × re + D/V × rd × (1 − t)</th><td style={NUM}>{v.wacc.display}</td></tr>
                  </tbody>
                </table>
                <p className="meta">{v.forecast.source} · valued as of {v.as_of} · hover a line for its source</p>
              </div>

              {v.sensitivity && v.sensitivity_axes && (
                <div className="panel" style={{ overflowX: "auto" }}>
                  <p className="eyebrow">Value per share (USD): WACC down, terminal growth across</p>
                  <table className="ledger">
                    <thead><tr><th scope="col">WACC \ g</th>{v.sensitivity_axes.growth.map((g) => <td style={NUM} key={g}><b>{g}</b></td>)}</tr></thead>
                    <tbody>
                      {v.sensitivity.map((row, i) => (
                        <tr key={i}>
                          <th scope="row">{v.sensitivity_axes!.wacc[i]}</th>
                          {row.map((c, j) => (
                            <td style={NUM} key={j} title={c.missing_reason ?? undefined}>
                              {i === 2 && j === 2 ? <b>{c.display}</b> : (c.display ?? "—")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="meta">Centre cell = your inputs. — means growth ≥ WACC, where the formula breaks.</p>
                </div>
              )}
              <p className="meta">Illustrative model output from your assumptions, not investment advice.</p>
            </>
          )}
        </>
      )}

      <p className="sheet-foot"><Link href="/valuation">← Manual DCF</Link> · <Link href="/tools">All tools</Link></p>
    </main>
    <Explainer />
    </>
  );
}

function Override({ name, label, t, m }: { name: string; label: string; t: Tag; m?: boolean }) {
  const shown = m && t.value !== null ? millions(raw(t)) : t.display;
  return (
    <label className="field">
      {label}
      <input name={name} inputMode="decimal" autoComplete="off" placeholder={shown ?? "needed"} />
      <span className="meta" style={{ overflowWrap: "anywhere" }}>{t.value === null ? t.missing_reason : `default ${shown}: ${t.source ?? t.provenance.toLowerCase()}`}</span>
    </label>
  );
}

// The plain string value of a Tag, whether it holds a number or a Money.
function raw(t: Tag): string {
  return typeof t.value === "object" ? (t.value as MoneyOut).value : (t.value as string);
}

function Line({ label, t, m }: { label: string; t: Tag; m?: boolean }) {
  const text = m && t.value !== null ? millions(raw(t)) : (t.display ?? "—");
  return <tr><th scope="row">{label}</th><td style={NUM} title={t.source ?? t.missing_reason ?? undefined}>{text} <sup>{TAG[t.provenance]}</sup></td></tr>;
}

function Figure({ label, value, formula }: { label: string; value: string; formula: string }) {
  return (
    <div className="panel">
      <p className="eyebrow">{label}</p>
      <p className="figure">{value}</p>
      <p className="meta">{formula}</p>
    </div>
  );
}
