"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Money = Shown & { currency: string };
type Position = { name: string; value: Money; weight: Shown; target: Shown; drift: Shown; outside_band: boolean; trade: Money };
type Result = { total: Money; band: Shown; rebalance_needed: boolean; positions: Position[]; turnover: Shown; trade_check: Money };
type Out = { value: Result | null; missing_reason: string | null };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16, textAlign: "right" } as const;
// globals.css has no textarea style yet, so this mirrors .tool-field input.
const AREA = { width: 320, font: "inherit", fontSize: 16, color: "#111111", background: "transparent", border: 0, borderBottom: "1px solid #111111", padding: "6px 0", resize: "vertical" } as const;

// Strategic asset mix with tolerance bands: how pension funds and asset managers decide when to trade back to target.
export default function Rebalance() {
  const [out, setOut] = useState<Out | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/portfolio/rebalance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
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

  const r = out?.value;
  const band = r?.band.display.replace("+", "");  // "+5.0 pp" reads as a ± band here

  return (
    <section className="tool-calc" aria-labelledby="rebalance-title">
      <p className="tool-label" id="rebalance-title">Rebalancing: drift from the target mix:</p>
      <p className="tool-hint">
        Markets move the mix away from its target. A band (say ±5 points) says how far a holding may drift before you trade
        it all back to target. Wider bands mean less trading cost but more drift. Type one holding per line as
        &ldquo;name, value, target %&rdquo;; the placeholder is an illustrative 60/40 mix.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Holdings (name, value, target %)
          <textarea name="holdings" rows={4} style={AREA} placeholder={"Equities, 70, 60\nBonds, 30, 40"} required />
        </label>
        <label className="tool-field">
          Band (± points)
          <input name="band" defaultValue="5" inputMode="decimal" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Currency (ISO)
          <input name="currency" defaultValue="EUR" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {out?.missing_reason && <p className="tool-missing" role="status">Not available: {out.missing_reason}</p>}

      {r && (
        <>
          <div className="tool-results" aria-live="polite">
            <div>
              <p className="tool-label">Decision</p>
              <p className="tool-figure">{r.rebalance_needed ? "Rebalance" : "Hold"}</p>
              <p className="tool-meta">{r.rebalance_needed ? `a holding drifted more than ±${band}` : `every holding within ±${band}`}</p>
            </div>
            <div>
              <p className="tool-label">Turnover to target</p>
              <p className="tool-figure">{r.turnover.display}</p>
              <p className="tool-meta">sum of buys / total</p>
            </div>
            <div>
              <p className="tool-label">Total ({r.total.currency})</p>
              <p className="tool-figure">{r.total.display}</p>
              <p className="tool-meta">Σ values</p>
            </div>
          </div>
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Holding</th><td style={NUM}><b>Value</b></td><td style={NUM}><b>Weight</b></td>
                <td style={NUM}><b>Target</b></td><td style={NUM}><b>Drift</b></td><td style={NUM}><b>Trade to target</b></td>
              </tr>
            </thead>
            <tbody>
              {r.positions.map((p) => (
                <tr key={p.name}>
                  <th scope="row">{p.name}</th>
                  <td style={NUM}>{p.value.display}</td><td style={NUM}>{p.weight.display}</td><td style={NUM}>{p.target.display}</td>
                  <td style={NUM}>{p.outside_band ? <b>{p.drift.display} (outside band)</b> : p.drift.display}</td>
                  <td style={NUM}>{p.trade.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="tool-meta">
            Positive trades buy, negative sell; they sum to {r.trade_check.display}. Before trading costs and taxes.
            Calculated from your inputs; not advice.
          </p>
        </>
      )}
    </section>
  );
}
