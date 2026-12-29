"use client";

import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import { SECTIONS } from "@/lib/sections";
import { useState, useSyncExternalStore, ViewTransition, type FormEvent } from "react";
import Overview from "./Overview";
import CompanyDcf, { post, type FetchSummary } from "./CompanyDcf";
import TradingComps from "./Comps";
import ManualDcf from "./ManualDcf";
import Lbo from "./Lbo";
import Qoe from "./Qoe";
import Credit from "./Credit";

const HERO = SECTIONS.find((s) => s.slug === "company")!.hero!;

// One workspace per company, laid out like an analyst's file: a quick screen first, then the models.
const TABS = [
  { id: "overview", label: "Overview" },
  { id: "dcf", label: "DCF" },
  { id: "comps", label: "Comps & football field" },
  { id: "credit", label: "Credit" },
  { id: "mechanics", label: "DCF mechanics" },
  { id: "lbo", label: "LBO" },
  { id: "qoe", label: "Due diligence" },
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
  // One ticker for the whole workspace: the page fetches the filings and prices once, then every tab works on it.
  const [ticker, setTicker] = useState<string | null>(null);
  const [fetched, setFetched] = useState<FetchSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onLoad(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const t = String(new FormData(e.currentTarget).get("ticker")).trim().toUpperCase();
    setBusy(true);
    setError(null);
    try {
      const summary = await post(`/api/companies/${encodeURIComponent(t)}/fetch`);
      setFetched(summary);
      setTicker(t);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // Every tab stays mounted and only hidden, so a fetched DCF or comps table survives switching tabs.
  // key={ticker}: loading a new company re-mounts the tabs, so nothing from the last company lingers.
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
          <p className="tool-summary">Is this company worth a closer look, and what is it worth? The Overview screens a US ticker on one page: returns, the business, its debt and a first DCF value. The DCF tab builds the full model from annual reports (US 10-K or Dutch ESEF), with the EV-to-equity bridge, sensitivity and an Excel export. Comps values it at its peers&apos; multiples and sets every method against the share price on a football field. Credit tests whether it can carry its debt. Every figure is tagged with where it came from.</p>
        </div>
        <div>
          <p className="tool-label">Inputs:</p>
          <p className="tool-list">Ticker (US or Dutch)<br />Annual reports<br />Prices and rates<br />Peer tickers</p>
        </div>
        <div>
          <p className="tool-label">Output:</p>
          <p className="tool-list">One-page screen<br />DCF value per share<br />Peer multiples<br />Football field<br />Covenant headroom<br />LBO returns<br />Normalised EBITDA and NWC peg</p>
        </div>
      </section>
      <form className="panel form" onSubmit={onLoad}>
        <label className="field">
          Ticker
          <input name="ticker" placeholder="e.g. MSFT or WKL.AS" autoComplete="off" required maxLength={12} />
        </label>
        <div className="form-actions">
          <button className="button" disabled={busy}>{busy ? "Fetching filings and prices…" : "Load company"}</button>
        </div>
        <p className="meta field-wide">Financials from SEC EDGAR 10-K filings or ESEF annual reports (filings.xbrl.org); prices from Yahoo Finance (unofficial, personal use). A Dutch company is loaded once by its LEI first: python -m financelab.ingestion.esef TICKER LEI. Banks are out of scope.</p>
        {error && <p className="error field-wide" role="alert">{error}</p>}
        {fetched && ticker && (
          <div className="field-wide" role="status">
            <p className="eyebrow">{fetched.filings.name} · {fetched.filings.company_id}</p>
            <ul className="meta">
              <li>Figures from {fetched.filings.source}: {fetched.filings.facts_inserted} new, {fetched.filings.facts_skipped} already stored</li>
              <li>Latest close: {fetched.market.price} · weekly prices for beta: {fetched.market.adjusted} · 10-year government yield: {fetched.market.rate}</li>
            </ul>
          </div>
        )}
      </form>
      <nav className="tool-tabs" aria-label="Company workspace">
        {TABS.map((t) => (
          <a key={t.id} href={`#${t.id}`} aria-current={tab === t.id ? "true" : undefined}>{t.label}</a>
        ))}
      </nav>
      {panel("overview", <Overview key={ticker} ticker={ticker} />)}
      {panel("dcf", <CompanyDcf key={ticker} ticker={ticker} />)}
      {panel("comps", <TradingComps key={ticker} ticker={ticker} />)}
      {panel("credit", <Credit key={ticker} ticker={ticker} />)}
      {panel("mechanics", <ManualDcf />)}
      {panel("lbo", <Lbo />)}
      {panel("qoe", <Qoe />)}
      <p className="sheet-foot"><Link href="/">← All tools</Link></p>
    </main>
    </div>
    </ViewTransition>
  );
}
