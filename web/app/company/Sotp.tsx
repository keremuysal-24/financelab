"use client";

import { useState, type FormEvent, type RefObject } from "react";
import { LABEL, NUM, TAG, millions, post, raw, type MoneyOut, type Tag } from "./CompanyDcf";

type Bridge = { enterprise_value: MoneyOut; lines: { label: string; amount: Tag }[]; equity_value: MoneyOut; value_per_share: MoneyOut };
type Result = {
  ticker: string; currency: string;
  segments: { name: string; metric: MoneyOut; multiple: string }[];
  result: Tag & { value: { segment_values: [string, MoneyOut][]; bridge: Bridge } | null };
  price: Tag; upside: Tag;
};
const ROWS = 4;

// Sum of the parts: each segment at its own multiple, then the same EV-to-equity bridge as the DCF (Guide 6.6).
export default function Sotp({ ticker, form, body }: {
  ticker: string; form: RefObject<HTMLFormElement | null>; body: (el: HTMLFormElement) => object;
}) {
  const [r, setR] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const segments = Array.from({ length: ROWS }, (_, i) => ({
      name: String(f.get(`name${i}`) ?? ""), ebitda: String(f.get(`ebitda${i}`) ?? ""), multiple: String(f.get(`multiple${i}`) ?? ""),
    }));
    setBusy(true);
    setError(null);
    try {
      setR(await post(`/api/companies/${encodeURIComponent(ticker)}/sotp`, { ...(form.current ? body(form.current) : {}), segments }));
    } catch (err) {
      setR(null);
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const v = r?.result.value;
  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <p className="eyebrow">Sum of the parts (SOTP)</p>
      <p className="meta">
        Value each business at a multiple that fits it, add them up, then bridge to equity as above. Segment EBITDA is
        in the annual report&apos;s segment note (IFRS 8), not in the data FinanceLab reads: type it in millions of the
        reporting currency. Add central costs as a segment with negative EBITDA. Every segment input is your assumption.
      </p>
      <form className="form" onSubmit={onSubmit} aria-label="SOTP segments">
        {Array.from({ length: ROWS }, (_, i) => (
          <div key={i} style={{ display: "contents" }}>
            <label className="field">Segment {i + 1}<input name={`name${i}`} autoComplete="off" placeholder={i === 0 ? "e.g. Health" : ""} /></label>
            <label className="field">EBITDA (millions)<input name={`ebitda${i}`} inputMode="decimal" autoComplete="off" /></label>
            <label className="field">EV/EBITDA multiple<input name={`multiple${i}`} inputMode="decimal" autoComplete="off" /></label>
          </div>
        ))}
        <div className="form-actions"><button className="button" disabled={busy}>{busy ? "Adding up…" : "Value the parts"}</button></div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {r && !v && <p className="missing" role="status">Not available: {r.result.missing_reason}</p>}
      {r && v && (
        <table className="ledger">
          <tbody>
            {v.segment_values.map(([name, value], i) => (
              <tr key={name}>
                <th scope="row">{name}: {millions(r.segments[i].metric.value)} × {r.segments[i].multiple}x</th>
                <td style={NUM}>{millions(value.value)} <sup>A</sup></td>
              </tr>
            ))}
            <tr className="ledger-total"><th scope="row">= Enterprise value (SOTP)</th><td style={NUM}>{millions(v.bridge.enterprise_value.value)} <sup>C</sup></td></tr>
            {v.bridge.lines.map((l) => (
              <tr key={l.label}>
                <th scope="row">{LABEL[l.label] ?? l.label}</th>
                <td style={NUM} title={l.amount.source ?? undefined}>{millions(raw(l.amount))} <sup>{TAG[l.amount.provenance]}</sup></td>
              </tr>
            ))}
            <tr className="ledger-total"><th scope="row">= Equity value</th><td style={NUM}>{millions(v.bridge.equity_value.value)}</td></tr>
            <tr className="ledger-total"><th scope="row">= Value per share ({r.currency})</th><td style={NUM}><b>{v.bridge.value_per_share.display}</b></td></tr>
            <tr><th scope="row">vs share price</th><td style={NUM} title={r.upside.missing_reason ?? undefined}>{r.upside.display ?? "—"}</td></tr>
          </tbody>
        </table>
      )}
      <p className="meta">Amounts in {r?.currency ?? "reporting currency"} millions. Illustrative model output from your assumptions, not investment advice.</p>
    </div>
  );
}
