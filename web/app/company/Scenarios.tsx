"use client";

import { apiFailure } from "@/lib/api";
import { useState, type FormEvent, type MouseEvent, type RefObject } from "react";
import { NUM, post, type MoneyOut, type Tag } from "./CompanyDcf";

type Scenario = { name: string; start_growth: Tag; ebit_margin: Tag; value_per_share: Tag & { value: MoneyOut | null }; upside: Tag };

// Bear / base / bull on the same model: the base case is the DCF form above as it stands.
export default function Scenarios({ ticker, form, body }: {
  ticker: string; form: RefObject<HTMLFormElement | null>; body: (el: HTMLFormElement) => object;
}) {
  const [rows, setRows] = useState<Scenario[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onDownload(e: MouseEvent<HTMLButtonElement>) {
    if (!form.current) return;
    setBusy(true);
    setError(null);
    try {
      const shifts = Object.fromEntries(new FormData(e.currentTarget.form!));
      const res = await fetch(`/api/companies/${encodeURIComponent(ticker)}/scenarios.xlsx`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body(form.current), ...shifts }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "scenarios.xlsx";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!form.current) return;
    setBusy(true);
    setError(null);
    try {
      const shifts = Object.fromEntries(new FormData(e.currentTarget));
      setRows(await post(`/api/companies/${encodeURIComponent(ticker)}/scenarios`, { ...body(form.current), ...shifts }));
    } catch (err) {
      setRows(null);
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <p className="eyebrow">Scenarios: bear, base, bull</p>
      <p className="meta">
        The base case is your DCF above. Bull adds the shifts to starting revenue growth and EBIT margin, bear takes them
        off; every other input stays. The shifts are your assumption: pick them from the company&apos;s own history or
        guidance, not to reach a value.
      </p>
      <form className="form" onSubmit={onSubmit} aria-label="Scenario shifts">
        <label className="field">Growth shift (points)<input name="growth_shift" defaultValue="2" inputMode="decimal" autoComplete="off" required /></label>
        <label className="field">Margin shift (points)<input name="margin_shift" defaultValue="2" inputMode="decimal" autoComplete="off" required /></label>
        <div className="form-actions"><button className="button" disabled={busy}>{busy ? "Running three DCFs…" : "Run scenarios"}</button>
          <button type="button" className="button" style={{ marginLeft: 8 }} disabled={busy} onClick={onDownload}>Download Excel</button></div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {rows && (
        <table className="ledger">
          <thead>
            <tr><th scope="col">Case</th><td style={NUM}><b>Starting growth</b></td><td style={NUM}><b>EBIT margin</b></td><td style={NUM}><b>Value per share</b></td><td style={NUM}><b>vs price</b></td></tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.name} className={s.name === "base" ? "ledger-total" : undefined}>
                <th scope="row">{s.name[0].toUpperCase() + s.name.slice(1)}</th>
                <td style={NUM}>{s.start_growth.display ?? "—"}</td>
                <td style={NUM}>{s.ebit_margin.display ?? "—"}</td>
                <td style={NUM} title={s.value_per_share.missing_reason ?? undefined}>
                  {s.value_per_share.value ? `${s.value_per_share.value.display} ${s.value_per_share.value.currency}` : "—"}
                </td>
                <td style={NUM}>{s.upside.display ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
