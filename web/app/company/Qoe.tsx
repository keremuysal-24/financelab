"use client";

import { useState, type FormEvent } from "react";
import { NUM, TAG, post, type MoneyOut } from "./CompanyDcf";

// Values arrive as strings from the API so they are never turned into floats.
type T = { value: MoneyOut | null; provenance: string; source: string | null; missing_reason: string | null };
type Out = {
  ebitda: { reported: T; adjustments: { label: string; amount: T }[]; total_adjustments: MoneyOut | null; normalised: T };
  months: T[]; peg: T; closing_nwc: T; completion_adjustment: T;
};
const ADJ_ROWS = 5;
const MONTHS = 12;
// Placeholders are the illustrative worked example (Guide 3.7 and 3.8), not company data.
const ADJ_EXAMPLE = [["Restructuring (one-off)", "150"], ["Gain on sale of building", "-50"], ["Owner salary above market", "100"]];
const MONTH_EXAMPLE = (i: number) => (i < 6 ? "100" : "140");

const show = (t: T) => t.value?.display ?? "—";

// Financial due diligence: what a buyer should pay for (normalised EBITDA) and how much working capital comes with it.
export default function Qoe() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const s = (k: string) => String(f.get(k) ?? "");
    setBusy(true);
    setError(null);
    try {
      setOut(await post("/api/valuation/qoe", {
        reported_ebitda: s("reported_ebitda"), source: s("source"), currency: s("currency"), closing_nwc: s("closing_nwc"),
        adjustments: Array.from({ length: ADJ_ROWS }, (_, i) => ({ label: s(`label${i}`), amount: s(`amount${i}`) })),
        months: Array.from({ length: MONTHS }, (_, i) => s(`month${i}`)),
      }));
    } catch (err) {
      setOut(null);
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const e = out?.ebitda;
  const ccy = e?.reported.value?.currency ?? out?.peg.value?.currency;
  return (
    <section className="tool-calc" aria-labelledby="qoe-title">
      <p className="tool-label" id="qoe-title">Quality of earnings (financial due diligence):</p>
      <p className="tool-hint">
        Reported EBITDA includes items a buyer won&apos;t pay for. Add back one-off costs (+) and take out one-off income (−)
        to reach normalised EBITDA. The working capital peg is the average month-end NWC (receivables + inventory − payables);
        at closing the price moves euro for euro by how far actual NWC is from it. Type figures from the target&apos;s
        management accounts. The placeholders are an illustrative worked example, not company data.
      </p>
      <form className="panel form" onSubmit={onSubmit} aria-labelledby="qoe-title">
        <label className="field">Reported EBITDA<input name="reported_ebitda" inputMode="decimal" autoComplete="off" placeholder="e.g. 1000" /></label>
        <label className="field">Source of the reported figures<input name="source" autoComplete="off" placeholder="e.g. FY2025 management accounts" /></label>
        <label className="field">Currency (ISO)<input name="currency" defaultValue="EUR" maxLength={3} autoComplete="off" /></label>
        {Array.from({ length: ADJ_ROWS }, (_, i) => (
          <div key={i} style={{ display: "contents" }}>
            <label className="field">Adjustment {i + 1}<input name={`label${i}`} autoComplete="off" placeholder={ADJ_EXAMPLE[i] ? `e.g. ${ADJ_EXAMPLE[i][0]}` : ""} /></label>
            <label className="field">Amount (+ add back, − take out)<input name={`amount${i}`} inputMode="decimal" autoComplete="off" placeholder={ADJ_EXAMPLE[i] ? `e.g. ${ADJ_EXAMPLE[i][1]}` : ""} /></label>
            <span />
          </div>
        ))}
        {Array.from({ length: MONTHS }, (_, i) => (
          <label key={i} className="field">NWC month-end {i + 1}{i === 0 ? " (oldest)" : ""}<input name={`month${i}`} inputMode="decimal" autoComplete="off" placeholder={`e.g. ${MONTH_EXAMPLE(i)}`} /></label>
        ))}
        <label className="field">NWC at closing<input name="closing_nwc" inputMode="decimal" autoComplete="off" placeholder="e.g. 90" /></label>
        <div className="form-actions"><button className="button" disabled={busy}>{busy ? "Working…" : "Normalise"}</button></div>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {out && e && (
        <>
          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Reported to normalised EBITDA{ccy ? ` (${ccy})` : ""}</p>
            <table className="ledger">
              <tbody>
                <tr><th scope="row">Reported EBITDA</th><td style={NUM} title={e.reported.source ?? e.reported.missing_reason ?? undefined}>{show(e.reported)} <sup>{TAG[e.reported.provenance]}</sup></td></tr>
                {e.adjustments.map((a) => (
                  <tr key={a.label}><th scope="row">{a.label}</th><td style={NUM} title={a.amount.missing_reason ?? undefined}>{show(a.amount)} <sup>{TAG[a.amount.provenance]}</sup></td></tr>
                ))}
                <tr className="ledger-total"><th scope="row">= Normalised EBITDA</th><td style={NUM}><b>{show(e.normalised)}</b> <sup>{TAG[e.normalised.provenance]}</sup></td></tr>
              </tbody>
            </table>
            {e.normalised.missing_reason && <p className="missing" role="status">Not available: {e.normalised.missing_reason}</p>}
            {e.total_adjustments && <p className="meta">Total adjustments: {e.total_adjustments.display}. At a deal multiple of m, the price moves by m × this total.</p>}
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Working capital peg{ccy ? ` (${ccy})` : ""}</p>
            <table className="ledger">
              <tbody>
                <tr className="ledger-total"><th scope="row">Peg: average of {out.months.length} month-ends</th><td style={NUM}>{show(out.peg)} <sup>{TAG[out.peg.provenance]}</sup></td></tr>
                <tr><th scope="row">NWC at closing</th><td style={NUM} title={out.closing_nwc.missing_reason ?? undefined}>{show(out.closing_nwc)} <sup>{TAG[out.closing_nwc.provenance]}</sup></td></tr>
                <tr className="ledger-total"><th scope="row">= Price adjustment (closing − peg)</th><td style={NUM}><b>{show(out.completion_adjustment)}</b></td></tr>
              </tbody>
            </table>
            {out.completion_adjustment.missing_reason && <p className="missing" role="status">Not available: {out.completion_adjustment.missing_reason}</p>}
            <p className="meta">Positive: the buyer pays more, because more working capital was left in the business. Negative: the price falls. A trailing average understates what a fast-growing business needs.</p>
          </div>
          <p className="meta">S = sourced (your accounts), E = estimate (your judgment), C = calculated. Not investment advice.</p>
        </>
      )}
    </section>
  );
}
