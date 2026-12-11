"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Effect = { sector: string; allocation: Shown; selection: Shown; interaction: Shown; effect: Shown };
type Result = {
  sectors: Effect[]; allocation: Shown; selection: Shown; interaction: Shown;
  portfolio_return: Shown; benchmark_return: Shown; active_return: Shown; reconciles: boolean;
};
type Out = { value: Result | null; missing_reason: string | null };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16, textAlign: "right" } as const;
// globals.css has no textarea style yet, so this mirrors .tool-field input (as in Rebalance).
const AREA = { width: 420, font: "inherit", fontSize: 16, color: "#111111", background: "transparent", border: 0, borderBottom: "1px solid #111111", padding: "6px 0", resize: "vertical" } as const;

// Brinson attribution: where the active return came from, sector by sector (Guide 8.9b).
export default function Attribution() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const typed = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/portfolio/attribution", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(typed),
      });
      const data = await res.json();
      setOut(res.ok ? data : null);
      // the portfolio page's monthly report picks up the last inputs that worked
      if (res.ok) sessionStorage.setItem("report:attribution", JSON.stringify(typed));
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const r = out?.value;
  return (
    <section className="tool-calc" aria-labelledby="attribution-title">
      <p className="tool-label" id="attribution-title">Performance attribution (Brinson):</p>
      <p className="tool-hint">
        Split one period&apos;s active return into allocation (being in the right sectors), selection (picking better
        stocks within them) and interaction. Type one sector per line as &ldquo;sector, portfolio weight %, portfolio
        return %, benchmark weight %, benchmark return %&rdquo;; weights are at the start of the period and each set must
        sum to 100. The placeholder is illustrative.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Sectors
          <textarea name="rows" rows={4} style={AREA} placeholder={"Tech, 60, 10, 50, 8\nEnergy, 40, 2, 50, 4"} required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.missing_reason && <p className="tool-missing" role="status">Not available: {out.missing_reason}</p>}

      {r && (
        <div aria-live="polite">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Sector</th><td style={NUM}><b>Allocation</b></td><td style={NUM}><b>Selection</b></td>
                <td style={NUM}><b>Interaction</b></td><td style={NUM}><b>Total</b></td>
              </tr>
            </thead>
            <tbody>
              {r.sectors.map((s) => (
                <tr key={s.sector}>
                  <th scope="row">{s.sector}</th><td style={NUM}>{s.allocation.display}</td><td style={NUM}>{s.selection.display}</td>
                  <td style={NUM}>{s.interaction.display}</td><td style={NUM}>{s.effect.display}</td>
                </tr>
              ))}
              <tr className="ledger-total">
                <th scope="row">Total</th><td style={NUM}>{r.allocation.display}</td><td style={NUM}>{r.selection.display}</td>
                <td style={NUM}>{r.interaction.display}</td><td style={NUM}><b>{r.active_return.display}</b></td>
              </tr>
            </tbody>
          </table>
          <p className="tool-meta">
            Portfolio {r.portfolio_return.display} − benchmark {r.benchmark_return.display} = active {r.active_return.display} ·{" "}
            {r.reconciles ? "✓ the effects add up to the active return" : <b>⚠ the effects don&apos;t add up to the active return</b>} ·
            one period only; months can&apos;t simply be added
          </p>
        </div>
      )}
    </section>
  );
}
