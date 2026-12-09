"use client";

import { useState, type FormEvent, type MouseEvent } from "react";

// Every number arrives from the API as a string (never a float); this page only displays them.
export type Tag = { value: unknown; display: string | null; provenance: string; source: string | null; missing_reason: string | null };
export type MoneyOut = { value: string; display: string; currency: string };
type Shown = { value: string; display: string };
type Year = { period_end: string; figures: Record<string, Tag>; change_in_nwc: Tag; tax_rate: Tag; fcff: Tag };
type Range = { low: MoneyOut; high: MoneyOut; missing: number };
type BridgeOut = { enterprise_value: MoneyOut; lines: { label: string; amount: Tag }[]; equity_value: MoneyOut; value_per_share: MoneyOut; reconciles: boolean };
type Dcf = { enterprise_value: MoneyOut; equity_value: MoneyOut; value_per_share: MoneyOut; terminal_share_of_ev: Shown };
type Valuation = {
  ticker: string; name: string; currency: string; as_of: string; history: Year[]; drivers: Record<string, Tag>;
  growth_warning: string | null; date_warning: string | null; needs_input: string[];
  erp: Tag; terminal_growth: Tag; beta_used: Tag; risk_free: Tag; country_risk_premium: Tag; price: Tag; cost_of_equity: Tag;
  cost_of_debt: Tag; wacc: Tag; gross_debt: Tag; net_debt: Tag; minority_interest: Tag; diluted_shares: Tag;
  associates: Tag; operating_lease: Tag; bridge: Tag & { value: BridgeOut | null };
  beta: Tag & { value: { beta: Shown; r_squared: Shown; observations: number } | null };
  forecast: Tag; dcf: Tag & { value: Dcf | null };
  value_range: (Tag & { value: Range | null }) | null; upside: Tag; implied_growth: Tag; implied_wacc: Tag;
  sensitivity: Tag[][] | null; sensitivity_axes: { wacc: string[]; growth: string[] } | null;
};
type FetchSummary = { filings: { source: string; company_id: string; name: string; facts_inserted: number; facts_skipped: number }; market: Record<string, string> };

// Number cells never wrap (a figure and its tag stay together); the panel scrolls sideways instead.
export const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

export const TAG = { SOURCED: "S", CALCULATED: "C", ESTIMATED: "E", ASSUMPTION: "A" } as Record<string, string>;

// History rows: [key, label]; the last three are computed per year, the rest are 10-K figures.
const ROWS: [string, string][] = [
  ["revenue", "Revenue"], ["ebit", "Operating income (EBIT)"], ["pretax_income", "Pretax income"],
  ["income_tax", "Income tax"], ["d_and_a", "D&A"], ["capex", "CapEx"], ["long_term_debt", "Long-term debt"],
  ["commercial_paper", "Commercial paper"], ["short_term_borrowings", "Short-term borrowings"],
  ["finance_lease", "Finance leases"], ["operating_lease", "Operating lease liabilities"], ["cash", "Cash"], ["marketable_securities", "Marketable securities"],
  ["minority_interest", "Minority interest"], ["associates", "Equity-method investments (associates)"], ["interest_expense", "Interest expense"],
  ["diluted_shares", "Diluted shares (millions)"],
];
// Bridge lines are keyed by line item; "net_debt" appears only when the user typed net debt in.
const LABEL: Record<string, string> = {
  ...Object.fromEntries(ROWS), net_debt: "Net debt (your input)",
  long_term_debt_noncurrent: "Long-term debt, non-current", long_term_debt_current: "Long-term debt, current portion",
  bonds_noncurrent: "Bonds, non-current", notes_noncurrent: "Notes, non-current", other_borrowings_noncurrent: "Other borrowings, non-current",
  bonds_current: "Bonds, current", other_borrowings_current: "Other borrowings, current",
  lease_noncurrent: "Lease liabilities, non-current (IFRS 16)", lease_current: "Lease liabilities, current (IFRS 16)",
};
const COMPUTED: [keyof Year, string][] = [["change_in_nwc", "ΔNWC"], ["tax_rate", "Effective tax rate"], ["fcff", "FCFF"]];

const DRIVERS: [string, string][] = [
  ["start_growth", "Starting revenue growth (%)"], ["ebit_margin", "EBIT margin (%)"], ["tax_rate", "Tax rate (%)"],
  ["d_and_a_pct", "D&A, % of revenue"], ["capex_pct", "CapEx, % of revenue"], ["nwc_pct_of_change", "ΔNWC, % of revenue change"],
];
// Inputs that already have a fetched or calculated default; blank keeps it.
// The fourth element marks amounts typed in millions, as shown everywhere else on the page. CCY = the company's currency.
const OTHERS: [keyof Valuation, string, string, boolean?][] = [
  ["beta_used", "beta", "Beta"], ["risk_free", "risk_free", "Risk-free rate (%)"],
  ["country_risk_premium", "country_risk_premium", "Country risk premium (%)"],
  ["cost_of_debt", "cost_of_debt", "Pre-tax cost of debt (%)"], ["price", "price", "Share price (CCY)"],
  ["net_debt", "net_debt", "Net debt (CCY millions)", true],
  ["minority_interest", "minority_interest", "Minority interest (CCY millions)", true],
  ["diluted_shares", "diluted_shares", "Diluted shares (millions)", true],
];

const NEEDS: Record<string, string> = {
  erp: "Equity risk premium", terminal_growth: "Terminal growth", price: "Share price", beta: "Beta",
  risk_free: "Risk-free rate", cost_of_debt: "Cost of debt (interest expense not reported)",
  net_debt: "Net debt (no debt or cash figures)", diluted_shares: "Diluted shares", revenue: "Last year's revenue",
  ...Object.fromEntries(DRIVERS.map(([k, l]) => [k, l.replace(/ \(%\)$/, "")])),
};

// Display only: a whole-dollar string to millions with exact integer (BigInt) rounding, never a float.
export function millions(value: string): string {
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

export async function post(url: string, body?: object) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The API answered ${res.status}.`);
  return data;
}

// The company DCF section of the Valuation page: fetch a 10-K, then value it with overridable assumptions.
export default function CompanyDcf() {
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

  function formBody(el: HTMLFormElement) {
    const form = new FormData(el);
    return { ...Object.fromEntries(form), adjusted_beta: form.has("adjusted_beta"), mid_year: form.has("mid_year") };
  }

  function onValue(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = formBody(e.currentTarget);
    run("Calculating…", async () => setV(await post(`/api/companies/${v!.ticker}/valuation`, body)));
  }

  // The API rebuilds the valuation from the form as it stands, so the file matches what "Value it" would show.
  function onDownload(e: MouseEvent<HTMLButtonElement>) {
    const body = formBody(e.currentTarget.form!);
    run("Building Excel…", async () => {
      const res = await fetch(`/api/companies/${v!.ticker}/valuation.xlsx`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : `The API answered ${res.status}.`);
      }
      const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "dcf.xlsx";
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
    });
  }

  const dcf = v?.dcf.value;
  const beta = v?.beta.value;
  const bridge = v?.bridge.value;
  const range = v?.value_range?.value;
  const up = !String(v?.upside?.value ?? "").startsWith("-");

  return (
    <section className="tool-calc" id="company-dcf" aria-labelledby="company-dcf-title">
      <p className="tool-label" id="company-dcf-title">Value a listed company (DCF from annual reports):</p>
      <p className="tool-hint">
        The same DCF on a real listed company: a US company from its 10-K filings, or a Dutch one from its ESEF annual
        reports. It builds free cash flow from EBIT, tax, D&amp;A, capex and working capital, builds the WACC from beta
        against the home market (S&amp;P 500 or AEX), a 10-year government yield and the equity risk premium, then
        bridges to equity and compares the value with the share price. Override any assumption to see its effect.
      </p>

      <form className="panel form" onSubmit={onFetch}>
        <label className="field">
          Ticker
          <input name="ticker" placeholder="e.g. AAPL or WKL.AS" autoComplete="off" required maxLength={12} />
        </label>
        <div className="form-actions">
          <button className="button" disabled={busy !== null}>{busy === "Fetching…" ? busy : "Fetch data"}</button>
        </div>
        <p className="meta field-wide">Financials from SEC EDGAR 10-K filings or ESEF annual reports (filings.xbrl.org); prices from Yahoo Finance (unofficial, personal use). A Dutch company is loaded once by its LEI first: python -m financelab.ingestion.esef TICKER LEI. Banks are out of scope.</p>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {fetched && (
        <div className="panel" role="status">
          <p className="eyebrow">{fetched.filings.name} · {fetched.filings.company_id}</p>
          <ul className="meta">
            <li>Figures from {fetched.filings.source}: {fetched.filings.facts_inserted} new, {fetched.filings.facts_skipped} already stored</li>
            <li>Latest close: {fetched.market.price}</li>
            <li>Weekly prices for beta: {fetched.market.adjusted}</li>
            <li>10-year government yield: {fetched.market.rate}</li>
          </ul>
        </div>
      )}

      {v && base && (
        <>
          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">{v.name} · annual report history, {v.currency} millions · hover a figure for its source</p>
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
            <Override name="erp" label="Equity risk premium (%)" t={base.erp} />
            <p className="meta">Default: <a href="https://pages.stern.nyu.edu/~adamodar/" target="_blank" rel="noreferrer">Damodaran&apos;s implied ERP</a>, updated monthly.</p>
            <Override name="terminal_growth" label="Terminal growth (%)" t={base.terminal_growth} />
            <p className="meta">Must stay below WACC. 10-year government yield: {v.risk_free.display ?? "not stored"}; long-run nominal growth rarely beats it.</p>

            {DRIVERS.map(([key, label]) => <Override key={key} name={key} label={label} t={base.drivers[key]} />)}
            {v.growth_warning && <p className="meta field-wide"><b>⚠ {v.growth_warning}</b></p>}
            {OTHERS.map(([field, name, label, m]) => <Override key={name} name={name} label={label.replace("CCY", v.currency)} t={base[field] as Tag} m={m} />)}
            <label className="field">
              Credit spread (%)
              <input name="credit_spread" inputMode="decimal" autoComplete="off" placeholder="optional" />
              <span className="meta">Instead of a cost of debt: risk-free + spread, from the company&apos;s rating or bond yields.</span>
            </label>

            <label className="field field-check"><input type="checkbox" name="adjusted_beta" /> Blume-adjusted beta (0.67 × raw + 0.33)</label>
            <label className="field field-check"><input type="checkbox" name="mid_year" /> Mid-year discounting</label>
            <div className="form-actions">
              <button className="button" disabled={busy !== null}>{busy === "Calculating…" ? busy : "Value it"}</button>
              {dcf && (
                <button type="button" className="button" style={{ marginLeft: 8 }} disabled={busy !== null} onClick={onDownload}>
                  {busy === "Building Excel…" ? busy : "Download Excel"}
                </button>
              )}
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
              <p className="lede" role="status">
                <b>{v.ticker}: DCF value {v.currency} {dcf.value_per_share.display} per share vs price {v.currency} {v.price.display}, {up ? "upside" : "downside"} {v.upside.display ?? "—"}.</b>
                {range && <> Range {v.currency} {range.low.display}–{range.high.display} (WACC ±1pp, terminal growth ±0.5pp{range.missing > 0 && `; ${range.missing} cells left out where growth ≥ WACC`}).</>}
              </p>
              <section className="results" aria-live="polite">
                <Figure label={`Value per share (${v.currency})`} value={dcf.value_per_share.display}
                  formula={`vs. price ${v.price.display} (${v.price.source ?? "your input"})`} />
                <Figure label={`Enterprise value (${v.currency} millions)`} value={millions(dcf.enterprise_value.value)} formula="Σ PV(FCFF) + PV(terminal value)" />
                <Figure label={`Equity value (${v.currency} millions)`} value={millions(dcf.equity_value.value)} formula="EV − net debt − minority interest + associates" />
                <Figure label="Terminal value share of EV" value={dcf.terminal_share_of_ev.display} formula="PV(TV) / EV" />
              </section>

              <div className="panel">
                <p className="eyebrow">Reverse DCF: what today&apos;s price assumes (other inputs unchanged)</p>
                <table className="ledger">
                  <tbody>
                    <Line label="Implied starting revenue growth" t={v.implied_growth} />
                    <Line label="  vs. your starting growth" t={v.drivers.start_growth} />
                    <Line label="Implied WACC (return if bought at this price)" t={v.implied_wacc} />
                    <Line label="  vs. your WACC" t={v.wacc} />
                  </tbody>
                </table>
                <p className="meta">Each figure is solved by bisection so the DCF value per share equals the price ${v.price.display}. It holds only if every other driver is right; if no value in the search range reaches the price, the line says so.</p>
              </div>

              {bridge && (
                <div className="panel">
                  <p className="eyebrow">From enterprise value to equity value ({v.currency} millions, latest annual balance sheet; negative = subtracted)</p>
                  <table className="ledger">
                    <tbody>
                      <tr><th scope="row">Enterprise value (DCF)</th><td style={NUM}>{millions(bridge.enterprise_value.value)} <sup>C</sup></td></tr>
                      {bridge.lines.map((l) => <Line key={l.label} label={LABEL[l.label] ?? l.label} t={l.amount} m />)}
                      <tr className="ledger-total"><th scope="row">= Equity value</th><td style={NUM}>{millions(bridge.equity_value.value)}</td></tr>
                      <tr><th scope="row">÷ Diluted shares (millions)</th><td style={NUM}>{v.diluted_shares.value !== null ? millions(raw(v.diluted_shares)) : "—"}</td></tr>
                      <tr className="ledger-total"><th scope="row">= Value per share ({v.currency})</th><td style={NUM}>{bridge.value_per_share.display}</td></tr>
                      <Line label="Memo: operating lease liabilities (not deducted)" t={v.operating_lease} m />
                    </tbody>
                  </table>
                  <p className="meta">
                    {bridge.reconciles ? "✓ Bridge reconciles to the DCF equity value." : <b>⚠ Bridge does not reconcile to the DCF equity value.</b>}{" "}
                    Operating leases are not deducted: under US GAAP (ASC 842) their cost is already inside operating income, so FCFF has paid them.
                    Under IFRS 16 FCFF is before lease payments and the lease liability would be deducted here. Associates and minorities are at book value.
                  </p>
                </div>
              )}

              <div className="panel">
                <p className="eyebrow">How the discount rate was built</p>
                <table className="ledger">
                  <tbody>
                    <Line label="Risk-free rate" t={v.risk_free} />
                    <Line label={`Beta (raw ${beta?.beta.display ?? "—"}, R² ${beta?.r_squared.display ?? "—"}, ${beta?.observations ?? 0} weeks)`} t={v.beta_used} />
                    <Line label="Equity risk premium" t={v.erp} />
                    <Line label="Country risk premium" t={v.country_risk_premium} />
                    <Line label="Cost of equity = rf + β × (ERP + CRP)" t={v.cost_of_equity} />
                    <Line label="Pre-tax cost of debt" t={v.cost_of_debt} />
                    <Line label="Tax rate" t={v.drivers.tax_rate} />
                    <Line label={`Gross debt (${v.currency} millions)`} t={v.gross_debt} m />
                    <Line label={`Net debt (${v.currency} millions)`} t={v.net_debt} m />
                    <Line label={`Minority interest (${v.currency} millions)`} t={v.minority_interest} m />
                    <Line label="Diluted shares (millions)" t={v.diluted_shares} m />
                    <tr className="ledger-total"><th scope="row">WACC = E/V × re + D/V × rd × (1 − t)</th><td style={NUM}>{v.wacc.display}</td></tr>
                  </tbody>
                </table>
                <p className="meta">{v.forecast.source} · valued as of {v.as_of} · hover a line for its source</p>
              </div>

              {v.sensitivity && v.sensitivity_axes && (
                <div className="panel" style={{ overflowX: "auto" }}>
                  <p className="eyebrow">Value per share ({v.currency}): WACC down, terminal growth across</p>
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
    </section>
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
export function raw(t: Tag): string {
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
