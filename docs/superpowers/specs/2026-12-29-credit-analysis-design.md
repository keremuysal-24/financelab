# Credit analysis: design (approved 2026-12-29)

**Why:** can a stored company carry its debt, and how far can EBITDA fall before a covenant breaks?
Job: Big 4 debt advisory, corporate treasury, credit analysis.

**Approach:** a Credit tab on the Company page. Considered and dropped: rows on the Overview (no room for
covenant inputs) and a DCF section (a different question).

**In scope**
1. Debt check: interest above 20% of gross debt, or interest with no debt, makes net and gross debt missing
   with a reason (Oracle and RELX showed net cash). It applies everywhere net debt is used, DCF included.
2. Leverage (net debt / EBITDA), EBITDA cover, EBIT cover, for up to five years.
3. Headroom on a typed maximum leverage and minimum EBITDA cover, the tighter one, room for more debt.
4. Typed EBITDA, net debt and interest for the latest year. Everything typed is an ASSUMPTION.
5. Excel export with live formulas; explanation in the Finance Guide.

**Out of scope:** ratings, default probability, maturities, covenant forecasts, deal modelling.

**Known limit:** the debt check needs reported interest; a company missing both still gets through.
