"use client";

import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import GuideLink from "@/components/GuideLink";
import CompanyDcf from "./CompanyDcf";
import TradingComps from "./Comps";
import { SECTIONS } from "@/lib/sections";
import { useState, ViewTransition, type FormEvent } from "react";

const HERO = SECTIONS.find((s) => s.slug === "valuation")!.hero!;

// Values arrive as strings from the API so they are never turned into floats.
type Amount = { value: string; display: string };
type Result = {
  currency: string;
  provenance: string;
  missing_reason: string | null;
  pv_fcffs: Amount[] | null;
  terminal_value: Amount | null;
  pv_terminal_value: Amount | null;
  enterprise_value: Amount | null;
  equity_value: Amount | null;
  value_per_share: Amount | null;
  terminal_share_of_ev: { value: string | null; display: string | null } | null;
};

// Placeholders are the illustrative worked example (EV 1,200, 10 per share), not company data.
const FIELDS = [
  { name: "fcffs", label: "Forecast FCFF (space-separated)", placeholder: "e.g. 110 121", wide: true },
  { name: "wacc", label: "WACC (%)", placeholder: "e.g. 10" },
  { name: "growth", label: "Terminal growth (%)", placeholder: "e.g. 0" },
  { name: "net_debt", label: "Net debt", placeholder: "e.g. 200" },
  { name: "minority_interest", label: "Minority interest", placeholder: "e.g. 0", defaultValue: "0" },
  { name: "diluted_shares", label: "Diluted shares", placeholder: "e.g. 100" },
  { name: "currency", label: "Currency (ISO)", placeholder: "USD", defaultValue: "USD", maxLength: 3 },
];

export default function ValuationPage() {
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const form = new FormData(e.currentTarget);
      const body = { ...Object.fromEntries(form), mid_year: form.has("mid_year") };
      const res = await fetch("/api/valuation/dcf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        setResult(null);
        setError(typeof data.detail === "string" ? data.detail : "Please fill in every field.");
      } else {
        setResult(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const ccy = result?.currency;
  const tvShare = Number(result?.terminal_share_of_ev?.value ?? 0); // only used for the warning threshold, never shown

  return (
    <>
    {/* slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css) */}
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
    {/* Photo: Markus Spiske on Pexels (pexels.com/photo/4651145), free under the Pexels licence */}
    <ToolHero src={HERO} title="valuation" kind="Discounted cash flow" tag="DCF" />
    <main className="tool-body tool-sheet">
      <section className="tool-intro">
        <div>
          <p className="tool-label">What it answers:</p>
          <p className="tool-summary">What is a business worth today? A DCF adds up the free cash flows it is expected to produce, each discounted back at the WACC, plus a terminal value for everything after the forecast. The bridge from enterprise value to equity, divided by diluted shares, gives a value per share. Try the mechanics on your own numbers first, then run the same model on a listed company.</p>
        </div>
        <div>
          <p className="tool-label">Inputs:</p>
          <p className="tool-list">Your FCFF, WACC and growth<br />or a US ticker (10-K, beta, rates)</p>
        </div>
        <div>
          <p className="tool-label">Output:</p>
          <p className="tool-list">Value per share vs price<br />EV-to-equity bridge<br />Sensitivity and reverse DCF<br />Trading comps vs peers</p>
        </div>
      </section>
      <p className="tool-label" id="manual-dcf-title">Manual DCF (your own cash flows):</p>
      <form className="panel form" onSubmit={onSubmit} aria-labelledby="manual-dcf-title">
        {FIELDS.map((f) => (
          <label key={f.name} className={`field${f.wide ? " field-wide" : ""}`}>
            {f.label}
            <input name={f.name} placeholder={f.placeholder} defaultValue={f.defaultValue} maxLength={f.maxLength} inputMode={f.name === "currency" || f.name === "fcffs" ? "text" : "decimal"} autoComplete="off" required />
          </label>
        ))}
        <label className="field field-check">
          <input type="checkbox" name="mid_year" />
          Mid-year discounting
        </label>
        <div className="form-actions">
          <button className="button" disabled={busy}>{busy ? "Calculating…" : "Value it"}</button>
        </div>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {result?.missing_reason && <p className="panel missing" role="status">Not available: {result.missing_reason}</p>}

      {result?.value_per_share && (
        <>
          <section className="results" aria-live="polite">
            <Figure label={`Value per share (${ccy})`} value={`${result.value_per_share.display}`} formula="(EV − net debt − minorities) / diluted shares" />
            <Figure label={`Enterprise value (${ccy})`} value={`${result.enterprise_value!.display}`} formula="Σ PV(FCFF_t) + PV(TV)" />
            <Figure label={`Equity value (${ccy})`} value={`${result.equity_value!.display}`} formula="EV − net debt − minority interest" />
            <Figure
              label="Terminal value share of EV"
              value={result.terminal_share_of_ev!.display!}
              formula="PV(TV) / EV"
              warning={tvShare > 0.75 ? "Most of the value rests on the forever-growth assumption." : undefined}
            />
          </section>

          <div className="panel">
            <p className="eyebrow">Present values ({ccy})</p>
            <table className="ledger">
              <tbody>
                {result.pv_fcffs!.map((a, i) => (
                  <tr key={i}><th scope="row">Year {i + 1} FCFF, discounted</th><td>{a.display}</td></tr>
                ))}
                <tr><th scope="row">Terminal value (end of year {result.pv_fcffs!.length}, undiscounted)</th><td>{result.terminal_value!.display}</td></tr>
                <tr><th scope="row">Terminal value, discounted</th><td>{result.pv_terminal_value!.display}</td></tr>
                <tr className="ledger-total"><th scope="row">Enterprise value</th><td>{result.enterprise_value!.display}</td></tr>
              </tbody>
            </table>
            <p className="meta">{result.provenance.toLowerCase()} · rounded for display · inputs are your assumptions</p>
          </div>
        </>
      )}

      <GuideLink to="dcf" />

      <CompanyDcf />

      <TradingComps />

      <p className="sheet-foot"><Link href="/">← All tools</Link></p>
    </main>
    </div>
    </ViewTransition>
    </>
  );
}

function Figure({ label, value, formula, warning }: { label: string; value: string; formula: string; warning?: string }) {
  return (
    <div className="panel">
      <p className="eyebrow">{label}</p>
      <p className="figure">{value}</p>
      <p className="meta">{formula}</p>
      {warning && <p className="meta"><b>⚠ {warning}</b></p>}
    </div>
  );
}
