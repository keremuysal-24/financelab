"use client";

import Image from "next/image";
import Link from "next/link";
import GuideLink from "@/components/GuideLink";
import { SECTIONS } from "@/lib/sections";
import { useRef, useState, ViewTransition, type FormEvent } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Tagged = { value: string | null; display: string | null; provenance: string; missing_reason: string | null };
type Result = { simple_return: Tagged; cagr: Tagged };
type XirrResult = { xirr: Tagged };
type RealResult = { real_return: Tagged };
type PeriodInflation = { source: string; months: number | null; total: Tagged; per_year: Tagged };

const HERO = SECTIONS.find((s) => s.slug === "returns")!.hero!;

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
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
    {/* full-screen cover, after eugenewan.art project pages */}
    <header className="tool-hero">
      {/* Photo: Will Chen on Pexels (pexels.com/photo/33414459), free under the Pexels licence */}
      <Image src={HERO} alt="" fill priority sizes="100vw" className="tool-hero-img" />
      {/* same corner links as the home page; the top bar is hidden on hero pages */}
      <nav className="home-links" aria-label="More">
        <Link href="/" className="home-mark" aria-label="Finlab home">F.</Link>
        <Link href="/guide">Guide</Link>
        <Link href="/notes">IBEB</Link>
        <Link href="/blog">Blog</Link>
      </nav>
      <h1>returns</h1>
      <p className="tool-hero-kind">Performance measurement</p>
      <p className="tool-hero-tag">2026</p>
    </header>

    <main className="tool-body">
      <section className="tool-intro">
        <div>
          <p className="tool-label">What it answers:</p>
          <p className="tool-summary">
            How much did an investment grow in total, and at what steady yearly rate would it have grown to get
            there? The simple return gives the total change; CAGR turns it into one rate per year, so holdings of
            different lengths can be compared. If money went in or out along the way, the money-weighted return
            (XIRR) gives the yearly rate your own money earned, timing included. The real return takes out
            inflation, so it shows how much more you can actually buy.
          </p>
        </div>
        <div>
          <p className="tool-label">Inputs:</p>
          <p className="tool-list">Start value<br />End value<br />Years held<br />Dated cash flows<br />Inflation<br />Currency</p>
        </div>
        <div>
          <p className="tool-label">Output:</p>
          <p className="tool-list">Simple return<br />CAGR<br />XIRR<br />Real return</p>
        </div>
      </section>

      <section className="tool-calc" aria-labelledby="calc-title">
        <p className="tool-label" id="calc-title">Calculate:</p>
        <form className="tool-form" onSubmit={onSubmit}>
          {FIELDS.map((f) => (
            <label key={f.name} className="tool-field">
              {f.label}
              <input name={f.name} placeholder={f.placeholder} defaultValue={f.defaultValue} maxLength={f.maxLength} inputMode={f.name === "currency" ? "text" : "decimal"} autoComplete="off" required />
            </label>
          ))}
          <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
        </form>

        {error && <p className="tool-error" role="alert">{error}</p>}

        {result && (
          <div className="tool-results" aria-live="polite">
            <Figure label="Simple return" formula="(V_end − V_start) / V_start" t={result.simple_return} />
            <Figure label="CAGR" formula="(V_end / V_start)^(1/n) − 1" t={result.cagr} />
          </div>
        )}
        <GuideLink to="returns" />
      </section>

      <XirrCalc />
      <RealCalc />
      <p className="tool-foot"><Link href="/">All tools</Link></p>
    </main>
    </div>
    </ViewTransition>
  );
}

function Figure({ label, formula, t }: { label: string; formula: string; t: Tagged }) {
  return (
    <div>
      <p className="tool-label">{label}</p>
      {t.display === null ? (
        <p className="tool-missing">Not available: {t.missing_reason}</p>
      ) : (
        <p className="tool-figure">{t.display}</p>
      )}
      <p className="tool-meta">{formula} · {t.provenance.toLowerCase()} · rounded for display</p>
    </div>
  );
}

let nextRow = 0; // keys for cash-flow rows, so React keeps each row's inputs when another is removed

function XirrCalc() {
  const [rows, setRows] = useState(() => [nextRow++, nextRow++]);
  const [result, setResult] = useState<XirrResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(e.currentTarget);
    const amounts = form.getAll("amount");
    // getAll keeps the rows in on-screen order
    const flows = form.getAll("date").map((date, i) => ({ date, amount: amounts[i] }));
    try {
      const res = await fetch("/api/returns/xirr", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ flows, currency: form.get("currency") }),
      });
      const data = await res.json();
      if (!res.ok) {
        setResult(null);
        setError(typeof data.detail === "string" ? data.detail : "Please fill in every row.");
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
    <section className="tool-calc" aria-labelledby="xirr-title">
      <p className="tool-label" id="xirr-title">Money-weighted return (XIRR):</p>
      <p className="tool-hint">
        One row per cash flow. Money you put in is negative, money you took out is positive; enter today&apos;s value
        as a positive amount on the last date.
      </p>
      <form className="xirr-form" onSubmit={onSubmit}>
        {rows.map((key, i) => (
          <div key={key} className="xirr-row">
            <label className="tool-field">
              Date
              <input type="date" name="date" required />
            </label>
            <label className="tool-field">
              Amount
              <input name="amount" placeholder={i === 0 ? "e.g. -100" : "e.g. 121"} inputMode="decimal" autoComplete="off" required />
            </label>
            {rows.length > 2 && (
              <button type="button" className="xirr-remove" aria-label={`Remove row ${i + 1}`} onClick={() => setRows(rows.filter((k) => k !== key))}>×</button>
            )}
          </div>
        ))}
        <div className="tool-form">
          <button type="button" className="tool-button tool-button-quiet" onClick={() => setRows([...rows, nextRow++])}>+ Add cash flow</button>
          <label className="tool-field">
            Currency (ISO)
            <input name="currency" defaultValue="USD" maxLength={3} autoComplete="off" required />
          </label>
          <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate XIRR"}</button>
        </div>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}

      {result && (
        <div className="tool-results" aria-live="polite">
          <Figure label="XIRR, per year" formula="Σ CF / (1 + r)^(days/365) = 0" t={result.xirr} />
        </div>
      )}
      <GuideLink to="xirr" />
    </section>
  );
}

function RealCalc() {
  const inflation = useRef<HTMLInputElement>(null);
  const [cpiNote, setCpiNote] = useState<string | null>(null);
  const [result, setResult] = useState<RealResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/returns/real", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
      const data = await res.json();
      if (!res.ok) {
        setResult(null);
        setError(typeof data.detail === "string" ? data.detail : "Please fill in both fields.");
      } else {
        setResult(data);
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  async function fillFromCpi(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setCpiNote(null);
    const form = new FormData(e.currentTarget);
    try {
      const params = new URLSearchParams({ start: String(form.get("from")), end: String(form.get("to")) });
      const res = await fetch(`/api/macro/inflation/period?${params}`);
      const data = await res.json();
      if (!res.ok) {
        setError(typeof data.detail === "string" ? data.detail : "Pick both months.");
      } else {
        const p = data as PeriodInflation;
        if (p.per_year.display === null) {
          setError(`No CBS CPI figure: ${p.per_year.missing_reason}`);
        } else {
          inflation.current!.value = p.per_year.display.replace("%", ""); // rounded to 0.01 point, as shown
          setCpiNote(`${p.per_year.display} a year (${p.total.display} in total over ${p.months} months) · sourced from ${p.source}, calculated from the index`);
        }
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    }
  }

  return (
    <section className="tool-calc" aria-labelledby="real-title">
      <p className="tool-label" id="real-title">Real return (after inflation):</p>
      <p className="tool-hint">
        Both in percent and over the same period: a yearly return (e.g. the CAGR above) with yearly inflation, or a
        total return with total inflation. Use inflation for the currency the return is in (Dutch CPI for euros).
      </p>
      <form className="tool-form" onSubmit={fillFromCpi}>
        <label className="tool-field">
          From month
          <input type="month" name="from" required />
        </label>
        <label className="tool-field">
          To month
          <input type="month" name="to" required />
        </label>
        <button className="tool-button tool-button-quiet">Fill from CBS CPI</button>
      </form>
      {cpiNote && <p className="tool-meta">Dutch CPI inflation: {cpiNote}</p>}
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Nominal return (%)
          <input name="nominal" placeholder="e.g. 10.25" inputMode="decimal" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Inflation (%)
          <input ref={inflation} name="inflation" placeholder="e.g. 5" inputMode="decimal" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Calculate real return"}</button>
      </form>

      {error && <p className="tool-error" role="alert">{error}</p>}

      {result && (
        <div className="tool-results" aria-live="polite">
          <Figure label="Real return" formula="(1 + r_nominal) / (1 + π) − 1" t={result.real_return} />
        </div>
      )}
      <GuideLink to="real-return" />
    </section>
  );
}
