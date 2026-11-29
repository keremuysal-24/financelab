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
        <h2 id="returns-title">Returns: simple return and CAGR</h2>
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
            for nearly all major stock markets.<Cite n={5} />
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
