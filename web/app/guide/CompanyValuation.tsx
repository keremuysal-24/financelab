import Link from "next/link";

// Guide chapter: valuing a listed company. Where each input comes from, and what can mislead.

export default function CompanyValuation() {
  return (
    <article className="explainer" id="company-valuation" aria-labelledby="company-valuation-title">
      <header className="guide-chapter-head">
        <h2 id="company-valuation-title">Valuing a listed company</h2>
        <Link href="/valuation/company">Open the company valuation →</Link>
      </header>

      <section>
        <h3>What it does</h3>
        <p>
          The same <a href="#dcf">discounted cash flow as above</a>, but the inputs are filled from
          real filings. Fetching a ticker loads the company&apos;s annual 10-K figures from <b>SEC EDGAR</b>, its latest
          closing price and five years of weekly prices from <b>Yahoo Finance</b>, and the 10-year yield from the{" "}
          <b>US Treasury</b>. From those it rebuilds past free cash flow, averages the last three years into forecast
          drivers, estimates beta, and discounts a five-year forecast at the WACC.
        </p>
        <p>
          Two inputs have no default on purpose: the <b>equity risk premium</b> and <b>terminal growth</b>. They are
          judgments, not facts in a filing, and they move the answer more than anything else, so you type them in.
        </p>
      </section>

      <section>
        <h3>Where each input comes from</h3>
        <ul>
          <li><b>Revenue, operating income, tax, D&amp;A, CapEx, debt, cash, shares</b>: the 10-K, tagged S (sourced). Hover a figure for the XBRL concept and filing link.</li>
          <li><b>ΔNWC</b>: the reported change if the company tags one, otherwise rebuilt from the balance sheet (current assets less cash and securities, minus current liabilities less short-term debt).</li>
          <li><b>Drivers</b>: three-year averages of each item as a share of revenue; starting growth is the revenue CAGR. Tagged C (calculated); anything you type becomes A (assumption).</li>
          <li><b>Beta</b>: regression of weekly stock returns on S&amp;P 500 returns, Cov(R<sub>s</sub>, R<sub>m</sub>) / Var(R<sub>m</sub>). The R² says how much of the stock&apos;s movement the market explains.</li>
          <li><b>Cost of debt</b>: interest expense divided by average debt. Debt excludes operating leases and includes finance leases.</li>
          <li><b>Forecast</b>: growth fades in a straight line from the starting rate to terminal growth over five years. Tagged E (estimated).</li>
        </ul>
      </section>

      <section>
        <h3>A worked example you can check on paper</h3>
        <p>
          <b>Cost of equity.</b> Risk-free 4%, beta 2, ERP 5%: 4% + 2 × 5% = 14%. <b>Beta.</b> If the market goes +1%,
          −1%, +1%, … and the stock goes +2%, −2%, +2%, …, the stock always moves twice as far, so beta = 2 and R² = 100%.
          Both are checked in the project&apos;s tests.
        </p>
        <p className="note">These are illustrative numbers, not company data.</p>
      </section>

      <section>
        <h3>Limitations: when this misleads</h3>
        <ul>
          <li>Companies tag their filings differently; the lists of XBRL concepts tried won&apos;t cover every filer, and a gap shows as —.</li>
          <li>Operating income is not exactly EBIT (one-offs, other income), and stock-based compensation is not deducted, which flatters cash flow.</li>
          <li>The effective tax rate includes one-offs (a tax settlement can swing a year); the WACC uses it too, not the marginal rate.</li>
          <li>Three-year averages are a poor forecast for cyclical, fast-growing, loss-making or recently acquisitive companies. The DCF is only as good as the drivers.</li>
          <li>Beta from five years of weekly data is noisy: a low R² means the number is not very reliable.</li>
          <li>Several share classes can make price × shares wrong. For GOOGL and GOOG the error is small; for Berkshire Hathaway (BRK-B) the reported share count is in Class A terms (1 A = 1,500 B), so the result is wrong by orders of magnitude.</li>
          <li>Net debt and shares are from the last balance sheet, not today.</li>
          <li>Minority interest or debt that isn&apos;t reported is assumed to be zero, and marked A so you can override it.</li>
          <li>Yahoo&apos;s data is unofficial and can break without notice; prices then need typing in.</li>
          <li>Banks are excluded: their debt is raw material, not financing, so this model doesn&apos;t fit them.</li>
        </ul>
      </section>
    </article>
  );
}
