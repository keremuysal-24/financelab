"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Money = Shown & { currency: string };
type Shocked = { rate_shock: Shown; assets: Money; liabilities: Money; funding_ratio: Shown };
type Funding = { liabilities: Money; funding_ratio: Shown; liability_duration: Shown; hedge_ratio: Shown; shocked: Shocked[] };
type Out = { value: Funding | null; missing_reason: string | null };

// Placeholders are an illustrative fund, not real data.
const FIELDS = [
  { name: "assets", label: "Assets", placeholder: "e.g. 1100" },
  { name: "asset_duration", label: "Asset modified duration (years)", placeholder: "e.g. 5" },
  { name: "payment", label: "Pension paid a year", placeholder: "e.g. 50" },
  { name: "years", label: "Years of payments", placeholder: "e.g. 30" },
  { name: "rate", label: "Discount rate (%)", placeholder: "e.g. 2.5" },
  { name: "currency", label: "Currency (ISO)", placeholder: "EUR", defaultValue: "EUR" },
];

const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

// The pension fund's view: are the promised pensions covered, and what does a rate move do to that cover?
export default function PensionFunding() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/funding?${params}`);
      const data = await res.json();
      if (!res.ok) {
        setOut(null);
        setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
      } else {
        setOut(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const f = out?.value;

  return (
    <section className="tool-calc" aria-labelledby="funding-title">
      <p className="tool-label" id="funding-title">Pension fund: funding ratio and interest rates:</p>
      <p className="tool-hint">
        A pension fund promises payments far into the future. Their value today depends on the interest rate: when rates
        fall, the promises cost more and the funding ratio (dekkingsgraad) drops, unless the assets rise with them. Every
        input is your assumption and the placeholders are an illustrative fund; real Dutch funds discount at the curve DNB
        publishes, not one flat rate.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        {FIELDS.map((x) => (
          <label key={x.name} className="tool-field">
            {x.label}
            <input name={x.name} placeholder={x.placeholder} defaultValue={x.defaultValue} inputMode={x.name === "currency" ? "text" : "decimal"} autoComplete="off" required />
          </label>
        ))}
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.missing_reason && <p className="tool-missing" role="status">Not available: {out.missing_reason}</p>}

      {f && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="Funding ratio" value={f.funding_ratio.display} formula="assets / PV(liabilities)" />
            <Figure label={`Liabilities, PV (${f.liabilities.currency})`} value={f.liabilities.display} formula="Σ payment / (1 + r)^t" />
            <Figure label="Liability duration" value={f.liability_duration.display} formula="modified: Σ t·PV_t / PV / (1 + r)" />
            <Figure label="Interest-rate hedge" value={f.hedge_ratio.display} formula="(assets × D_A) / (PV_L × D_mod,L)" />
          </div>
          <table className="ledger">
            <thead>
              <tr><th scope="col">Rates move</th><td style={NUM}><b>Assets</b></td><td style={NUM}><b>Liabilities</b></td><td style={NUM}><b>Funding ratio</b></td></tr>
            </thead>
            <tbody>
              {f.shocked.map((s) => (
                <tr key={s.rate_shock.value}>
                  <th scope="row">{s.rate_shock.value === "0" ? "No change" : s.rate_shock.display}</th>
                  <td style={NUM}>{s.assets.display}</td><td style={NUM}>{s.liabilities.display}</td>
                  <td style={NUM}>{s.rate_shock.value === "0" ? <b>{s.funding_ratio.display}</b> : s.funding_ratio.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            Liabilities are re-priced exactly at each rate; assets move by their duration only (first order). A hedge below
            100% means falling rates hurt the funding ratio. Calculated from your assumptions; not advice.
          </p>
        </>
      )}
    </section>
  );
}

function Figure({ label, value, formula }: { label: string; value: string; formula: string }) {
  return (
    <div>
      <p className="tool-label">{label}</p>
      <p className="tool-figure">{value}</p>
      <p className="tool-meta">{formula}</p>
    </div>
  );
}
