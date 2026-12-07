"use client";

import Image from "next/image";
import Link from "next/link";
import GuideLink from "@/components/GuideLink";
import { SECTIONS } from "@/lib/sections";
import { useEffect, useState, ViewTransition } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Tagged = { value: string | null; display: string | null; provenance: string; missing_reason: string | null };
type Month = { month: string; cpi: Tagged; published: Tagged; ours: Tagged; agrees: boolean | null };
type Inflation = { source: string; unit: string; loaded_at: string; months: Month[] };

const HERO = SECTIONS.find((s) => s.slug === "macro")!.hero!;

// "2026-10" -> "Oct 2026"
const monthName = (ym: string) =>
  new Date(`${ym}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });

export default function MacroPage() {
  const [data, setData] = useState<Inflation | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/inflation")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setData(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load inflation data.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const latest = data?.months[0];
  const latestWithIndex = data?.months.find((m) => m.cpi.value !== null);

  return (
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
      <header className="tool-hero">
        {/* Photo: cleo beater on Pexels (pexels.com/photo/33488092), free under the Pexels licence */}
        <Image src={HERO} alt="" fill priority sizes="100vw" className="tool-hero-img" />
        <nav className="home-links" aria-label="More">
          <Link href="/" className="home-mark" aria-label="Finlab home">F.</Link>
          <Link href="/guide">Guide</Link>
          <Link href="/notes">IBEB</Link>
          <Link href="/blog">Blog</Link>
        </nav>
        <h1>macro</h1>
        <p className="tool-hero-kind">Dutch inflation</p>
        <p className="tool-hero-tag">CBS</p>
      </header>

      <main className="tool-body">
        <section className="tool-intro">
          <div>
            <p className="tool-label">What it answers:</p>
            <p className="tool-summary">
              How fast are prices rising in the Netherlands? The consumer price index (CPI) tracks the cost of a fixed
              basket of goods and services an average Dutch household buys. Inflation is how much that index changed
              over the last twelve months. Below, CBS&apos;s published rate sits next to the rate recomputed here from
              the index, so you can see the two agree, the way an analyst checks a model against reported figures.
            </p>
          </div>
          <div>
            <p className="tool-label">Inputs:</p>
            <p className="tool-list">CPI index (2025=100)<br />CBS inflation rate<br />Source: CBS StatLine</p>
          </div>
          <div>
            <p className="tool-label">Output:</p>
            <p className="tool-list">Year-on-year inflation<br />Reconciliation check</p>
          </div>
        </section>

        <section className="tool-calc" aria-labelledby="latest-title">
          <p className="tool-label" id="latest-title">Latest:</p>
          {error && <p className="tool-error" role="alert">{error}</p>}
          {!data && !error && <p className="tool-hint">Loading…</p>}
          {latest && latestWithIndex && (
            <div className="tool-results" aria-live="polite">
              <Figure label={`Inflation, ${monthName(latest.month)} (CBS)`} formula="published year-on-year change" t={latest.published} />
              <Figure label={`Recomputed, ${monthName(latestWithIndex.month)}`} formula="P_t / P_(t−12) − 1" t={latestWithIndex.ours} />
              <Figure label={`CPI, ${monthName(latestWithIndex.month)}`} formula={`index, ${data.unit}`} t={latestWithIndex.cpi} />
            </div>
          )}
        </section>

        {data && (
          <section className="tool-calc" aria-labelledby="table-title">
            <p className="tool-label" id="table-title">Last {data.months.length} months:</p>
            <p className="tool-hint">
              CBS works from the unrounded index and publishes to 0.1 point; the index here has 2 decimals, so a gap of
              up to 0.1 point is rounding, not an error. A month with a rate but no index is a CBS flash estimate.
            </p>
            <table className="tool-table">
              <thead>
                <tr><th scope="col">Month</th><th scope="col">CPI</th><th scope="col">CBS</th><th scope="col">Recomputed</th><th scope="col">Check</th></tr>
              </thead>
              <tbody>
                {data.months.map((m) => (
                  <tr key={m.month}>
                    <th scope="row">{monthName(m.month)}</th>
                    <td>{m.cpi.display ?? "–"}</td>
                    <td>{m.published.display}</td>
                    <td>{m.ours.display ?? "–"}</td>
                    <td>{m.agrees === null ? "no index yet" : m.agrees ? "agrees" : "differs"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="tool-meta">
              Source: {data.source}, credit: CBS · loaded {new Date(data.loaded_at).toLocaleDateString("en-GB")} ·
              refresh with python -m financelab.ingestion.cbs
            </p>
          </section>
        )}

        <GuideLink to="dutch-inflation" />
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
      <p className="tool-meta">{formula} · {t.provenance.toLowerCase()}</p>
    </div>
  );
}
