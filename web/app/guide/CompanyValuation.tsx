import Link from "next/link";

// Guide chapter: valuing a listed company. Where each input comes from, and what can mislead.

export default function CompanyValuation() {
  return (
    <article className="explainer" id="company-valuation" aria-labelledby="company-valuation-title">
      <header className="guide-chapter-head">
        <h2 id="company-valuation-title">Valuing a listed company</h2>
        <Link href="/valuation#company-dcf">Open the company valuation →</Link>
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
          Two inputs are judgments, not facts in a filing, and they move the answer more than anything else: the
          <b> equity risk premium</b> defaults to Damodaran&apos;s latest implied ERP, and <b>terminal growth</b> to a
          2.5% house assumption. Both are tagged A (assumption); type your own to override them.
        </p>
      </section>

      <section>
        <h3>Where each input comes from</h3>
        <ul>
          <li><b>Revenue, operating income, tax, D&amp;A, CapEx, debt, cash, shares</b>: the 10-K, tagged S (sourced). Hover a figure for the XBRL concept and filing link.</li>
          <li><b>ΔNWC</b>: the reported change if the company tags one, otherwise rebuilt from the balance sheet (current assets less cash and securities, minus current liabilities less short-term debt).</li>
          <li><b>Drivers</b>: three-year averages of each item as a share of revenue; starting growth is the revenue CAGR. Tagged C (calculated); anything you type becomes A (assumption).</li>
          <li><b>Beta</b>: regression of weekly stock returns on S&amp;P 500 returns, Cov(R<sub>s</sub>, R<sub>m</sub>) / Var(R<sub>m</sub>). The R² says how much of the stock&apos;s movement the market explains.</li>
          <li><b>Cost of debt</b>: interest expense divided by average debt. Debt excludes operating leases and includes finance leases. Some filers changed tags (Microsoft moved to InterestExpenseNonoperating after FY2024), so both are read; Apple stopped reporting interest expense after FY2023, so for Apple you type it in.</li>
          <li><b>D&amp;A</b>: the reported total, or, when a filer tags no total, depreciation plus amortisation of intangibles (tagged C). Both parts are needed; a missing part is never treated as 0.</li>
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

      <section id="upside-and-range">
        <h3>Answer first: upside and range</h3>
        <p>
          The first line of the result is the answer a manager reads: value per share against the latest price, and
          how far apart they are.
        </p>
        <p className="formula">upside = V / P − 1</p>
        <ul>
          <li><b>V</b>: the DCF value per share; <b>P</b>: the latest closing price</li>
          <li><b>Range</b>: the lowest and highest value per share in the inner 3 × 3 of the sensitivity table (WACC ±1 point, terminal growth ±0.5 point)</li>
        </ul>
        <p><b>Worked example.</b> V = 120, P = 100: 120 / 100 − 1 = +20%.</p>
        <p className="note">Illustrative numbers. The range is a convention, not a confidence interval, and the upside is only as good as the inputs.</p>
      </section>

      <section id="ev-to-equity-bridge">
        <h3>From enterprise value to equity value (the bridge)</h3>
        <p>
          The DCF of free cash flow to the firm values the business for <b>all</b> capital providers: that is the
          enterprise value (EV). Shareholders own what is left after the other claims, plus any assets the cash flows
          did not count.
        </p>
        <p className="formula">Equity = EV − debt − finance leases + cash + securities − minority interest + associates</p>
        <ul>
          <li><b>Minority interest</b>: outsiders&apos; share of subsidiaries the company consolidates in full, so FCFF counts 100% of them</li>
          <li><b>Associates</b> (equity-method investments, 20–50% stakes): their profit sits below operating income, so FCFF leaves them out and they are added back</li>
          <li><b>Check</b>: the itemised lines must add up to the DCF&apos;s own equity value; the page shows ✓ or ⚠</li>
        </ul>
        <p>
          <b>Leases: IFRS 16 vs US GAAP.</b> Treat leases the same way in the cash flow and in the bridge. Under US GAAP
          (ASC 842) operating lease cost stays inside operating expenses, so FCFF has already paid it, and deducting the
          lease liability as well would count it twice: it is shown as a memo line, not deducted. Under IFRS 16, which
          Dutch and EU listed companies report under, every lease becomes depreciation plus interest, FCFF comes before
          lease payments, and the lease liability must be deducted.
        </p>
        <p>
          <b>Worked example.</b> EV 1,000, debt 300, finance lease 20, cash 100, minority 50, associates 30, 10 shares:
          1,000 − 300 − 20 + 100 − 50 + 30 = 760, so 76 per share.
        </p>
        <p className="note">Illustrative numbers. Associates and minorities are at book value, and everything is from the last balance sheet; pensions, provisions and preferred stock are not covered yet.</p>
      </section>

      <section id="reverse-dcf">
        <h3>Reverse DCF: what the price assumes</h3>
        <p>
          Instead of asking what the company is worth, fix the price and solve the DCF for one input: what the market
          has to believe. Two are shown, each with every other input unchanged:
        </p>
        <ul>
          <li><b>Implied starting revenue growth</b>: the year-one growth that makes value per share equal the price</li>
          <li><b>Implied WACC</b>: the discount rate at which the forecast is worth the price, i.e. your yearly return if you buy at this price and the forecast comes true</li>
        </ul>
        <p>
          Each is found by <b>bisection</b>, as for XIRR: start with a range where value − price changes sign, halve it
          and keep the half where the sign still changes, until it is narrower than 0.0001 point. If no value in the
          range reaches the price, the page says so instead of forcing an answer.
        </p>
        <p>
          <b>Worked examples.</b> Forecast free cash flows 110 and 121, terminal growth 0, net debt 200, 100 shares: at
          a 10% WACC this is worth exactly 10 per share, so a price of 10 implies a 10% WACC. With revenue 100, free cash
          flow 10% of revenue, two years, terminal growth 0 and a 10% WACC, EV = 100 × (1 + g), so a price of 110
          (one share, no debt) implies 10% growth.
        </p>
        <p className="note">Illustrative numbers. An implied figure is only as meaningful as the inputs held fixed.</p>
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
