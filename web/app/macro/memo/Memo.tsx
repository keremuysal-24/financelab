"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFailure } from "@/lib/api";
import css from "../../company/tear-sheet/tear-sheet.module.css";

// One printable A4 page, answer first (pyramid principle): three key messages, the figures behind them with their
// period and source, then the assumptions. The API writes the messages from the same figures; nothing is computed here.
type Tag = { value: string | null; display: string | null; provenance: string; source: string | null; missing_reason: string | null };
type Line = { label: string; figure: Tag; period: string };
type Memo = { as_of: string; messages: string[]; lines: Line[]; assumptions: string[]; sources: string[] };

function Figures({ lines }: { lines: Line[] }) {
  return (
    <table className={css.table}>
      <tbody>
        {lines.map((l) => (
          <tr key={l.label}>
            <th scope="row">{l.label} <span style={{ color: "#888", fontSize: "7.5pt" }}>{l.period}</span></th>
            <td>{l.figure.display ?? "—"}</td>
            <td className={css.tag}>{l.figure.value === null ? "—" : LETTER[l.figure.provenance]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
const LETTER: Record<string, string> = { SOURCED: "S", CALCULATED: "C", ESTIMATED: "E", ASSUMPTION: "A" };

export default function MacroMemo() {
  const [m, setM] = useState<Memo | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/memo")
      .then(async (res) => {
        const body = await res.json().catch(() => ({}));
        if (res.ok) setM(body);
        else setError(typeof body.detail === "string" ? body.detail : apiFailure(res.status));
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  if (error) return <main className={css.sheet}><p className="error" role="alert">{error}</p></main>;
  if (!m) return <main className={css.sheet}><p className="meta" role="status">Writing the memo…</p></main>;

  const half = Math.ceil(m.lines.length / 2);
  const missing = m.lines.filter((l) => l.figure.value === null);

  return (
    <main className={css.sheet}>
      <p className={css.actions}>
        <button className="button" onClick={() => print()}>Print / Save as PDF</button>{" "}
        <Link href="/macro">← Macro</Link>
      </p>

      <header className={css.top}>
        <p className={css.meta}>Macro memo · Netherlands and the euro area · as of {m.as_of}</p>
        <h1 className={css.name}>Where the Dutch economy and euro rates stand</h1>
      </header>

      <section className={css.answer}>
        {m.messages.length === 0 && <p className={css.headline}>No key messages: the data behind them isn&apos;t loaded.</p>}
        <ol style={{ margin: 0, paddingLeft: "5mm" }}>
          {m.messages.map((t) => <li key={t} className={css.headline} style={{ fontSize: "11pt", marginBottom: "1.5mm" }}>{t}</li>)}
        </ol>
      </section>

      <section>
        <h2 className={css.h}>The figures</h2>
        <div className={css.grid}>
          <Figures lines={m.lines.slice(0, half)} />
          <Figures lines={m.lines.slice(half)} />
        </div>
      </section>

      <section style={{ marginTop: "4mm" }}>
        <h2 className={css.h}>Assumptions</h2>
        <ul className={css.notes}>{m.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
        <h2 className={css.h}>Sources</h2>
        <ul className={css.notes}>
          {m.sources.map((src) => <li key={src}>{src}</li>)}
          {missing.map((l) => <li key={l.label}><b>{l.label}</b>: missing, {l.figure.missing_reason}</li>)}
        </ul>
      </section>

      <footer className={css.meta}>
        S sourced · C calculated · E estimated · A assumption · — missing. Describes the latest published data; not a
        forecast. Built by FinanceLab from public statistics.
      </footer>
    </main>
  );
}
