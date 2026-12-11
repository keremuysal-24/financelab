"use client";

import { apiFailure } from "@/lib/api";
import { useState, type FormEvent, type MouseEvent } from "react";
import KeyRates, { type CurveRisk } from "./KeyRates";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Money = Shown & { currency: string };
type Shocked = { rate_shock: Shown; assets: Money; liabilities: Money; funding_ratio: Shown };
type Funding = { liabilities: Money; funding_ratio: Shown; liability_duration: Shown; hedge_ratio: Shown; shocked: Shocked[] };
type Out = { value: Funding | null; missing_reason: string | null };
type CurveOut = { curve_date: string; source: string; funding: Out };
type TwistFunding = { scenario: string; assets: Money; liabilities: Money; funding_ratio: Shown; funding_change: Shown };
type Risk = { liabilities: { value: CurveRisk | null }; twists: { value: TwistFunding[] | null; missing_reason: string | null } };

// Placeholders are an illustrative fund, not real data.
const FIELDS = [
  { name: "assets", label: "Assets", placeholder: "e.g. 1100" },
  { name: "asset_duration", label: "Asset modified duration (years)", placeholder: "e.g. 5" },
  { name: "payment", label: "Pension paid a year", placeholder: "e.g. 50" },
  { name: "years", label: "Years of payments", placeholder: "e.g. 30" },
  { name: "rate", label: "Flat discount rate (%)", placeholder: "e.g. 2.5", optional: true },
  { name: "currency", label: "Currency (ISO)", placeholder: "EUR", defaultValue: "EUR" },
];

const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

// What the form can't send to the API as it stands, or null.
const problem = (form: Record<string, string>) =>
  form.discount !== "curve" && !form.rate.trim() ? "Type a flat discount rate, or discount on the euro curve."
  : form.discount === "curve" && form.currency.trim().toUpperCase() !== "EUR" ? "The euro curve discounts euro liabilities only: set the currency to EUR."
  : null;

// The pension fund's view: are the promised pensions covered, and what does a rate move do to that cover?
export default function PensionFunding() {
  const [out, setOut] = useState<Out | null>(null);
  const [curve, setCurve] = useState<{ date: string; source: string } | null>(null);
  const [risk, setRisk] = useState<Risk | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const onCurve = form.discount === "curve";
    setError(problem(form));
    if (problem(form)) return;
    setBusy(true);
    try {
      const query = new URLSearchParams(form);
      const [res, riskRes] = await Promise.all([
        fetch(`/api/portfolio/${onCurve ? "funding-curve" : "funding"}?${query}`),
        fetch(`/api/portfolio/funding-curve-risk?${query}`),
      ]);
      const data = await res.json();
      setRisk(riskRes.ok ? await riskRes.json() : null);
      if (!res.ok) {
        setOut(null);
        setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
      } else {
        setOut(onCurve ? (data as CurveOut).funding : data);
        setCurve(onCurve ? { date: data.curve_date, source: data.source } : null);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  // Rebuilt from the form as it stands, so the sheet matches what "Calculate" would show.
  async function onDownload(e: MouseEvent<HTMLButtonElement>) {
    const form = Object.fromEntries(new FormData(e.currentTarget.form!)) as Record<string, string>;
    setError(problem(form));
    if (problem(form)) return;
    setBusy(true);
    try {
      const res = await fetch(`/api/portfolio/funding.xlsx?${new URLSearchParams(form)}`);
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "funding-ratio.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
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
            <input name={x.name} placeholder={x.placeholder} defaultValue={x.defaultValue} inputMode={x.name === "currency" ? "text" : "decimal"} autoComplete="off" required={!x.optional} />
          </label>
        ))}
        <label className="tool-field">
          Discount at
          <select name="discount" defaultValue="flat">
            <option value="flat">The flat rate</option>
            <option value="curve">ECB euro AAA curve</option>
          </select>
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
        <button type="button" className="tool-button" onClick={onDownload} disabled={busy}>Download Excel</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.missing_reason && <p className="tool-missing" role="status">Not available: {out.missing_reason}</p>}

      {f && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="Funding ratio" value={f.funding_ratio.display} formula="assets / PV(liabilities)" />
            <Figure label={`Liabilities, PV (${f.liabilities.currency})`} value={f.liabilities.display} formula={curve ? "Σ payment / (1 + z_t)^t, z_t from the curve" : "Σ payment / (1 + r)^t"} />
            <Figure label="Liability duration" value={f.liability_duration.display} formula={curve ? "modified: Σ t·C / (1 + z_t)^(t+1) / PV" : "modified: Σ t·PV_t / PV / (1 + r)"} />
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
          {risk?.liabilities.value && <KeyRates risk={risk.liabilities.value} label="Where the liabilities sit" />}
          {risk?.twists.value && (
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Curve scenario</th><td style={NUM}><b>Assets</b></td><td style={NUM}><b>Liabilities</b></td>
                  <td style={NUM}><b>Funding ratio</b></td><td style={NUM}><b>Change</b></td>
                </tr>
              </thead>
              <tbody>
                {risk.twists.value.map((t) => (
                  <tr key={t.scenario}>
                    <th scope="row">{t.scenario}</th>
                    <td style={NUM}>{t.assets.display}</td><td style={NUM}>{t.liabilities.display}</td>
                    <td style={NUM}><b>{t.funding_ratio.display}</b></td><td style={NUM}>{t.funding_change.display}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {risk?.twists.value && (
            <p className="tool-meta">
              Steepener: −50 bp at 2y rising to +50 bp at 30y; flattener the reverse (illustrative, not DNB&rsquo;s shocks).
              The assets have no cash flows here, so they move as one bond of their duration: by the curve&rsquo;s shift
              at that maturity. Matching the total duration still leaves the funding ratio exposed to twists.
            </p>
          )}
          <p className="tool-meta">
            {curve ? `Discounted on the ECB curve of ${curve.date}: ${curve.source}. Shocks move the whole curve. ` : ""}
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
