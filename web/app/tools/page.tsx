import Link from "next/link";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SECTIONS } from "@/lib/sections";

export const metadata: Metadata = { title: "Tools · finlab" };

// Each card's picture: a glimpse of what that section works with.
// Numbers shown are worked examples, not market data.
const PREVIEWS: Record<string, ReactNode> = {
  // A miniature of the Returns page, filled in with the worked example (100 → 121 over 2 years).
  returns: (
    <span className="mini">
      <span className="mini-box mini-form">
        {[["Start", "100"], ["End", "121"], ["Years", "2"], ["Currency", "USD"]].map(([label, value]) => (
          <span key={label} className="mini-field">
            {label}
            <span className="mini-input">{value}</span>
          </span>
        ))}
        <span className="mini-button">Calculate</span>
      </span>
      <span className="mini-results">
        <span className="mini-box">Simple return<b>21.00%</b></span>
        <span className="mini-box">CAGR<b>10.00%</b></span>
      </span>
    </span>
  ),
  valuation: (
    <span className="card-formula">
      EV = Σ FCFF<sub>t</sub> / (1+WACC)<sup>t</sup>
    </span>
  ),
  macro: <span className="card-words">GDP · HICP · ECB</span>,
  portfolio: (
    <svg className="card-svg" viewBox="0 0 300 140" aria-hidden="true">
      <path d="M20 128 H290 M20 128 V8" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M70 118 C 74 60, 140 30, 285 16" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
    </svg>
  ),
  data: <span className="card-code">symbol,date,close,currency</span>,
  reports: <span className="card-script">Reports</span>,
};

export default function ToolsPage() {
  return (
    <main className="page">
      <header className="page-header">
        <h1>Tools</h1>
        <p className="lede">Every tool in finlab, live and planned.</p>
      </header>
      <nav className="cards" aria-label="Sections">
          {SECTIONS.map((s, i) => (
            <Link key={s.slug} href={`/${s.slug}`} className={`card tone-${s.slug}`}>
              <div className="card-head">
                <h2 className="card-title">({i + 1}) {s.name}</h2>
                <span className="card-status">{s.status}</span>
              </div>
              <div className="card-art" aria-hidden="true">{PREVIEWS[s.slug]}</div>
              <div className="card-foot">
                <p className="card-about">{s.about}</p>
                {/* says where the click goes: only built sections have something to use */}
                <p className="card-action">{s.built ? "Open calculator →" : "Coming soon →"}</p>
              </div>
            </Link>
          ))}
      </nav>
    </main>
  );
}
