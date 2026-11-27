"use client";

import Link from "next/link";
import Explainer from "./Explainer";
import { useState, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Tagged = { value: string | null; display: string | null; provenance: string; missing_reason: string | null };
type Result = { simple_return: Tagged; cagr: Tagged };

const FIELDS = [
  { name: "start", label: "Start value", placeholder: "e.g. 100" },
  { name: "end", label: "End value", placeholder: "e.g. 121" },
  { name: "years", label: "Years held", placeholder: "e.g. 2" },
  { name: "currency", label: "Currency (ISO)", placeholder: "USD", defaultValue: "USD", maxLength: 3 },
];

export default function ReturnsPage() {
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = Object.fromEntries(new FormData(e.currentTarget));
      const res = await fetch("/api/returns", {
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

  return (
    <>
    <main className="sheet tone-returns">
      <header className="sheet-head">
        <h1>(1) Returns</h1>
      </header>
      <form className="panel form" onSubmit={onSubmit}>
        {FIELDS.map((f) => (
          <label key={f.name} className="field">
            {f.label}
            <input name={f.name} placeholder={f.placeholder} defaultValue={f.defaultValue} maxLength={f.maxLength} inputMode={f.name === "currency" ? "text" : "decimal"} autoComplete="off" required />
          </label>
        ))}
        <div className="form-actions">
          <button className="button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
        </div>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {result && (
        <section className="results" aria-live="polite">
          <Figure label="Simple return" formula="(V_end − V_start) / V_start" t={result.simple_return} />
          <Figure label="CAGR" formula="(V_end / V_start)^(1/n) − 1" t={result.cagr} />
        </section>
      )}

      <p className="sheet-foot"><Link href="/">← All sections</Link></p>
    </main>
    <Explainer />
    </>
  );
}

function Figure({ label, formula, t }: { label: string; formula: string; t: Tagged }) {
  return (
    <div className="panel">
      <p className="eyebrow">{label}</p>
      {t.display === null ? (
        <p className="missing">Not available: {t.missing_reason}</p>
      ) : (
        <p className="figure">{t.display}</p>
      )}
      <p className="meta">{formula} · {t.provenance.toLowerCase()} · rounded for display</p>
    </div>
  );
}
