import Link from "next/link";

// Guide chapter: Portfolio risk metrics (volatility and the Sharpe ratio).

const REFS = [
  {
    id: 1,
    text: "Sharpe, W. F. (1966). Mutual fund performance. The Journal of Business, 39(1), 119–138.",
    href: "https://doi.org/10.1086/294846",
  },
  {
    id: 2,
    text: "Sharpe, W. F. (1994). The Sharpe ratio. The Journal of Portfolio Management, 21(1), 49–58.",
    href: "https://doi.org/10.3905/jpm.1994.409501",
  },
  {
    id: 3,
    text: "Lo, A. W. (2002). The statistics of Sharpe ratios. Financial Analysts Journal, 58(4), 36–52.",
    href: "https://doi.org/10.2469/faj.v58.n4.2453",
  },
  {
    id: 4,
    text: "Jorion, P. (2007). Value at Risk: The New Benchmark for Managing Financial Risk (3rd ed.). McGraw-Hill.",
    href: "https://books.google.com/books?isbn=9780071464956",
  },
  {
    id: 5,
    text: "Basel Committee on Banking Supervision (2016). Minimum capital requirements for market risk. Bank for International Settlements.",
    href: "https://www.bis.org/bcbs/publ/d352.htm",
  },
  {
    id: 6,
    text: "Acerbi, C. & Tasche, D. (2002). On the coherence of expected shortfall. Journal of Banking & Finance, 26(7), 1487–1503.",
    href: "https://doi.org/10.1016/S0378-4266(02)00283-2",
  },
];

function Cite({ n }: { n: number }) {
  return (
    <sup>
      <a href={`#portfolio-ref-${n}`} className="cite">[{n}]</a>
    </sup>
  );
}

export default function Portfolio() {
  return (
    <article className="explainer" id="risk-metrics" aria-labelledby="risk-metrics-title">
      <header className="guide-chapter-head">
        <h2 id="risk-metrics-title">Portfolio: volatility, Sharpe ratio, drawdown, VaR and expected shortfall</h2>
        <Link href="/portfolio">Open the Portfolio tool →</Link>
      </header>

      <section>
        <h3>What they measure, and why we use them</h3>
        <p>
          <b>Volatility</b> is the standard deviation of returns: how far a typical period&apos;s return lands from the
          average. It is the most common single number for risk, and the input to almost every risk model, from
          portfolio optimisation to option pricing.
        </p>
        <p>
          The <b>Sharpe ratio</b> divides the return above a risk-free rate by volatility.<Cite n={1} /><Cite n={2} /> Two
          funds that both returned 8% are not equally good if one swung twice as much; the Sharpe ratio puts them on
          one scale: extra return per unit of risk. Asset managers and pension funds (APG, PGGM) report it for every
          mandate, and it is usually the first number anyone checks on a fund.
        </p>
      </section>

      <section>
        <h3>The formulas</h3>
        <p className="formula">σ<sub>year</sub> = s(R) × √m</p>
        <p className="formula">Sharpe = mean(R − r<sub>f</sub> / m) / s(R) × √m</p>
        <ul>
          <li><b>R</b>: the periodic simple returns, R<sub>t</sub> = P<sub>t</sub> / P<sub>t−1</sub> − 1, from adjusted closes (dividends included)</li>
          <li><b>s(R)</b>: their sample standard deviation, √(Σ(R − mean)² / (n − 1)), as Excel&apos;s STDEV.S</li>
          <li><b>m</b>: periods per year: 52 here, because the stored prices are weekly</li>
          <li><b>r<sub>f</sub></b>: the risk-free rate per year; per week it is r<sub>f</sub> / 52</li>
        </ul>
        <p>
          The √m comes from adding up independent returns: over m periods the variance grows m times, so the standard
          deviation grows √m times.
        </p>
      </section>

      <section>
        <h3>A worked example you can check on paper</h3>
        <p>
          Quarterly returns (so m = 4 and √m = 2) of 3%, −1%, 3%, −1%, 1%. The mean is 5% / 5 = 1%. The deviations
          are +2, −2, +2, −2 and 0 points; their squares add up to 4 × 0.0004 = 0.0016. Divide by n − 1 = 4: variance
          0.0004, so s = 2% a quarter and volatility = 2% × 2 = <b>4% a year</b>.
        </p>
        <p>
          With a 0% risk-free rate, Sharpe = 1% / 2% × 2 = <b>1.0</b>. With 4% a year (1% a quarter) the whole mean
          return is the risk-free rate, so Sharpe = 0: all the risk earned nothing extra.
        </p>
        <p className="note">Illustrative numbers, not market data.</p>
      </section>

      <section>
        <h3>Inputs</h3>
        <ul>
          <li><b>Weekly adjusted closes</b>: stored when a ticker is fetched on the Company page (Yahoo Finance, unofficial, personal use).</li>
          <li><b>Risk-free rate</b>: by default the latest stored 10-year US Treasury yield (sourced); or your own figure, labelled as an assumption.</li>
        </ul>
      </section>

      <section>
        <h3>When these numbers mislead</h3>
        <ul>
          <li>
            <b>The wrong risk-free rate.</b> The textbook choice for a weekly Sharpe ratio is a short-term bill yield
            averaged over the same window, not today&apos;s 10-year yield. finlab only stores the 10-year yield, so the
            default is a stand-in: over a period when rates moved a lot, type in a better figure.
          </li>
          <li>
            <b>Currency.</b> These are dollar returns against a dollar rate. For a euro investor the return also
            includes the EUR/USD move, and the matching risk-free rate is a euro one (e.g. €STR or a short Bund).
          </li>
          <li>
            <b>√52 assumes independent weeks.</b> If returns are autocorrelated, scaling by √52 misstates the yearly
            figure; Lo shows the error in an annualised Sharpe ratio can be large.<Cite n={3} />
          </li>
          <li>
            <b>Volatility treats gains and losses alike</b>, and says nothing about rare crashes: two series with the
            same volatility can have very different worst weeks. Max drawdown (below) looks at the losses.
          </li>
          <li>
            <b>It is an estimate.</b> Five years of weekly data is 260 returns; the Sharpe ratio from them has a wide
            margin of error. With Lo&apos;s standard error √((1 + SR²/2) / years), a Sharpe ratio near 0.5 from 5 years has a
            standard error of about 0.47, so a 95% interval of roughly ±0.9.<Cite n={3} />
          </li>
        </ul>
      </section>

      <section id="max-drawdown">
        <h3>Max drawdown</h3>
        <p>
          <b>Max drawdown</b> is the largest fall from a high to a later low: the worst loss an investor who bought at
          the top would have sat through. Pension funds and their boards watch it because it is the loss people
          actually feel, and because a deep fall can force selling at the bottom. It is reported with the
          <b> recovery time</b>: how long until the price was back at the old high.
        </p>
        <p className="formula">MDD = min<sub>t</sub> ( P<sub>t</sub> / max<sub>s ≤ t</sub> P<sub>s</sub> − 1 )</p>
        <ul>
          <li><b>P<sub>t</sub></b>: the adjusted close in week t</li>
          <li><b>max<sub>s ≤ t</sub> P<sub>s</sub></b>: the running peak, the highest close up to and including week t</li>
          <li><b>MDD</b>: a negative fraction (−0.25 = −25%); 0 if prices never fell below an earlier close</li>
        </ul>
        <p>
          <b>Worked example.</b> Closes 100, 120, 90, 110, 130, 104. The running peak is 100, 120, 120, 120, 130, 130,
          so the falls are 0, 0, −25%, −8.3%, 0 and −20%. The max drawdown is <b>−25%</b> (120 to 90). It recovered in
          week 5, when the close of 130 passed the old peak of 120. The later −20% is a smaller drawdown.
        </p>
        <p className="note">Illustrative numbers, not market data.</p>
        <ul>
          <li><b>Weekly closes miss the bottom.</b> A crash that reverses within the week doesn&apos;t show; daily or intraday prices give a deeper figure.</li>
          <li><b>It depends on the window.</b> One bad episode sets the number, and a longer history can only make it worse or equal, so compare funds over the same dates.</li>
          <li><b>Path, not probability.</b> It records what happened once; it says nothing about how likely a fall that size is next. VaR and expected shortfall (below) estimate that.</li>
        </ul>
      </section>

      <section id="var-and-es">
        <h3>Value at risk and expected shortfall (historical)</h3>
        <p>
          <b>Value at risk (VaR)</b> answers: how much can I lose in a bad week? At 95% it is the loss that was exceeded
          in only 5% of weeks. <b>Expected shortfall (ES)</b> answers the next question: when a week is that bad, how
          much do I lose on average? Risk teams at pension funds, insurers and banks report both daily or weekly.
          Since Basel&apos;s 2016 market-risk rules (FRTB), banks&apos; trading-book capital rests on ES at 97.5% instead
          of VaR at 99%, because VaR ignores how bad the tail is.<Cite n={4} /><Cite n={5} />
        </p>
        <p>
          <b>Historical simulation</b> makes no assumption about the shape of the distribution: it simply re-uses the
          returns that actually happened.
        </p>
        <p className="formula">k = ⌈n × (1 − c)⌉</p>
        <p className="formula">VaR = −R<sub>(k)</sub> &nbsp;&nbsp; ES = −(R<sub>(1)</sub> + … + R<sub>(k)</sub>) / k</p>
        <ul>
          <li><b>n</b>: number of weekly returns (260 for five years)</li>
          <li><b>c</b>: the confidence level, e.g. 0.95</li>
          <li><b>k</b>: the size of the tail, the k worst weeks (⌈ ⌉ rounds up): 13 at 95% from 260 weeks</li>
          <li><b>R<sub>(i)</sub></b>: the i-th worst return after sorting from worst to best</li>
          <li>Both are shown as positive losses: VaR 3% means &quot;lose 3% in the week&quot;</li>
        </ul>
        <p>
          <b>Worked example.</b> Twenty weekly returns: −5%, −3% and eighteen of +1%. At 90%, k = ⌈20 × 0.10⌉ = 2. VaR
          is the 2nd worst loss, <b>3%</b>; ES is the average of the two worst, (5% + 3%) / 2 = <b>4%</b>. At 95%, k =
          ⌈20 × 0.05⌉ = 1, so VaR and ES are both the worst week, 5%.
        </p>
        <p className="note">
          Illustrative numbers, not market data. The 95% case shows why money code uses Decimal: in floating point,
          20 × (1 − 0.95) is 1.0000000000000009, which rounds up to a tail of 2 and gives the wrong VaR.
        </p>
        <ul>
          <li><b>The past is the only scenario set.</b> A crash bigger than any week in the window is invisible: five calm years give a small VaR right before a storm.</li>
          <li><b>Few points in the tail.</b> At 99% from 260 weeks, k = 3: the figure rests on three weeks and jumps when one drops out of the window.</li>
          <li><b>VaR says nothing beyond itself.</b> Two portfolios with the same VaR can lose very different amounts in the worst weeks; ES looks into that tail. ES is also subadditive (combining two portfolios never raises it above the sum), which VaR is not.<Cite n={6} /></li>
          <li><b>Quantile conventions differ.</b> This takes the k-th worst return; Excel&apos;s PERCENTILE.INC interpolates between returns, so a spreadsheet can give a slightly different VaR on the same data.</li>
          <li><b>One week, not one year.</b> Scaling a weekly VaR by √52 assumes independent, normal-ish weeks, which tails usually are not.</li>
        </ul>
      </section>

      <section>
        <h3>Sources</h3>
        <ol className="refs">
          {REFS.map((r) => (
            <li key={r.id} id={`portfolio-ref-${r.id}`}>
              {r.text}{" "}
              <a href={r.href} target="_blank" rel="noreferrer">{r.href.includes("doi.org") ? "DOI" : r.href.includes("bis.org") ? "BIS" : "Google Books"} ↗</a>
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}
