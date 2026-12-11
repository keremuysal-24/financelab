"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Money = Shown & { currency: string };
type Outcome = { scenario: string; equities: Money; bonds: Money; assets: Money; liabilities: Money; funding_ratio: Shown; funding_change: Shown };
type Out = { value: Outcome[] | null; missing_reason: string | null };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16, textAlign: "right" } as const;
const FUND: [string, string, string][] = [
  ["equities", "Equities", "e.g. 60"], ["usd_share", "of which in USD, unhedged (%)", "e.g. 50"], ["bonds", "Bonds", "e.g. 40"],
  ["bond_duration", "Bond duration (years)", "e.g. 5"], ["payment", "Pension payment per year", "e.g. 110"],
  ["years", "Years of payments", "e.g. 1"], ["rate", "Discount rate (%)", "e.g. 10"],
];
const SHOCKS: [string, string, string][] = [
  ["equity_shock", "Equity shock (%)", "-30"], ["rate_shock", "Rate shock (bp, parallel)", "-100"], ["eurusd_shock", "EUR/USD change (%)", "10"],
];

// Stress test: instantaneous shocks to a fund and its pension liabilities (Guide 8.8b).
export default function StressTest() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const typed = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/portfolio/stress", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(typed),
      });
      const data = await res.json();
      setOut(res.ok ? data : null);
      // the portfolio page's monthly report picks up the last inputs that worked
      if (res.ok) sessionStorage.setItem("report:stress", JSON.stringify(typed));
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const rows = out?.value;
  return (
    <section className="tool-calc" aria-labelledby="stress-title">
      <p className="tool-label" id="stress-title">Stress scenarios:</p>
      <p className="tool-hint">
        What one bad day does to a pension fund: equities fall, rates move in parallel and the dollar changes, all at once
        and with no time to react. Liabilities are repriced on the shifted rate; bonds move by their duration. Each shock
        is also shown alone, so you see which risk dominates. The shock values are your assumptions; the ones filled in
        are only a starting point.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        {FUND.map(([name, label, ph]) => (
          <label className="tool-field" key={name}>{label}<input name={name} placeholder={ph} inputMode="decimal" autoComplete="off" required /></label>
        ))}
        {SHOCKS.map(([name, label, dv]) => (
          <label className="tool-field" key={name}>{label}<input name={name} defaultValue={dv} inputMode="decimal" autoComplete="off" required /></label>
        ))}
        <label className="tool-field">Currency (ISO)<input name="currency" defaultValue="EUR" autoComplete="off" required /></label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Stress"}</button>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.missing_reason && <p className="tool-missing" role="status">Not available: {out.missing_reason}</p>}
      {rows && (
        <div aria-live="polite">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Scenario</th><td style={NUM}><b>Equities</b></td><td style={NUM}><b>Bonds</b></td><td style={NUM}><b>Assets</b></td>
                <td style={NUM}><b>Liabilities</b></td><td style={NUM}><b>Funding ratio</b></td><td style={NUM}><b>Change</b></td>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => (
                <tr key={o.scenario} className={o.scenario === "combined" ? "ledger-total" : undefined}>
                  <th scope="row">{o.scenario}</th><td style={NUM}>{o.equities.display}</td><td style={NUM}>{o.bonds.display}</td>
                  <td style={NUM}>{o.assets.display}</td><td style={NUM}>{o.liabilities.display}</td>
                  <td style={NUM}>{o.scenario === "combined" ? <b>{o.funding_ratio.display}</b> : o.funding_ratio.display}</td>
                  <td style={NUM}>{o.scenario === "base" ? "—" : o.funding_change.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            Amounts in {rows[0].assets.currency} · the shocks combine multiplicatively, so the combined change isn&apos;t the
            sum of the single ones · no convexity on bonds, no curve twists, no credit or longevity shocks · illustrative
            model output from your assumptions
          </p>
        </div>
      )}
    </section>
  );
}
