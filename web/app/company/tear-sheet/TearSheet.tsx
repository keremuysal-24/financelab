"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { millions, post, TAG, type MoneyOut, type Tag } from "../CompanyDcf";
import css from "./tear-sheet.module.css";

// One printable page, answer first (pyramid principle): the value vs the price, then the figures behind it,
// then where every figure came from. Every number arrives from the snapshot API as a string; nothing is calculated here.
type Shown = { value: string; display: string };
type PeriodReturn = { start_date: string; end_date: string; simple: Shown; cagr: Shown };
type Snapshot = {
  valuation: {
    ticker: string; name: string; currency: string; as_of: string; date_warning: string | null;
    history: { period_end: string; figures: Record<string, Tag>; fcff: Tag }[];
    price: Tag; diluted_shares: Tag; risk_free: Tag; erp: Tag; beta_used: Tag; cost_of_equity: Tag; wacc: Tag; terminal_growth: Tag;
    dcf: Tag & { value: { value_per_share: MoneyOut; terminal_share_of_ev: Shown } | null };
  };
  return_1y: Tag & { value: PeriodReturn | null }; cagr_5y: Tag & { value: PeriodReturn | null };
  revenue_growth_3y: Tag; ebit_margin: Tag; reported_net_debt: Tag; net_debt_to_ebitda: Tag; upside: Tag;
  value_range: (Tag & { value: { low: MoneyOut; high: MoneyOut; missing: number } | null }) | null;
};

type Line = { label: string; t: Tag; text?: string | null };

const shown = (l: Line) => (l.t.value === null ? "—" : (l.text ?? l.t.display ?? "—"));
const inMillions = (t: Tag, v: string | undefined) => (t.value === null || v === undefined ? null : millions(v));

function Table({ title, lines }: { title: string; lines: Line[] }) {
  return (
    <section>
      <h2 className={css.h}>{title}</h2>
      <table className={css.table}>
        <tbody>
          {lines.map((l) => (
            <tr key={l.label}>
              <th scope="row">{l.label}</th>
              <td>{shown(l)}</td>
              <td className={css.tag}>{TAG[l.t.provenance]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export default function TearSheet() {
  const params = useSearchParams();
  const ticker = params.get("ticker");
  const shares = params.get("shares");  // diluted shares in millions, for reports with no usable share count
  const [s, setS] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ticker) return;
    let live = true;
    post(`/api/companies/${encodeURIComponent(ticker)}/snapshot`, shares ? { diluted_shares: shares } : {})
      .then((data) => live && setS(data))
      .catch((e) => live && setError(e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message));
    return () => { live = false; };
  }, [ticker, shares]);

  if (!ticker) {
    return (
      <main className={css.sheet}>
        <form className={css.pick}>
          <label>Ticker <input name="ticker" autoComplete="off" required /></label>
          <label>Diluted shares, millions (only if the report has none) <input name="shares" inputMode="decimal" autoComplete="off" /></label>
          <button className="button">Make tear sheet</button>
        </form>
      </main>
    );
  }
  if (error) return <main className={css.sheet}><p className="error" role="alert">{error}</p></main>;
  if (!s) return <main className={css.sheet}><p className="meta" role="status">Building the tear sheet for {ticker}…</p></main>;

  const v = s.valuation;
  const cur = v.currency;
  const last = v.history[v.history.length - 1];
  const dcf = v.dcf.value;
  const range = s.value_range?.value;

  const business: Line[] = [
    { label: "1-year total return", t: s.return_1y, text: s.return_1y.value?.simple.display },
    { label: "5-year return, per year", t: s.cagr_5y, text: s.cagr_5y.value?.cagr.display },
    { label: `Revenue, ${cur} m (FY ${last.period_end})`, t: last.figures.revenue,
      text: inMillions(last.figures.revenue, last.figures.revenue.value as string) },
    { label: "Revenue growth, 3 years per year", t: s.revenue_growth_3y },
    { label: "EBIT margin", t: s.ebit_margin },
    { label: `FCFF, ${cur} m`, t: last.fcff, text: inMillions(last.fcff, (last.fcff.value as MoneyOut | null)?.value) },
    { label: `Net debt, ${cur} m`, t: s.reported_net_debt,
      text: inMillions(s.reported_net_debt, (s.reported_net_debt.value as MoneyOut | null)?.value) },
    { label: "Net debt ÷ EBITDA", t: s.net_debt_to_ebitda },
  ];
  const valuation: Line[] = [
    { label: `Share price, ${cur}`, t: v.price },
    { label: "Diluted shares, m", t: v.diluted_shares, text: inMillions(v.diluted_shares, v.diluted_shares.value as string) },
    { label: "Risk-free rate", t: v.risk_free },
    { label: "Equity risk premium", t: v.erp },
    { label: "Beta", t: v.beta_used },
    { label: "Cost of equity", t: v.cost_of_equity },
    { label: "WACC", t: v.wacc },
    { label: "Terminal growth", t: v.terminal_growth },
    { label: "Terminal value, share of EV", t: v.dcf, text: dcf?.terminal_share_of_ev.display },
  ];
  // Every figure with its source (or why it's missing): the reader can trace any number on the page.
  const notes = [...business, ...valuation].filter((l) => l.t.source || l.t.missing_reason);

  return (
    <main className={css.sheet}>
      <p className={css.actions}>
        <button className="button" onClick={() => print()}>Print / Save as PDF</button>{" "}
        <Link href="/company">← Company workspace</Link>
      </p>

      <header className={css.top}>
        <p className={css.meta}>{v.ticker} · tear sheet · as of {v.as_of} · amounts in {cur}</p>
        <h1 className={css.name}>{v.name}</h1>
      </header>

      <section className={css.answer}>
        {dcf ? (
          <>
            <p className={css.headline}>
              DCF value {dcf.value_per_share.display} {cur} per share vs a price of {v.price.display ?? "—"}
              {s.upside.value !== null && ` (upside ${s.upside.display})`}.
            </p>
            <p className={css.meta}>
              {range && <>Range {range.low.display}–{range.high.display} for WACC ±1pp and terminal growth ±0.5pp. </>}
              Terminal value is {dcf.terminal_share_of_ev.display} of enterprise value, so the answer leans on the long-run assumptions.
            </p>
          </>
        ) : (
          <p className={css.headline}>No DCF value yet: {v.dcf.missing_reason}.</p>
        )}
        {v.date_warning && <p className={css.meta}><b>⚠ {v.date_warning}</b></p>}
      </section>

      <div className={css.grid}>
        <Table title="Business and returns" lines={business} />
        <Table title="Valuation inputs" lines={valuation} />
      </div>

      <section>
        <h2 className={css.h}>Sources and assumptions</h2>
        <ul className={css.notes}>
          {notes.map((l) => (
            <li key={l.label}><b>{l.label}</b> ({l.t.provenance.toLowerCase()}): {l.t.value === null ? l.t.missing_reason : l.t.source}</li>
          ))}
        </ul>
      </section>

      <footer className={css.meta}>
        S sourced · C calculated · E estimated · A assumption · — missing. FCFF DCF with FinanceLab&apos;s default
        assumptions; overrides typed on other tabs are not applied. Illustrative model output from FinanceLab, not investment advice.
      </footer>
    </main>
  );
}
