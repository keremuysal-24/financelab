import Link from "next/link";
import HomeBackground from "@/components/HomeBackground";
import { SECTIONS } from "@/lib/sections";
import type { ReactNode } from "react";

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

export default function Home() {
  return (
    <main>
      <div className="stage">
        <HomeBackground />
        {/* Inkblot look from the Onehart reference: warped edges, ink bleed, printed speckle. */}
        {/* Filter values are in pixels, so smaller type gets a gentler version. */}
        <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
          <InkFilter id="ink" warp={5} bleed={1.1} />
          <InkFilter id="ink-sm" warp={2.4} bleed={0.55} />
        </svg>

        <div className="centre">
          <h1 className="wordmark-xl">Finlab.</h1>
          <div className="centre-below">
            <p className="tagline">Macro, valuation &amp; portfolio</p>
          </div>
        </div>

        <nav className="cards" aria-label="Sections">
          {[SECTIONS.slice(0, 3), SECTIONS.slice(3)].map((col, c) => (
            <div key={c} className="cards-col">
              {col.map((s) => {
                const n = SECTIONS.indexOf(s) + 1;
                return (
                  <Link key={s.slug} href={`/${s.slug}`} className={`card tone-${s.slug}`}>
                    <div className="card-head">
                      <h2 className="card-title">({n}) {s.name}</h2>
                      <span className="card-status">{s.status}</span>
                    </div>
                    <div className="card-art" aria-hidden="true">{PREVIEWS[s.slug]}</div>
                    <div className="card-foot">
                      <p className="card-about">{s.about}</p>
                      {/* says where the click goes: only built sections have something to use */}
                      <p className="card-action">{s.built ? "Open calculator →" : "Coming soon →"}</p>
                    </div>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </div>
    </main>
  );
}

function InkFilter({ id, warp, bleed }: { id: string; warp: number; bleed: number }) {
  return (
    <filter id={id} x="-5%" y="-15%" width="110%" height="130%" colorInterpolationFilters="sRGB">
      {/* 1. warp the outline so edges wobble like ink on paper */}
      <feTurbulence type="fractalNoise" baseFrequency="0.06" numOctaves="2" seed="4" result="warp" />
      <feDisplacementMap in="SourceGraphic" in2="warp" scale={warp} xChannelSelector="R" yChannelSelector="G" result="rough" />
      {/* 2. blur, then cut hard: the edge spreads and clumps instead of staying smooth */}
      <feGaussianBlur in="rough" stdDeviation={bleed} result="soft" />
      <feComponentTransfer in="soft" result="bleed">
        <feFuncA type="table" tableValues="0 0 0.9 1 1" />
      </feComponentTransfer>
      {/* 3. knock out rare specks, like a print that didn't take ink everywhere */}
      <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="1" seed="9" result="grain" />
      <feColorMatrix in="grain" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -16 0 0 0 12.8" result="speckle" />
      <feComposite in="bleed" in2="speckle" operator="in" />
    </filter>
  );
}
