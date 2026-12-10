"use client";

import { useState, type FormEvent } from "react";
import KeyRates, { type CurveRisk } from "./KeyRates";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Shock = { rate_shock: Shown; price_per_100: Shown; price_change: Shown; duration_only: Shown; with_convexity: Shown };
type Bond = {
  price_per_100: Shown; ytm: Shown; macaulay: Shown; modified: Shown; convexity: Shown; dv01: Shown; shocked: Shock[];
};
type Twist = { scenario: string; repriced: Shown; value_change: Shown; estimate: Shown };
type Out = {
  discounting: "yield" | "curve"; curve_date: string | null; source: string | null;
  bond: { value: Bond | null; missing_reason: string | null };
  curve_risk: { value: (CurveRisk & { twists: Twist[] }) | null; missing_reason: string | null };
};

const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;

// The fixed-income desk's first question about any bond: what is it worth, and how much does a rate move hurt it?
export default function BondPricing() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/bond?${params}`);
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

  const b = out?.bond.value;

  return (
    <section className="tool-calc" aria-labelledby="bond-title">
      <p className="tool-label" id="bond-title">Bond: price, yield and duration:</p>
      <p className="tool-hint">
        A bond&rsquo;s price is its coupons and final repayment, discounted. Duration says how far the price falls when
        yields rise; convexity corrects duration for bigger moves. Annual coupons, as Bunds and Dutch DSLs pay, priced on
        a coupon date per 100 of face value. Leave the yield blank to discount each year on the ECB euro AAA curve.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Coupon (%)
          <input name="coupon" placeholder="e.g. 2.5" inputMode="decimal" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Years to maturity
          <input name="years" placeholder="e.g. 10" inputMode="numeric" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Yield (%), blank = ECB curve
          <input name="ytm" placeholder="e.g. 3" inputMode="decimal" autoComplete="off" />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.bond.missing_reason && <p className="tool-missing" role="status">Not available: {out.bond.missing_reason}</p>}

      {b && out && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="Price per 100" value={b.price_per_100.display} formula={out.discounting === "curve" ? "Σ CF_t / (1 + z_t)^t" : "Σ CF_t / (1 + y)^t"} />
            <Figure label="Yield to maturity" value={b.ytm.display} formula={out.discounting === "curve" ? "the one y that gives this price" : "your input"} />
            <Figure label="Duration" value={b.modified.display} formula={`modified; Macaulay ${b.macaulay.display}`} />
            <Figure label="Convexity" value={b.convexity.display} formula={`DV01 ${b.dv01.display} per 100 for 1 bp`} />
          </div>
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Yields move</th><td style={NUM}><b>Price</b></td><td style={NUM}><b>Exact change</b></td>
                <td style={NUM}><b>Duration only</b></td><td style={NUM}><b>+ convexity</b></td>
              </tr>
            </thead>
            <tbody>
              {b.shocked.map((s) => (
                <tr key={s.rate_shock.value}>
                  <th scope="row">{s.rate_shock.display}</th>
                  <td style={NUM}>{s.price_per_100.display}</td><td style={NUM}><b>{s.price_change.display}</b></td>
                  <td style={NUM}>{s.duration_only.display}</td><td style={NUM}>{s.with_convexity.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {out.curve_risk.value && (
            <>
              <KeyRates risk={out.curve_risk.value} label="Where the duration sits" />
              <table className="ledger">
                <thead>
                  <tr>
                    <th scope="col">Curve scenario</th><td style={NUM}><b>Price</b></td><td style={NUM}><b>Exact change</b></td>
                    <td style={NUM}><b>Key-rate estimate</b></td>
                  </tr>
                </thead>
                <tbody>
                  {out.curve_risk.value.twists.map((t) => (
                    <tr key={t.scenario}>
                      <th scope="row">{t.scenario}</th>
                      <td style={NUM}>{t.repriced.display}</td><td style={NUM}><b>{t.value_change.display}</b></td>
                      <td style={NUM}>{t.estimate.display}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          <p className="tool-meta">
            Key-rate durations split the duration over the 2, 5, 10, 20 and 30-year points of the curve. Steepener: −50 bp
            at 2y rising to +50 bp at 30y; flattener the reverse (illustrative scenarios, not regulatory shocks).
          </p>
          <p className="tool-meta">
            {out.discounting === "curve"
              ? `Discounted on the ECB curve of ${out.curve_date}: ${out.source}. Shocks move the whole curve in parallel. `
              : "Discounted at your yield (an assumption). "}
            Exact = the bond re-priced; the other two columns are the duration approximations. No accrued interest, no
            credit risk. Calculated, not advice.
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
