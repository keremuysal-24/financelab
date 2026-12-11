"use client";

import { apiFailure } from "@/lib/api";
import { useState, type FormEvent, type MouseEvent } from "react";
import { NUM } from "./CompanyDcf";

// Values arrive as strings from the API so they are never turned into floats.
type Money = { value: string; display: string; currency: string };
type Shown = { value: string; display: string };
type Tag = { value: string | null; display: string | null; missing_reason: string | null };
type Year = { ebitda: Money; interest: Money; free_cash_flow: Money; net_debt: Money; deductible_interest: Money; carried_forward: Money };
type Result = {
  entry_ev: Money; entry_debt: Money; entry_equity: Money; years: Year[]; exit_ev: Money; exit_equity: Money;
  moic: Shown; irr: Shown; equity_gain: Money; from_ebitda_growth: Money; from_multiple: Money; from_deleveraging: Money; bridge_check: Money; wiped_out: boolean;
};
type Out = { result: { value: Result | null; missing_reason: string | null }; irr_grid: Tag[][]; entry_multiples: string[]; exit_multiples: string[] };

// Placeholders are the illustrative worked example (MOIC 1.45x, IRR 20.5%), not company data.
const FIELDS = [
  { name: "entry_ebitda", label: "Entry EBITDA", placeholder: "e.g. 100" },
  { name: "entry_multiple", label: "Entry multiple (x EBITDA)", placeholder: "e.g. 10" },
  { name: "leverage", label: "Debt at entry (x EBITDA)", placeholder: "e.g. 5" },
  { name: "interest_rate", label: "Interest rate (%)", placeholder: "e.g. 10" },
  { name: "ebitda_growth", label: "EBITDA growth (% a year)", placeholder: "e.g. 10" },
  { name: "cash_conversion", label: "Cash conversion (% of EBITDA)", placeholder: "e.g. 50" },
  { name: "tax_rate", label: "Tax rate (%)", placeholder: "e.g. 25.8", defaultValue: "25.8" },
  { name: "exit_multiple", label: "Exit multiple (x EBITDA)", placeholder: "e.g. 10" },
  { name: "interest_cap", label: "Interest deduction cap (% of EBITDA)", placeholder: "blank = none", defaultValue: "24.5", optional: true },
  { name: "years", label: "Holding period (years)", placeholder: "e.g. 5", defaultValue: "5" },
  { name: "currency", label: "Currency (ISO)", placeholder: "EUR", defaultValue: "EUR", maxLength: 3 },
];

// The PE view: what a fund earns from buying with debt, paying it down from cash flow and selling.
export default function Lbo() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/valuation/lbo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
      const data = await res.json();
      if (!res.ok) {
        setOut(null);
        setError(typeof data.detail === "string" ? data.detail : "Please fill in every field.");
      } else {
        setOut(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  // Rebuilt from the form as it stands, so the file matches what "Run the LBO" would show.
  async function onDownload(e: MouseEvent<HTMLButtonElement>) {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/valuation/lbo.xlsx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget.form!))),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "lbo-model.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const r = out?.result.value;
  const ccy = r?.entry_ev.currency;

  return (
    <section className="tool-calc" aria-labelledby="lbo-title">
      <p className="tool-label" id="lbo-title">Leveraged buyout (private equity returns):</p>
      <p className="tool-hint">
        A fund buys the company at an entry multiple, funds part of the price with debt, uses every euro of cash flow to
        repay that debt and sells after a few years. Every input is your assumption. The placeholders are an illustrative
        worked example, not company data; 25.8% is the Dutch corporate income tax rate on profit above €200,000 (Belastingdienst, 2023–2026; check the year you model). The 24.5% interest cap is the Dutch earnings-stripping rule
        (art. 15b Wet Vpb, years from 1 January 2025; Belastingdienst, checked 10 December 2026): net interest is deductible up
        to 24.5% of tax EBITDA, the rest carries forward. Clear it to deduct all interest.
      </p>
      <form className="panel form" onSubmit={onSubmit} aria-labelledby="lbo-title">
        {FIELDS.map((f) => (
          <label key={f.name} className="field">
            {f.label}
            <input name={f.name} placeholder={f.placeholder} defaultValue={f.defaultValue} maxLength={f.maxLength} inputMode={f.name === "currency" ? "text" : "decimal"} autoComplete="off" required={!f.optional} />
          </label>
        ))}
        <div className="form-actions">
          <button className="button" disabled={busy}>{busy ? "Working…" : "Run the LBO"}</button>
          <button type="button" className="button" style={{ marginLeft: 8 }} disabled={busy} onClick={onDownload}>Download Excel model</button>
        </div>
      </form>

      {error && <p className="error" role="alert">{error}</p>}
      {out?.result.missing_reason && <p className="panel missing" role="status">Not available: {out.result.missing_reason}</p>}

      {r && (
        <>
          <section className="results" aria-live="polite">
            <Figure label="IRR" value={r.irr.display} formula="MOIC^(1/N) − 1 (one payout at exit)" />
            <Figure label="MOIC" value={r.moic.display} formula="exit equity / entry equity" />
            <Figure label={`Equity in (${ccy})`} value={r.entry_equity.display} formula="entry EV − debt" />
            <Figure label={`Equity out (${ccy})`} value={r.exit_equity.display} formula="exit multiple × EBITDA_N − net debt_N, floored at 0" />
          </section>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Debt paydown ({ccy})</p>
            <table className="ledger">
              <thead>
                <tr><th scope="col">Year</th><td style={NUM}><b>0</b></td>{r.years.map((_, i) => <td style={NUM} key={i}><b>{i + 1}</b></td>)}</tr>
              </thead>
              <tbody>
                <tr><th scope="row">EBITDA</th><td style={NUM}>—</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.ebitda.display}</td>)}</tr>
                <tr><th scope="row">Interest (before tax)</th><td style={NUM}>—</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.interest.display}</td>)}</tr>
                <tr><th scope="row">Deductible interest</th><td style={NUM}>—</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.deductible_interest.display}</td>)}</tr>
                <tr><th scope="row">Interest carried forward</th><td style={NUM}>—</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.carried_forward.display}</td>)}</tr>
                <tr><th scope="row">Cash to repay debt</th><td style={NUM}>—</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.free_cash_flow.display}</td>)}</tr>
                <tr className="ledger-total"><th scope="row">Net debt, closing</th><td style={NUM}>{r.entry_debt.display}</td>{r.years.map((y, i) => <td style={NUM} key={i}>{y.net_debt.display}</td>)}</tr>
              </tbody>
            </table>
            <p className="meta">Cash = conversion × EBITDA − interest + tax × deductible interest; deductible = min(interest + carried, cap × EBITDA). Interest on the opening balance. Negative net debt is a cash pile.</p>
          </div>

          <div className="panel">
            <p className="eyebrow">Where the equity gain comes from ({ccy})</p>
            <table className="ledger">
              <tbody>
                <tr><th scope="row">EBITDA growth: (EBITDA_N − EBITDA_0) × entry multiple</th><td style={NUM}>{r.from_ebitda_growth.display}</td></tr>
                <tr><th scope="row">Multiple expansion: (exit − entry multiple) × EBITDA_N</th><td style={NUM}>{r.from_multiple.display}</td></tr>
                <tr><th scope="row">Deleveraging: net debt_0 − net debt_N</th><td style={NUM}>{r.from_deleveraging.display}</td></tr>
                <tr className="ledger-total"><th scope="row">Equity gain: equity out − equity in</th><td style={NUM}>{r.equity_gain.display}</td></tr>
              </tbody>
            </table>
            <p className="meta">
              Check: parts − gain = {r.bridge_check.display}
              {r.wiped_out && " (not zero because the equity was wiped out: the fund cannot lose more than it put in)"}.
              A deal that only works through multiple expansion is a bet on the market, not on the company.
            </p>
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">IRR: entry multiple down, exit multiple across</p>
            <table className="ledger">
              <thead><tr><th scope="col">In \ out</th>{out!.exit_multiples.map((m) => <td style={NUM} key={m}><b>{m}x</b></td>)}</tr></thead>
              <tbody>
                {out!.irr_grid.map((row, i) => (
                  <tr key={i}>
                    <th scope="row">{out!.entry_multiples[i]}x</th>
                    {row.map((c, j) => (
                      <td style={NUM} key={j} title={c.missing_reason ?? undefined}>
                        {i === 2 && j === 2 ? <b>{c.display}</b> : (c.display ?? "—")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="meta">Centre cell = your inputs. — means the debt is at least the price, so there is no equity cheque. Debt stays at your leverage × EBITDA in every cell.</p>
          </div>
          <p className="meta">Calculated from your assumptions; leaves out fees, dividends during the hold and separate debt tranches. Not investment advice.</p>
        </>
      )}
    </section>
  );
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
