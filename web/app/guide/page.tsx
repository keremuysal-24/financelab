import type { Metadata } from "next";
import CompanyValuation from "./CompanyValuation";
import Dcf from "./Dcf";
import Macro from "./Macro";
import Portfolio from "./Portfolio";
import Returns from "./Returns";

export const metadata: Metadata = {
  title: "Guide · finlab",
  description: "The financial concepts and formulas behind every finlab tool, with worked examples and sources.",
};

// One place for the theory behind the tools; the tool pages link here instead of carrying their own explainers.
const CHAPTERS = [
  { id: "returns", name: "Returns: simple return, CAGR, XIRR and real return" },
  { id: "dcf", name: "Discounted cash flow (DCF)" },
  { id: "company-valuation", name: "Valuing a listed company" },
  { id: "dutch-inflation", name: "Macro: Dutch inflation" },
  { id: "risk-metrics", name: "Portfolio: volatility, Sharpe, drawdown, VaR and ES" },
];

export default function GuidePage() {
  return (
    <div className="tool-page guide">
      <main className="tool-body">
        <header className="tool-intro">
          <div>
            <p className="tool-label">Guide:</p>
            <h1 className="guide-title">How finlab works</h1>
            <p className="tool-summary">
              The financial concepts and formulas behind each tool: what each number measures, how it is calculated,
              where its inputs come from, and when it misleads. Every formula has a worked example you can check on
              paper.
            </p>
          </div>
          <nav aria-label="Chapters">
            <p className="tool-label">Chapters:</p>
            <ol className="guide-toc">
              {CHAPTERS.map((c) => (
                <li key={c.id}><a href={`#${c.id}`}>{c.name}</a></li>
              ))}
            </ol>
          </nav>
        </header>

        <Returns />
        <Dcf />
        <CompanyValuation />
        <Macro />
        <Portfolio />
      </main>
    </div>
  );
}
