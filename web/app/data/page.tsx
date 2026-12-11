"use client";

import Link from "next/link";
import ToolHero from "@/components/ToolHero";
import { SECTIONS } from "@/lib/sections";
import { Fragment, useEffect, useState, ViewTransition } from "react";

const HERO = SECTIONS.find((s) => s.slug === "data")!.hero!;

// Values arrive as strings from the API so they are never turned into floats.
type Gap = { after: string; resumes: string; business_days: number; likely_holiday: boolean };
type Stale = { start: string; end: string; closes: number };
type Outlier = { day: string; previous: string; move: { value: string; display: string } };
type Quality = {
  first: string; last: string; observations: number; frequency: string; age_business_days: number; behind: boolean; gaps: Gap[]; stale_runs: Stale[];
  outliers: { value: Outlier[] | null; missing_reason: string | null }; issues: number;
};
type Stored = { table: string; series: string; observations: number; first: string; last: string; last_loaded: string; sources: string[];
  overdue_days: { value: number | null; missing_reason: string | null } };
type ImportRun = { dataset: string; status: string; rows: number | null; added: number | null; error: string | null; finished_at: string };
type Row = { symbol: string; source: string | null; currencies: string[]; last_loaded: string; quality: Quality; issues: number };

const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;
const ROW_BUTTON = { background: "none", border: 0, padding: 0, font: "inherit", color: "inherit", cursor: "pointer", textAlign: "left" } as const;

export default function DataPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [stored, setStored] = useState<Stored[] | null>(null);
  const [runs, setRuns] = useState<ImportRun[] | null>(null);

  useEffect(() => {
    fetch("/api/data/quality")
      .then(async (res) => {
        const data = await res.json();
        if (res.ok) setRows(data);
        else setError(typeof data.detail === "string" ? data.detail : "Could not build the report.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
    fetch("/api/data/imports").then((res) => (res.ok ? res.json() : null)).then(setRuns).catch(() => {});
    fetch("/api/data/inventory").then((res) => (res.ok ? res.json() : null)).then(setStored).catch(() => {});
  }, []);

  return (
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
    {/* Photo: panumas nikhomkhai on Pexels (pexels.com/photo/37730212), free under the Pexels licence */}
    <ToolHero src={HERO} title="data" kind="Data quality" tag="Stored prices" />
    <main className="tool-body tool-sheet">
      <section className="tool-intro">
        <div>
          <p className="tool-label">What it answers:</p>
          <p className="tool-summary">
            Can the stored prices be trusted? Before a price goes into a risk report or a fund&apos;s NAV, a data team
            checks it: is a period missing, has the price stopped moving, is a jump real or a bad tick, is the feed up to
            date, and is it all in one currency. Every flag is a question to check, not proof of an error: a big move on
            an earnings day is real. The load time per series is the audit trail of what was loaded when.
          </p>
        </div>
        <div>
          <p className="tool-label">Inputs:</p>
          <p className="tool-list">Every stored price series<br />(one per ticker and source)</p>
        </div>
        <div>
          <p className="tool-label">Checks:</p>
          <p className="tool-list">Gaps<br />Stale runs<br />Outliers<br />Feed age<br />Currency<br />Overdue series<br />Import log</p>
        </div>
      </section>

      {error && <p className="error" role="alert">{error}</p>}
      {!rows && !error && <p className="meta" role="status">Checking every stored series…</p>}

      {rows && (
        <>
          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Price series, most issues first</p>
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Series</th><td style={NUM}><b>Closes</b></td><td style={NUM}><b>From – to</b></td>
                  <td style={NUM}><b>Behind</b></td><td style={NUM}><b>Gaps</b></td><td style={NUM}><b>Stale</b></td>
                  <td style={NUM}><b>Outliers</b></td><td style={NUM}><b>Issues</b></td>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const q = r.quality;
                  const real = q.gaps.filter((g) => !g.likely_holiday).length;
                  const holidays = q.gaps.length - real;
                  const key = `${r.symbol} ${r.source}`;
                  return (
                    <Fragment key={key}>
                    <tr>
                      <th scope="row">
                        <button type="button" style={ROW_BUTTON} aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>
                          {open === key ? "▾" : "▸"} {r.symbol} · {q.frequency} · {r.currencies.join(" + ")}
                        </button>
                      </th>
                      <td style={NUM}>{q.observations}</td>
                      <td style={NUM}>{q.first} – {q.last}</td>
                      <td style={NUM}>{q.behind ? <b>{days(q.age_business_days)}</b> : days(q.age_business_days)}</td>
                      <td style={NUM}>{real}{holidays > 0 && <span className="meta"> (+{holidays} holiday{holidays > 1 ? "s" : ""})</span>}</td>
                      <td style={NUM}>{q.stale_runs.length}</td>
                      <td style={NUM}>{q.outliers.value ? q.outliers.value.length : <span title={q.outliers.missing_reason ?? undefined}>—</span>}</td>
                      <td style={NUM}>{r.issues > 0 ? <b>{r.issues}</b> : "0"}</td>
                    </tr>
                    {open === key && <tr><td colSpan={8} style={{ textAlign: "left" }}><Detail r={r} /></td></tr>}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
            <p className="meta">
              Gap: closes at least twice the usual spacing apart, in business days. One or two missing weekdays on a daily
              series count as likely exchange holidays, not an issue (no holiday calendar is used). Stale: 3+ identical closes in
              a row. Outlier: a return more than 5 robust standard deviations (1.4826 × median absolute deviation) from the
              median. Behind: business days since the last close, in bold (and an issue) when more than the usual spacing plus 5 days.
              Two currencies in one series is an issue: returns across them would mix currencies. Open a row for the dates.
            </p>
          </div>
          <p className="meta">Prices: Yahoo Finance (unofficial, personal use). Calculated checks; nothing is changed or deleted.</p>
        </>
      )}

      {stored && (
        <div className="panel" style={{ overflowX: "auto" }}>
          <p className="eyebrow">Rates and macro series: what is stored, through when, loaded when</p>
          <table className="ledger">
            <thead>
              <tr><th scope="col">Series</th><td style={NUM}><b>Rows</b></td><td style={NUM}><b>From – to</b></td><td style={NUM}><b>Last loaded</b></td><td style={NUM}><b>Overdue</b></td><td style={NUM}><b>Source</b></td></tr>
            </thead>
            <tbody>
              {stored.map((s) => (
                <tr key={`${s.table} ${s.series}`}>
                  <th scope="row">{s.series}</th>
                  <td style={NUM}>{s.observations}</td>
                  <td style={NUM}>{s.first} – {s.last}</td>
                  <td style={NUM}>{new Date(s.last_loaded).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}</td>
                  <td style={NUM} title={s.overdue_days.missing_reason ?? undefined}>
                    {s.overdue_days.value === null ? "not judged" : s.overdue_days.value > 0 ? <b>{days(s.overdue_days.value)}</b> : "current"}
                  </td>
                  <td style={{ paddingLeft: 16, textAlign: "left" }} className="meta" title={s.sources.join("\n")}>
                    {s.sources[0] ?? "none recorded"}{s.sources.length > 1 ? ` (+${s.sources.length - 1} more)` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="meta">
            Overdue: calendar days past the date the next value was due, in bold. Due = the end of the last period + twice
            the usual spacing + 7 days for publication lags (a monthly series dated 1 Oct is due by early January). Not
            judged: the ECB deposit rate (a row only when it changes), finished SPF target years, and series with under 3
            values; hover for the reason. Hover a source for all of them.
          </p>
        </div>
      )}
      {runs && (
        <div className="panel" style={{ overflowX: "auto" }}>
          <p className="eyebrow">Import log: the latest 50 loads, newest first</p>
          {runs.length === 0 ? (
            <p className="meta">No imports recorded yet. Every load from now on writes a row here.</p>
          ) : (
            <table className="ledger">
              <thead>
                <tr><th scope="col">Dataset</th><td style={NUM}><b>Finished</b></td><td style={NUM}><b>Status</b></td><td style={NUM}><b>Rows</b></td><td style={NUM}><b>New</b></td></tr>
              </thead>
              <tbody>
                {runs.map((r, i) => (
                  <tr key={`${r.finished_at} ${i}`}>
                    <th scope="row">{r.dataset}</th>
                    <td style={NUM}>{new Date(r.finished_at).toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" })}</td>
                    <td style={NUM} title={r.error ?? undefined}>{r.status === "ok" ? "ok" : <b>failed</b>}</td>
                    <td style={NUM}>{r.rows ?? "not counted"}</td>
                    <td style={NUM}>{r.added ?? "not counted"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="meta">Rows: received from the source, new or already stored. New: rows that were not stored before, where the loader counts them. Hover a failed run for its error.</p>
        </div>
      )}
      <p className="sheet-foot"><Link href="/">← All tools</Link></p>
    </main>
    </div>
    </ViewTransition>
  );
}

const days = (n: number) => `${n} day${n === 1 ? "" : "s"}`;

function Detail({ r }: { r: Row }) {
  const q = r.quality;
  return (
    <ul className="meta">
      <li>Source: {r.source ?? "none recorded"} · last loaded {new Date(r.last_loaded).toLocaleString("en-GB")}</li>
      {q.gaps.map((g) => (
        <li key={g.after}>Gap: {g.after} → {g.resumes} ({g.business_days} business days){g.likely_holiday ? ", likely a holiday" : ""}</li>
      ))}
      {q.stale_runs.map((s) => <li key={s.start}>Stale: {s.closes} equal closes, {s.start} → {s.end}</li>)}
      {q.outliers.value?.map((o) => <li key={o.day}>Outlier: {o.move.display} from {o.previous} to {o.day}</li>)}
      {q.outliers.missing_reason && <li>Outliers not checked: {q.outliers.missing_reason}</li>}
    </ul>
  );
}
