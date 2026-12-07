import Link from "next/link";

// Guide chapter: Returns (simple return and CAGR). Every source below was checked on Google Scholar;
// articles link to their DOI, books to the publisher or Google Books record (not a Scholar search:
// Scholar lists a 1998 review of Campbell, Lo & MacKinlay before the 1997 book itself).

const REFS = [
  {
    id: 1,
    text: "Bodie, Z., Kane, A. & Marcus, A. J. (2014). Investments (Global ed.). McGraw-Hill Education.",
    href: "https://books.google.com/books?id=BMsvEAAAQBAJ",
  },
  {
    id: 2,
    text: "Campbell, J. Y., Lo, A. W. & MacKinlay, A. C. (1997). The Econometrics of Financial Markets. Princeton University Press.",
    href: "https://press.princeton.edu/books/hardcover/9780691043012/the-econometrics-of-financial-markets",
  },
  {
    id: 3,
    text: "Jacquier, E., Kane, A. & Marcus, A. J. (2003). Geometric or arithmetic mean: A reconsideration. Financial Analysts Journal, 59(6), 46–53.",
    href: "https://doi.org/10.2469/faj.v59.n6.2574",
  },
  {
    id: 4,
    text: "Hughson, E., Stutzer, M. & Yung, C. (2006). The misuse of expected returns. Financial Analysts Journal, 62(6), 88–96.",
    href: "https://doi.org/10.2469/faj.v62.n6.4356",
  },
  {
    id: 5,
    text: "Dichev, I. D. (2007). What are stock investors' actual historical returns? Evidence from dollar-weighted returns. American Economic Review, 97(1), 386–401.",
    href: "https://doi.org/10.1257/aer.97.1.386",
  },
];

function Cite({ n }: { n: number }) {
  return (
    <sup>
      <a href={`#returns-ref-${n}`} className="cite">[{n}]</a>
    </sup>
  );
}

export default function Returns() {
  return (
    <article className="explainer" id="returns" aria-labelledby="returns-title">
      <header className="guide-chapter-head">
        <h2 id="returns-title">Returns: simple return, CAGR, XIRR and real return</h2>
        <Link href="/returns">Open the Returns tool →</Link>
      </header>

      <section>
        <h3>What they measure, and why we use them</h3>
        <p>
          The <b>simple return</b> (also called the holding-period return) is the total percentage change in value from
          the day you buy to the day you measure: how much richer or poorer the investment made you over the whole
          period.<Cite n={1} />
        </p>
        <p>
          The <b>CAGR</b> (compound annual growth rate) turns that total into a constant yearly rate: the one growth rate
          that, compounded every year, takes the start value to the end value. It is the geometric mean of the yearly
          returns.<Cite n={2} /> We use it because simple returns over different lengths of time can&apos;t be compared:
          30% over 5 years is a worse result than 21% over 2 years. CAGR puts both on the same per-year scale.
        </p>
      </section>

      <section>
        <h3>The formulas</h3>
        <p className="formula">R = (V<sub>end</sub> − V<sub>start</sub>) / V<sub>start</sub></p>
        <p className="formula">CAGR = (V<sub>end</sub> / V<sub>start</sub>)<sup>1/n</sup> − 1</p>
        <ul>
          <li><b>V<sub>start</sub></b>: value at the start of the holding period (must be above 0)</li>
          <li><b>V<sub>end</sub></b>: value at the end, in the same currency</li>
          <li><b>n</b>: years held (can be a fraction, e.g. 1.5)</li>
          <li><b>R</b>, <b>CAGR</b>: fractions, shown as percentages (0.10 = 10%)</li>
        </ul>
      </section>

      <section>
        <h3>Worked examples you can check on paper</h3>
        <p>
          <b>100 → 121 over 2 years.</b> R = (121 − 100) / 100 = 21%. CAGR = (121 / 100)<sup>1/2</sup> − 1 = √1.21 − 1
          = 1.1 − 1 = 10%. Check: 100 × 1.1 = 110 after year 1, 110 × 1.1 = 121 after year 2.
        </p>
        <p>
          <b>+50% then −50%.</b> 100 → 150 → 75. The average of the two yearly returns is (50% − 50%) / 2 = 0%, which
          suggests you broke even. You didn&apos;t: you lost 25%. CAGR = √(75 / 100) − 1 = √0.75 − 1 ≈ −13.40% per year.
          The geometric mean (CAGR) describes what happened to the money; the arithmetic mean doesn&apos;t.<Cite n={3} />
        </p>
        <p className="note">Both examples use illustrative numbers, not market data.</p>
      </section>

      <section>
        <h3>Inputs</h3>
        <p>
          Two values of the same investment, in the same currency, and the time between them. If the investment paid
          dividends or interest, the end value should include that income (reinvested); otherwise the result is a
          price return and understates the total return.
        </p>
      </section>

      <section>
        <h3>When these numbers mislead</h3>
        <ul>
          <li>
            <b>Money added or withdrawn in between is ignored.</b> Both measures assume one amount was invested once and
            left alone. Investors who add money before a fall or withdraw before a rise earn something different. Dichev
            finds that investors&apos; actual (dollar-weighted) returns are systematically lower than buy-and-hold returns
            for nearly all major stock markets.<Cite n={5} /> The money-weighted return below measures this.
          </li>
          <li>
            <b>The path is hidden.</b> CAGR is a smoothed rate. A steady 10% a year and a wild ride that ends in the
            same place show the same CAGR, so it says nothing about risk or volatility.
          </li>
          <li>
            <b>It&apos;s a record, not a forecast.</b> Compounding the arithmetic average of past returns gives an upwardly
            biased forecast of future wealth,<Cite n={3} /> and the expected value is pulled up by rare very good outcomes.
            For the typical (median) future result, compounded geometric growth is the more relevant figure.<Cite n={4} />
          </li>
          <li>
            <b>Nominal, not real.</b> The result includes inflation. A 10% CAGR during 8% inflation is 1.10 / 1.08 − 1 ≈ 1.85%
            a year of growth in purchasing power.
          </li>
          <li>
            <b>Not risk-adjusted.</b> A higher return may simply reflect more risk taken; these measures don&apos;t say.
          </li>
        </ul>
      </section>

      <section id="xirr">
        <h3>Money-weighted return (XIRR)</h3>
        <p>
          Simple return and CAGR assume one amount was invested once and left alone. Real investors add and withdraw
          money. The <b>money-weighted return</b>, computed with <b>XIRR</b> (the internal rate of return for cash
          flows on any dates), is the one yearly rate that makes every dated cash flow net to zero. It measures what
          your own money earned, including the effect of when you put it in and took it out.<Cite n={5} />
        </p>
        <p className="formula">Σ<sub>i</sub> CF<sub>i</sub> / (1 + r)<sup>d<sub>i</sub> / 365</sup> = 0</p>
        <ul>
          <li><b>CF<sub>i</sub></b>: cash flow i. Money you put in is negative; money you took out is positive. Today&apos;s value counts as a positive flow on the last date</li>
          <li><b>d<sub>i</sub></b>: days from the first cash flow to cash flow i (actual/365, as Excel&apos;s XIRR)</li>
          <li><b>r</b>: the money-weighted return per year, the value that solves the equation</li>
        </ul>
        <p>
          There is no formula that gives r directly, so it is found by search. finlab uses <b>bisection</b>: start
          from an interval of rates where the left side changes sign, then halve it again and again, keeping the half
          where the sign still changes, until it is narrower than 10<sup>−12</sup>.
        </p>
        <p>
          <b>Worked example.</b> Put in 100. It falls 50% to 50; you add another 100 (now 150), and it rises 50% to
          225 after two years. The holdings themselves lost 0.5 × 1.5 − 1 = −25%. But you added money just before the
          rebound, so with x = 1 + r: 100x² + 100x = 225, which gives x = (−1 + √10) / 2 ≈ 1.0811, so r ≈ 8.11% a
          year. Your money grew even though the investment shrank. With a single investment and no flows in between,
          XIRR equals the CAGR: −100 then +121 two years later gives 10%.
        </p>
        <p className="note">Illustrative numbers, not market data.</p>
        <ul>
          <li>
            <b>It judges the investor, not the investment.</b> Good or bad timing of deposits changes the result. To
            judge a fund manager, who doesn&apos;t control when clients add money, the industry uses the time-weighted
            return, which strips that timing out.
          </li>
          <li>
            <b>Several answers are possible.</b> If the flows change sign more than once (money in, out, then in
            again), the equation can have more than one solution, and the one found may not be meaningful.
          </li>
          <li>
            <b>Short periods exaggerate.</b> Like CAGR, it is a yearly rate: a 5% gain over one month shows as about
            80% a year.
          </li>
        </ul>
      </section>

      <section id="real-return">
        <h3>Real return (after inflation)</h3>
        <p>
          A nominal return says how much more money you have; the <b>real return</b> says how much more you can buy
          with it. It strips out inflation over the same period, using the Fisher relation:
        </p>
        <p className="formula">r<sub>real</sub> = (1 + r<sub>nominal</sub>) / (1 + π) − 1</p>
        <ul>
          <li><b>r<sub>nominal</sub></b>: the return in money terms, e.g. a CAGR or a total return</li>
          <li><b>π</b>: inflation over the same period, yearly with a yearly return, total with a total return</li>
        </ul>
        <p>
          <b>Worked example.</b> A 10.25% return with 5% inflation: 1.1025 / 1.05 − 1 = 5% real. The shortcut
          10.25% − 5% = 5.25% overstates it, and the gap grows as rates rise.
        </p>
        <p>
          <b>Fill from CBS CPI</b> takes inflation between two months from the Dutch CPI: total = P<sub>end</sub> /
          P<sub>start</sub> − 1, and per year = (1 + total)<sup>12 / months</sup> − 1. Index 100 to 121 over 24 months
          is 21% in total and 10% a year.
        </p>
        <p className="note">Illustrative numbers, not market or CBS data.</p>
        <ul>
          <li><b>Match the currency.</b> Use Dutch (or euro-area) inflation for a euro return; a dollar return needs US inflation.</li>
          <li><b>Match the period.</b> Mixing a yearly return with total inflation, or different date ranges, gives a meaningless number.</li>
          <li><b>Realised, not expected.</b> This uses inflation that happened; for a forecast you need expected inflation, which is itself an assumption.</li>
        </ul>
      </section>

      <section>
        <h3>Sources</h3>
        <ol className="refs">
          {REFS.map((r) => (
            <li key={r.id} id={`returns-ref-${r.id}`}>
              {r.text}{" "}
              <a href={r.href} target="_blank" rel="noreferrer">{r.href.includes("doi.org") ? "DOI" : r.href.includes("princeton") ? "Publisher" : "Google Books"} ↗</a>
            </li>
          ))}
        </ol>
      </section>
    </article>
  );
}
