import Link from "next/link";

// Guide chapter: discounted cash flow. Article DOIs were checked on Crossref;
// the books link to their Open Library ISBN record (checked: title, edition, publisher, year).

const REFS = [
  {
    id: 1,
    text: "Damodaran, A. (2012). Investment Valuation: Tools and Techniques for Determining the Value of Any Asset (3rd ed.). Wiley.",
    href: "https://openlibrary.org/isbn/9781118011522",
  },
  {
    id: 2,
    text: "Koller, T., Goedhart, M. & Wessels, D. (2020). Valuation: Measuring and Managing the Value of Companies (7th ed.). Wiley.",
    href: "https://openlibrary.org/isbn/9781119610885",
  },
  {
    id: 3,
    text: "Gordon, M. J. (1959). Dividends, earnings, and stock prices. The Review of Economics and Statistics, 41(2), 99–105.",
    href: "https://doi.org/10.2307/1927792",
  },
  {
    id: 4,
    text: "Sharpe, W. F. (1964). Capital asset prices: A theory of market equilibrium under conditions of risk. The Journal of Finance, 19(3), 425–442.",
    href: "https://doi.org/10.1111/j.1540-6261.1964.tb02865.x",
  },
  {
    id: 5,
    text: "Fernández, P. (2007). Valuing companies by cash flow discounting: Ten methods and nine theories. Managerial Finance, 33(11), 853–876.",
    href: "https://doi.org/10.1108/03074350710823827",
  },
];

function Cite({ n }: { n: number }) {
  return (
    <sup>
      <a href={`#dcf-ref-${n}`} className="cite">[{n}]</a>
    </sup>
  );
}

export default function Dcf() {
  return (
    <article className="explainer" id="dcf" aria-labelledby="dcf-title">
      <header className="guide-chapter-head">
        <h2 id="dcf-title">Discounted cash flow (DCF)</h2>
        <Link href="/valuation">Open the manual DCF →</Link>
      </header>

      <section>
        <h3>What it measures, and why we use it</h3>
        <p>
          A <b>discounted cash flow (DCF)</b> valuation says a business is worth the cash it will generate in the future,
          translated into today&apos;s money.<Cite n={1} /> Money later is worth less than money now, because you could
          invest it in the meantime and because the future is uncertain, so each year&apos;s cash is divided by a
          discount factor that grows with time.
        </p>
        <p>
          This page uses <b>free cash flow to the firm (FCFF)</b>: the cash left after taxes and reinvestment, available
          to everyone who funded the company, lenders and shareholders alike. Discounting it at the{" "}
          <b>WACC</b> (weighted average cost of capital) gives the <b>enterprise value</b>, the value of the whole
          business. Taking away what is owed to lenders and minority shareholders leaves the <b>equity value</b>, which
          is then split across the shares.<Cite n={2} /> Other DCF methods (discounting dividends or equity cash flows
          at the cost of equity, for example) give the same value when their assumptions are consistent.<Cite n={5} />
        </p>
      </section>

      <section>
        <h3>The formulas</h3>
        <p className="formula">EV = Σ<sub>t=1..N</sub> FCFF<sub>t</sub> / (1 + WACC)<sup>t</sup> + TV / (1 + WACC)<sup>N</sup></p>
        <p className="formula">TV = FCFF<sub>N</sub> × (1 + g) / (WACC − g)</p>
        <p className="formula">Value per share = (EV − net debt − minority interest) / diluted shares</p>
        <ul>
          <li><b>FCFF<sub>t</sub></b>: forecast free cash flow to the firm in year t (EBIT × (1 − tax) + D&amp;A − CapEx − ΔNWC)</li>
          <li><b>N</b>: number of forecast years; after year N the company is assumed to grow at a steady rate</li>
          <li><b>WACC</b>: the discount rate, blending the cost of equity (often from the CAPM<Cite n={4} />) and the after-tax cost of debt</li>
          <li><b>g</b>: the growth rate assumed for every year after N, forever; it must be below WACC</li>
          <li><b>TV</b>: terminal value, the value at the end of year N of all cash flows after it (the Gordon growth formula<Cite n={3} />)</li>
          <li><b>Net debt</b>: debt minus cash; <b>minority interest</b>: the part of subsidiaries owned by outsiders</li>
          <li><b>Diluted shares</b>: shares outstanding plus those options and convertibles would add</li>
        </ul>
        <p>
          <b>Mid-year discounting</b> treats each year&apos;s cash as arriving halfway through the year (discounting year
          t at t − 0.5) rather than all on the last day, which is closer to how cash really comes in.<Cite n={2} /> The
          terminal value is still discounted from the end of year N.
        </p>
      </section>

      <section>
        <h3>A worked example you can check on paper</h3>
        <p>
          <b>FCFF of 110 then 121, WACC 10%, g 0%, net debt 200, 100 shares.</b> Year 1: 110 / 1.1 = 100. Year 2:
          121 / 1.1² = 121 / 1.21 = 100. Terminal value at the end of year 2: 121 × 1.00 / (0.10 − 0) = 1,210, which is
          1,210 / 1.21 = 1,000 today. EV = 100 + 100 + 1,000 = 1,200. Equity = 1,200 − 200 = 1,000, so the value per
          share is 1,000 / 100 = 10.
        </p>
        <p>
          <b>How sensitive that is.</b> The terminal value is FCFF × (1 + g) divided by (WACC − g). At 10% − 0% that
          divisor is 0.10, so TV is 10 × the cash flow. Cut WACC to 9% and it is 1 / 0.09 ≈ 11.1 ×: TV rises from 1,210
          to about 1,344, an 11% jump from a one-point change in one input.
        </p>
        <p className="note">These are illustrative numbers, not company data.</p>
      </section>

      <section>
        <h3>Inputs</h3>
        <p>
          Every input here is an <b>assumption</b> you supply. The forecast FCFFs come from your own model of revenue,
          margins and investment; WACC from market rates, beta and the capital structure; net debt, minorities and the
          share count from the latest balance sheet and notes. Use one currency throughout, and keep cash flows and the
          discount rate on the same basis: both nominal (including inflation) or both real.<Cite n={1} /> If the cash
          flows exclude lease payments (IFRS 16), count lease liabilities in net debt.
        </p>
      </section>

      <section>
        <h3>When this number misleads</h3>
        <ul>
          <li>
            <b>The terminal value usually dominates.</b> In the example above it is 83% of EV. When most of the value
            comes from &quot;forever&quot;, the result rests on two numbers, g and WACC, more than on the forecast you
            worked hardest on. The page warns you when the share is above 75%.
          </li>
          <li>
            <b>g must stay realistic.</b> As g approaches WACC the formula explodes, and at g ≥ WACC it has no finite
            value (the page reports it as not available). A company can&apos;t grow faster than the economy forever, so
            long-run g should be at or below the economy&apos;s long-run growth.<Cite n={1} />
          </li>
          <li>
            <b>Precise output, imprecise inputs.</b> The answer is printed to the cent, but every input is an estimate.
            Try a range of WACC and g values instead of trusting one figure.
          </li>
          <li>
            <b>A constant WACC assumes a stable capital structure.</b> If the company plans to change how much debt it
            uses, the right discount rate changes too.<Cite n={5} />
          </li>
          <li>
            <b>Not for banks.</b> For banks, debt and deposits are raw material, not financing, so FCFF and WACC don&apos;t
            separate operations from funding the way they do here.<Cite n={1} />
          </li>
        </ul>
      </section>

      <section>
        <h3>Sources</h3>
        <ol className="refs">
          {REFS.map((r) => (
            <li key={r.id} id={`dcf-ref-${r.id}`}>
              {r.text}{" "}
              <a href={r.href} target="_blank" rel="noreferrer">{r.href.includes("doi.org") ? "DOI" : "Open Library"} ↗</a>
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}
