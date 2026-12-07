import Link from "next/link";

// Guide chapter: Dutch inflation from the CBS consumer price index.

export default function Macro() {
  return (
    <article className="explainer" id="dutch-inflation" aria-labelledby="dutch-inflation-title">
      <header className="guide-chapter-head">
        <h2 id="dutch-inflation-title">Macro: Dutch inflation (CBS CPI)</h2>
        <Link href="/macro">Open the Macro page →</Link>
      </header>

      <section>
        <h3>What it measures, and why we use it</h3>
        <p>
          The <b>consumer price index (CPI)</b> tracks the price of a fixed basket of goods and services that an
          average Dutch household buys. <b>Inflation</b> is how much that index rose over the last twelve months.
          It is the number behind wage talks, pension indexation, ECB policy and every &quot;real&quot; return.
        </p>
      </section>

      <section>
        <h3>The formula</h3>
        <p className="formula">π<sub>t</sub> = P<sub>t</sub> / P<sub>t−12</sub> − 1</p>
        <ul>
          <li><b>P<sub>t</sub></b>: the CPI level in month t (CBS index, 2025 = 100)</li>
          <li><b>P<sub>t−12</sub></b>: the level in the same month a year earlier</li>
          <li><b>π<sub>t</sub></b>: year-on-year inflation in month t</li>
        </ul>
        <p>
          The page sets CBS&apos;s published rate next to the rate recomputed from the index and marks each month
          &quot;agrees&quot; when they are within 0.1 point: the same check an analyst runs on a model against reported figures.
        </p>
      </section>

      <section>
        <h3>A worked example you can check on paper</h3>
        <p>Index 100 in January last year and 103 this January: 103 / 100 − 1 = 3% inflation.</p>
        <p className="note">Illustrative numbers, not CBS data.</p>
      </section>

      <section>
        <h3>Inputs</h3>
        <ul>
          <li><b>CPI level and published inflation rate</b>: CBS StatLine (open data, credit CBS), loaded with <code>python -m financelab.ingestion.cbs</code>.</li>
        </ul>
      </section>

      <section>
        <h3>When this number misleads</h3>
        <ul>
          <li><b>Rounding.</b> CBS works from the unrounded index and publishes to 0.1 point; the index here has two decimals, so a gap up to 0.1 point is rounding, not an error.</li>
          <li><b>Flash estimates.</b> A month can have a rate before CBS publishes its index; it can still be revised.</li>
          <li><b>CPI is not HICP.</b> The ECB targets the euro-area HICP, which CBS also publishes for the Netherlands. The two differ, for example in how owner-occupied housing is treated, so don&apos;t compare Dutch CPI with the ECB&apos;s 2% target as if they were the same series.</li>
          <li><b>An average basket.</b> A household that rents, drives more or spends more on energy faces a different inflation rate than the index.</li>
        </ul>
      </section>
    </article>
  );
}
