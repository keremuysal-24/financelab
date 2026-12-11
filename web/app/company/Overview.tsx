"use client";

import { apiFailure } from "@/lib/api";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

// Quick screen: one ticker in, one page out. Every number arrives from the API as a string; nothing is calculated here.
type Tag = { value: unknown; display: string | null; provenance: string; source: string | null; missing_reason: string | null };
type MoneyOut = { value: string; display: string; currency: string };
type Shown = { value: string; display: string };
type PeriodReturn = { start_date: string; end_date: string; simple: Shown; cagr: Shown };
type Range = { low: MoneyOut; high: MoneyOut; missing: number };
type TradingRange = { low: MoneyOut; low_date: string; high: MoneyOut; high_date: string; start: string; end: string };
type Year = { period_end: string; figures: Record<string, Tag>; fcff: Tag };
type Snapshot = {
  valuation: {
    ticker: string; name: string; as_of: string; history: Year[]; needs_input: string[]; date_warning: string | null;
    price: Tag; risk_free: Tag; erp: Tag; terminal_growth: Tag; beta_used: Tag; cost_of_equity: Tag; wacc: Tag;
    beta: Tag & { value: { beta: Shown; r_squared: Shown; observations: number } | null };
    dcf: Tag & { value: { value_per_share: MoneyOut; terminal_share_of_ev: Shown } | null };
  };
  return_1y: Tag & { value: PeriodReturn | null }; cagr_5y: Tag & { value: PeriodReturn | null };
  trading_range: Tag & { value: TradingRange | null };
  revenue_growth_3y: Tag; ebit_margin: Tag; reported_net_debt: Tag; net_debt_to_ebitda: Tag;
  value_range: (Tag & { value: Range | null }) | null; upside: Tag;
};

const TAG: Record<string, string> = { SOURCED: "S", CALCULATED: "C", ESTIMATED: "E", ASSUMPTION: "A" };
const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

// Inputs the filings sometimes lack; the API lists the missing ones in needs_input. Units as the API expects them.
const NEEDS: Record<string, string> = {
  price: "Share price (USD)", beta: "Beta", risk_free: "Risk-free rate (%)",
  cost_of_debt: "Pre-tax cost of debt (%) — interest expense not in the 10-K", net_debt: "Net debt (USD millions)",
  diluted_shares: "Diluted shares (millions)", start_growth: "Starting revenue growth (%)", ebit_margin: "EBIT margin (%)",
  tax_rate: "Tax rate (%)", d_and_a_pct: "D&A, % of revenue", capex_pct: "CapEx, % of revenue",
  nwc_pct_of_change: "ΔNWC, % of revenue change",
};

// Display only: a whole-dollar string to millions with exact integer (BigInt) rounding, never a float.
function millions(value: string): string {
  const n = BigInt(value.split(".")[0]);
  const million = BigInt(1000000);
  const half = n < BigInt(0) ? -million / BigInt(2) : million / BigInt(2);
  return ((n + half) / million).toLocaleString("en-US");
}

async function post(url: string, body?: object) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
  return data;
}

// One row: label, figure (or — with the reason on hover), provenance tag, and a short note.
function Row({ label, t, text, note }: { label: string; t: Tag; text?: string | null; note?: string | null }) {
  const shown = t.value === null ? "—" : (text ?? t.display ?? "—");
  return (
    <tr>
      <th scope="row">{label}</th>
      <td style={NUM} title={t.source ?? t.missing_reason ?? undefined}>{shown} <sup>{TAG[t.provenance]}</sup></td>
      <td className="meta" style={{ paddingLeft: 16, overflowWrap: "anywhere" }}>{t.value === null ? t.missing_reason : note}</td>
    </tr>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <p className="eyebrow">{title}</p>
      <table className="ledger"><tbody>{children}</tbody></table>
    </div>
  );
}

// The Overview tab: one ticker in, a one-page screen out.
export default function Overview({ ticker }: { ticker: string | null }) {
  const [s, setS] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(ticker ? "Screening…" : null);
  const [inputs, setInputs] = useState<Record<string, string>>({}); // what the visitor typed, kept across re-runs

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

  // Screen the shared ticker once, when the page loads a company (the page re-mounts this tab per ticker).
  useEffect(() => {
    if (!ticker) return;
    let live = true;
    post(`/api/companies/${encodeURIComponent(ticker)}/snapshot`)
      .then((data) => live && setS(data))
      .catch((e) => live && setError(e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message))
      .finally(() => live && setBusy(null));
    return () => { live = false; };
  }, [ticker]);

  function onRerun(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries([...new FormData(e.currentTarget)].filter(([, x]) => String(x).trim() !== "")) as Record<string, string>;
    setInputs(body);
    run("Recalculating…", async () => setS(await post(`/api/companies/${s!.valuation.ticker}/snapshot`, body)));
  }

  const v = s?.valuation;
  const last = v?.history[v.history.length - 1];
  const dcf = v?.dcf.value;
  const r1 = s?.return_1y.value;
  const r5 = s?.cagr_5y.value;
  const wk = s?.trading_range.value;
  const range = s?.value_range?.value;

  return (
    <>
      {!ticker && <p className="meta">Load a company above to screen it. The screen covers US companies (SEC 10-K); a Dutch company has the DCF and Comps tabs.</p>}
      {busy === "Screening…" && <p className="meta" role="status">Screening {ticker}…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {s && v && last && (
        <>
          <div className="panel">
            <p className="eyebrow">{v.ticker} · as of {v.as_of} · latest 10-K: fiscal year ending {last.period_end}</p>
            <h2 style={{ margin: 0 }}>{v.name}</h2>
            <p className="meta">Share price {v.price.display ?? "—"} USD <sup>{TAG[v.price.provenance]}</sup> · {v.price.source ?? v.price.missing_reason}</p>
            {v.date_warning && <p className="meta"><b>⚠ {v.date_warning}</b></p>}
          </div>

          <Section title="1 · Performance">
            <Row label="1-year total return" t={s.return_1y} text={r1?.simple.display}
              note={r1 && `${r1.start_date} → ${r1.end_date}, dividends included`} />
            <Row label="5-year return, per year (CAGR)" t={s.cagr_5y} text={r5?.cagr.display}
              note={r5 && `${r5.start_date} → ${r5.end_date}, dividends included`} />
            <Row label="52-week range, USD" t={s.trading_range} text={wk && `${wk.low.display} – ${wk.high.display}`}
              note={wk && `low ${wk.low_date}, high ${wk.high_date}; daily traded closes, not intraday`} />
            <Row label="Beta vs S&P 500" t={v.beta_used}
              note={v.beta.value && `R² ${v.beta.value.r_squared.display} over ${v.beta.value.observations} weeks; 1 = moves with the market`} />
          </Section>

          <Section title="2 · Business (10-K as filed)">
            <Row label="Revenue, USD millions" t={last.figures.revenue} text={last.figures.revenue.value === null ? null : millions(last.figures.revenue.value as string)}
              note={`fiscal year ending ${last.period_end}`} />
            <Row label="Revenue growth, 3 years per year" t={s.revenue_growth_3y} note={s.revenue_growth_3y.source} />
            <Row label="EBIT margin" t={s.ebit_margin} note="operating income ÷ revenue, latest year" />
            <Row label="Free cash flow to the firm, USD millions" t={last.fcff}
              text={last.fcff.value === null ? null : millions((last.fcff.value as MoneyOut).value)} note="EBIT × (1 − tax) + D&A − CapEx − ΔNWC" />
          </Section>

          <Section title="3 · Balance sheet">
            <Row label="Net debt, USD millions" t={s.reported_net_debt}
              text={s.reported_net_debt.value === null ? null : millions((s.reported_net_debt.value as MoneyOut).value)}
              note="debt − cash; negative means more cash than debt" />
            <Row label="Net debt ÷ EBITDA" t={s.net_debt_to_ebitda} note="years of operating profit (before D&A) to repay net debt" />
          </Section>

          <Section title="4 · Cost of capital">
            <Row label="Risk-free rate" t={v.risk_free} note="10-year US Treasury" />
            <Row label="Equity risk premium" t={v.erp} note={v.erp.source} />
            <Row label="Cost of equity = rf + β × ERP" t={v.cost_of_equity} />
            <Row label="WACC" t={v.wacc} note="the rate future cash flows are discounted at" />
          </Section>

          <div className="panel">
            <p className="eyebrow">5 · Value (DCF)</p>
            {dcf ? (
              <>
                <p className="figure">{dcf.value_per_share.display} USD</p>
                <p className="meta">
                  per share, vs price {v.price.display}: {s.upside.display} <sup>{TAG[s.upside.provenance]}</sup>
                  {range && <> · range {range.low.display}–{range.high.display} for WACC ±1pp, growth ±0.5pp{range.missing > 0 && ` (${range.missing} cells left out: growth ≥ WACC)`}</>}
                  {" "}· terminal value is {dcf.terminal_share_of_ev.display} of enterprise value
                </p>
              </>
            ) : (
              <p className="missing" role="status">Not available: {v.dcf.missing_reason}</p>
            )}
            <form className="form" onSubmit={onRerun} key={`${v.ticker}-${v.erp.display}-${v.terminal_growth.display}`}>
              <label className="field">
                Equity risk premium (%)
                <input name="erp" inputMode="decimal" autoComplete="off" defaultValue={inputs.erp} placeholder={v.erp.value === null ? "needed" : String(v.erp.display)} />
                <span className="meta" style={{ overflowWrap: "anywhere" }}>{v.erp.provenance === "SOURCED" ? v.erp.source : (v.erp.source ?? v.erp.missing_reason)}</span>
              </label>
              <label className="field">
                Terminal growth (%)
                <input name="terminal_growth" inputMode="decimal" autoComplete="off" defaultValue={inputs.terminal_growth} placeholder={String(v.terminal_growth.display)} />
                <span className="meta">{v.terminal_growth.source === "FinanceLab house assumption" ? "FinanceLab assumption" : v.terminal_growth.source}; must stay below WACC</span>
              </label>
              {Object.keys(NEEDS).filter((n) => v.needs_input.includes(n) || n in inputs).map((n) => (
                <label className="field" key={n}>
                  {NEEDS[n]}
                  <input name={n} inputMode="decimal" autoComplete="off" placeholder="needed" defaultValue={inputs[n]} required={v.needs_input.includes(n)} />
                </label>
              ))}
              <div className="form-actions">
                <button className="button" disabled={busy !== null}>{busy === "Recalculating…" ? busy : "Re-run"}</button>
              </div>
            </form>
          </div>
          <p className="meta">S sourced · C calculated · E estimated · A assumption · — missing (reason shown). Illustrative model output, not investment advice. Full model: <a href="#dcf">DCF tab</a> · how returns work: <Link href="/returns">returns</Link>.</p>
        </>
      )}
    </>
  );
}
