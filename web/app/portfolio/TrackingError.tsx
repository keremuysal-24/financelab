"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Shown = { value: string; display: string };
type Tag = { value: string | null; display: string | null; missing_reason: string | null };
type Report = {
  symbol: string; benchmark: string; currency: string; start_date: string; end_date: string;
  tracking: { value: { tracking_error: Shown; active_return: Shown; information_ratio: Tag; observations: number } | null; missing_reason: string | null };
  beta: { value: { beta: Shown; r_squared: Shown } | null; missing_reason: string | null };
  conversion: string | null;
};

// The active manager's scorecard: how far a holding strays from its benchmark, and whether straying paid.
export default function TrackingError() {
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/tracking?${params}`);
      const data = await res.json();
      if (!res.ok) {
        setR(null);
        setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
      } else {
        setR(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const t = r?.tracking.value;
  return (
    <section className="tool-calc" aria-labelledby="tracking-title">
      <p className="tool-label" id="tracking-title">Tracking error vs a benchmark:</p>
      <p className="tool-hint">
        How far does a holding stray from its index, and does the straying pay? Tracking error is the yearly volatility of
        the return difference; the information ratio is the extra return earned per unit of it. Leave the benchmark blank
        for the stored index in the same currency (S&amp;P 500 for USD, AEX for EUR). A dollar holding against a euro
        index is compared in euros.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">Ticker<input name="symbol" placeholder="e.g. WKL.AS" autoComplete="off" required maxLength={12} /></label>
        <label className="tool-field">Benchmark<input name="benchmark" placeholder="default by currency" autoComplete="off" maxLength={12} /></label>
        <label className="tool-field">Years<input name="years" defaultValue="5" inputMode="numeric" autoComplete="off" required /></label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}
      {r?.tracking.missing_reason && <p className="tool-missing" role="status">Not available: {r.tracking.missing_reason}</p>}

      {r && t && (
        <>
          <div className="tool-results" aria-live="polite">
            <Figure label="Tracking error" value={t.tracking_error.display} formula="sd(R_p − R_b) × √52" />
            <Figure label="Active return" value={t.active_return.display} formula="mean(R_p − R_b) × 52, per year" />
            <Figure label="Information ratio" value={t.information_ratio.display ?? "—"} formula="active return / tracking error" />
            <Figure label="Beta" value={r.beta.value?.beta.display ?? "—"} formula={r.beta.value ? `R² ${r.beta.value.r_squared.display}` : (r.beta.missing_reason ?? "")} />
          </div>
          <p className="tool-meta">
            {r.symbol} vs {r.benchmark}, both in {r.currency}, {t.observations} weekly returns from {r.start_date} to {r.end_date}.
            Adjusted closes (dividends included) for both; Yahoo Finance, unofficial, personal use. Calculated; not advice.
          </p>
          {r.conversion && <p className="tool-meta">{r.conversion}</p>}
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
