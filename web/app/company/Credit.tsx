"use client";

import { apiFailure } from "@/lib/api";
import { useEffect, useState, type FormEvent, type MouseEvent } from "react";
import { NUM, TAG, millions, post, type MoneyOut, type Tag } from "./CompanyDcf";

type MoneyTag = Tag & { value: MoneyOut | null };
type CreditYear = {
  period_end: string; ebitda: MoneyTag; net_debt: MoneyTag; interest: MoneyTag;
  net_debt_to_ebitda: Tag; ebitda_cover: Tag; ebit_cover: Tag;
};
type Test = { status: "ok" | "breach" | "not applicable" | "unknown"; ebitda_floor: MoneyTag; headroom: Tag };
type Report = {
  ticker: string; name: string; currency: string; years: CreditYear[]; max_leverage: Tag; min_cover: Tag;
  leverage_test: Test | null; cover_test: Test | null; tighter: "leverage" | "cover" | null; debt_room: MoneyTag | null;
};

const STATUS = { ok: "Within the limit", breach: "Breach", "not applicable": "Not applicable", unknown: "Can't be tested" };
const AMOUNTS = [["ebitda", "EBITDA"], ["net_debt", "Net debt"], ["interest", "Interest expense"]] as const;
const RATIOS = [["net_debt_to_ebitda", "Net debt ÷ EBITDA"], ["ebitda_cover", "EBITDA ÷ interest"], ["ebit_cover", "EBIT ÷ interest"]] as const;

const message = (e: unknown) => e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message;
const inMillions = (t: MoneyTag) => (t.value === null ? "—" : millions(t.value.value));

// Can this company carry its debt, and how far can EBITDA fall before a covenant breaks? The API calculates everything.
export default function Credit({ ticker }: { ticker: string | null }) {
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(ticker !== null);

  // Ratios need no input, so show them as soon as the page loads a company (it re-mounts this tab per ticker).
  useEffect(() => {
    if (!ticker) return;
    let live = true;
    post(`/api/companies/${encodeURIComponent(ticker)}/credit`)
      .then((data) => live && setR(data))
      .catch((e) => live && setError(message(e)))
      .finally(() => live && setBusy(false));
    return () => { live = false; };
  }, [ticker]);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => setR(await post(`/api/companies/${encodeURIComponent(ticker!)}/credit`, body)));
  }

  // Built from the form as it stands, so the file matches what "Test covenants" would show.
  function onDownload(e: MouseEvent<HTMLButtonElement>) {
    const body = Object.fromEntries(new FormData(e.currentTarget.form!));
    run(async () => {
      const res = await fetch(`/api/companies/${encodeURIComponent(ticker!)}/credit.xlsx`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "credit.xlsx";
      a.click();
      URL.revokeObjectURL(a.href);
    });
  }

  if (!ticker) return <p className="meta">Load a company above to see its leverage, interest cover and covenant headroom.</p>;
  const last = r?.years[r.years.length - 1];
  const tests = r ? [
    { id: "leverage", label: `Net debt ÷ EBITDA, at most ${r.max_leverage.display}`, actual: last!.net_debt_to_ebitda, test: r.leverage_test },
    { id: "cover", label: `EBITDA ÷ interest, at least ${r.min_cover.display}`, actual: last!.ebitda_cover, test: r.cover_test },
  ].filter((t) => t.test !== null) : [];
  const gaps = last ? AMOUNTS.filter(([k]) => last[k].value === null) : [];

  return (
    <section className="tool-calc" aria-labelledby="credit-title">
      <p className="tool-label" id="credit-title">Credit analysis (debt advisory, treasury):</p>
      <p className="tool-hint">
        Can the company carry its debt? Leverage is net debt over EBITDA; cover is how many times earnings pay the interest.
        A covenant is a limit in a loan agreement. Headroom is how far EBITDA can fall before that limit is reached, with net debt and interest unchanged.
      </p>
      {busy && !r && <p className="meta" role="status">Loading {ticker}…</p>}
      {r && last && (
        <>
          {tests.length > 0 && (
            <div className="panel" style={{ overflowX: "auto" }}>
              <p className="eyebrow">Covenant headroom · fiscal year ending {last.period_end}</p>
              <table className="ledger">
                <thead><tr><th scope="col">Covenant</th><td style={NUM}>Actual</td><td style={NUM}>EBITDA floor</td><td style={NUM}>Headroom</td><td style={NUM}>Result</td></tr></thead>
                <tbody>
                  {tests.map(({ id, label, actual, test }) => (
                    <tr key={id}>
                      <th scope="row">{label} <sup>{TAG.ASSUMPTION}</sup></th>
                      <td style={NUM}>{actual.display ?? "—"}</td>
                      <td style={NUM}>{inMillions(test!.ebitda_floor)}</td>
                      <td style={NUM}><b>{test!.headroom.display ?? "—"}</b></td>
                      <td style={NUM}>{test!.status === "breach" ? <b className="error">{STATUS.breach}</b> : STATUS[test!.status]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {tests.map(({ id, test }) => test!.headroom.missing_reason && (
                <p key={id} className="meta" style={{ overflowWrap: "anywhere" }}>{id === "leverage" ? "Leverage" : "Cover"}: {test!.headroom.missing_reason}</p>
              ))}
              {r.tighter && <p className="meta">The {r.tighter} covenant is the tighter one: it breaks first if EBITDA falls.</p>}
              {r.debt_room?.value && (
                <p className="meta">
                  {r.debt_room.value.value.startsWith("-") ? "Net debt above the leverage limit" : "Room for more net debt under the leverage limit"}:{" "}
                  {millions(r.debt_room.value.value.replace("-", ""))} {r.currency} millions, at the latest EBITDA.
                </p>
              )}
            </div>
          )}

          <div className="panel" style={{ overflowX: "auto", marginTop: 40 }}>
            <p className="eyebrow">{r.name} · {r.currency} millions</p>
            <table className="ledger">
              <thead><tr><th scope="col">Fiscal year ending</th>{r.years.map((y) => <td key={y.period_end} style={NUM}>{y.period_end}</td>)}</tr></thead>
              <tbody>
                {AMOUNTS.map(([k, label]) => (
                  <tr key={k}><th scope="row">{label}</th>{r.years.map((y) => (
                    <td key={y.period_end} style={NUM} title={y[k].source ?? y[k].missing_reason ?? undefined}>{inMillions(y[k])} <sup>{TAG[y[k].provenance]}</sup></td>
                  ))}</tr>
                ))}
                {RATIOS.map(([k, label]) => (
                  <tr key={k}><th scope="row"><b>{label}</b></th>{r.years.map((y) => (
                    <td key={y.period_end} style={NUM} title={y[k].source ?? y[k].missing_reason ?? undefined}><b>{y[k].display ?? "—"}</b></td>
                  ))}</tr>
                ))}
              </tbody>
            </table>
            {gaps.map(([k, label]) => (
              <p key={k} className="missing" style={{ overflowWrap: "anywhere" }}>{label} is missing for the latest year: {last[k].missing_reason}</p>
            ))}
            <p className="meta">Negative net debt means more cash than debt. S = sourced, C = calculated, A = your assumption. Hover a figure for its source.</p>
          </div>
        </>
      )}

      <form className="panel form" style={{ marginTop: 40 }} onSubmit={onSubmit} aria-labelledby="credit-title">
        <label className="field">Maximum net debt ÷ EBITDA (x)<input name="max_leverage" inputMode="decimal" autoComplete="off" placeholder="from the loan agreement" /></label>
        <label className="field">Minimum EBITDA ÷ interest (x)<input name="min_cover" inputMode="decimal" autoComplete="off" placeholder="from the loan agreement" /></label>
        <span />
        {AMOUNTS.map(([k, label]) => (
          <label key={k} className="field">{label}, latest year ({r?.currency ?? "reporting currency"} millions)
            <input name={k} inputMode="decimal" autoComplete="off" placeholder="blank = annual report" />
          </label>
        ))}
        <div className="form-actions">
          <button className="button" disabled={busy}>{busy ? "Working…" : "Test covenants"}</button>
          <button className="button" type="button" disabled={busy || !r} onClick={onDownload}>Download Excel</button>
        </div>
        <p className="meta field-wide">
          Covenant limits aren&apos;t in the stored annual-report data, so they are your assumption. Loan agreements often define EBITDA and debt
          their own way, for example without IFRS 16 leases. IFRS finance costs can include lease and pension interest, which lowers cover.
          Year-end debt can hide a higher level during the year. Not a credit rating or investment advice.
        </p>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}
