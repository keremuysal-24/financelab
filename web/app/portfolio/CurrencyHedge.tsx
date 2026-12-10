"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Leg = { cumulative: Shown; annualised: Shown; volatility: Shown };
type Comparison = { months: number; start: string; end: string; local: Leg; unhedged: Leg; hedged: Leg; currency_effect: Shown; hedge_carry: Shown };
type Report = { symbol: string; comparison: { value: Comparison | null; missing_reason: string | null }; sources: string[]; notes: string[]; warnings: string[] };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16, textAlign: "right" } as const;
const LEGS = [
  ["local", "In dollars (a US investor)"],
  ["unhedged", "In euros, unhedged"],
  ["hedged", "In euros, hedged monthly"],
] as const;

// The euro investor's question on every US holding: keep the dollar risk, or hedge it and pay (or earn) the rate gap?
export default function CurrencyHedge() {
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/portfolio/hedging", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
      const data = await res.json();
      setR(res.ok ? data : null);
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const c = r?.comparison.value;

  return (
    <section className="tool-calc" aria-labelledby="hedge-title">
      <p className="tool-label" id="hedge-title">Euro investor: currency-hedged vs unhedged:</p>
      <p className="tool-hint">
        A Dutch investor in a US share earns the share&rsquo;s return and the dollar&rsquo;s move against the euro. A
        currency hedge sells the dollars forward each month: the dollar risk goes, and the investor earns the gap between
        euro and dollar interest rates instead (a cost when dollar rates are higher). Last 5 years of monthly returns.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          US ticker
          <input name="symbol" placeholder="e.g. MSFT" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Loading…" : "Compare"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {r?.comparison.missing_reason && <p className="tool-missing" role="status">Not available: {r.comparison.missing_reason}</p>}

      {r && c && (
        <>
          <div className="tool-results" aria-live="polite">
            <div>
              <p className="tool-label">Currency effect</p>
              <p className="tool-figure">{c.currency_effect.display}</p>
              <p className="tool-meta">unhedged − dollar return, a year</p>
            </div>
            <div>
              <p className="tool-label">Hedge carry</p>
              <p className="tool-figure">{c.hedge_carry.display}</p>
              <p className="tool-meta">(1 + i_EUR) / (1 + i_USD) − 1, a year</p>
            </div>
          </div>
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">{r.symbol}, {c.start.slice(0, 7)} to {c.end.slice(0, 7)} ({c.months} months)</th>
                <td style={NUM}><b>Cumulative</b></td><td style={NUM}><b>A year</b></td><td style={NUM}><b>Volatility</b></td>
              </tr>
            </thead>
            <tbody>
              {LEGS.map(([key, label]) => (
                <tr key={key}>
                  <th scope="row">{label}</th>
                  <td style={NUM}>{c[key].cumulative.display}</td><td style={NUM}>{c[key].annualised.display}</td>
                  <td style={NUM}>{c[key].volatility.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            Unhedged = (1 + R) × S₀/S₁ − 1; hedged = (1 + i_EUR)/(1 + i_USD) + R × S₀/S₁ − 1, with S in dollars per euro.
            Only the month&rsquo;s gain stays exposed to the dollar. Before hedging costs. {r.notes.join(" ")}
          </p>
          <p className="tool-meta">{r.sources.join(" · ")}</p>
          {r.warnings.map((w) => <p key={w} className="tool-meta">{w}</p>)}
        </>
      )}
    </section>
  );
}
