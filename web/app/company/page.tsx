"use client";

import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import { SECTIONS } from "@/lib/sections";
import { useSyncExternalStore, ViewTransition } from "react";
import Overview from "./Overview";
import CompanyDcf from "./CompanyDcf";
import TradingComps from "./Comps";
import ManualDcf from "./ManualDcf";

const HERO = SECTIONS.find((s) => s.slug === "company")!.hero!;

// One workspace per company, laid out like an analyst's file: a quick screen first, then the models.
const TABS = [
  { id: "overview", label: "Overview" },
  { id: "dcf", label: "DCF" },
  { id: "comps", label: "Comps & football field" },
  { id: "mechanics", label: "DCF mechanics" },
] as const;
type TabId = (typeof TABS)[number]["id"];

// The open tab lives in the URL hash (/company#dcf): a tab can be linked to and Back returns to the last one.
const readTab = (): TabId => TABS.find((t) => `#${t.id}` === location.hash)?.id ?? "overview";
const onHashChange = (cb: () => void) => {
  addEventListener("hashchange", cb);
  return () => removeEventListener("hashchange", cb);
};

export default function CompanyPage() {
  const tab = useSyncExternalStore(onHashChange, readTab, () => "overview" as TabId);

  // Every tab stays mounted and only hidden, so a fetched DCF or comps table survives switching tabs.
  const panel = (id: TabId, el: React.ReactNode) => (
    <div className="tool-tab" id={`tab-${id}`} role="region" aria-label={TABS.find((t) => t.id === id)!.label} hidden={tab !== id}>{el}</div>
  );

  return (
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
    {/* Photo: Igor Passchier on Pexels (pexels.com/photo/28785366), free under the Pexels licence */}
    <ToolHero src={HERO} title="company" kind="Company analysis" tag="SEC EDGAR · ESEF" />
    <main className="tool-body tool-sheet">
      <section className="tool-intro">
        <div>
          <p className="tool-label">What it answers:</p>
          <p className="tool-summary">Is this company worth a closer look, and what is it worth? The Overview screens a US ticker on one page: returns, the business, its debt and a first DCF value. The DCF tab builds the full model from annual reports (US 10-K or Dutch ESEF), with the EV-to-equity bridge, sensitivity and an Excel export. Comps values it at its peers&apos; multiples and sets every method against the share price on a football field. Every figure is tagged with where it came from.</p>
        </div>
        <div>
          <p className="tool-label">Inputs:</p>
          <p className="tool-list">Ticker (US or Dutch)<br />Annual reports<br />Prices and rates<br />Peer tickers</p>
        </div>
        <div>
          <p className="tool-label">Output:</p>
          <p className="tool-list">One-page screen<br />DCF value per share<br />Peer multiples<br />Football field</p>
        </div>
      </section>
      <nav className="tool-tabs" aria-label="Company workspace">
        {TABS.map((t) => (
          <a key={t.id} href={`#${t.id}`} aria-current={tab === t.id ? "true" : undefined}>{t.label}</a>
        ))}
      </nav>
      {panel("overview", <Overview />)}
      {panel("dcf", <CompanyDcf />)}
      {panel("comps", <TradingComps />)}
      {panel("mechanics", <ManualDcf />)}
      <p className="sheet-foot"><Link href="/">← All tools</Link></p>
    </main>
    </div>
    </ViewTransition>
  );
}
