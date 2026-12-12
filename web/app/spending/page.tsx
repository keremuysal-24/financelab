"use client";

import Link from "next/link";
import { useEffect, useState, type ChangeEvent } from "react";

// Every number is calculated by the API and arrives as a string; the browser only shows it.
type MoneyOut = { value: string; display: string; currency: string };
type Tag = { value: string | null; display: string | null; missing_reason: string | null };
type Summary = { month: string; income: MoneyOut; spending: MoneyOut; net: MoneyOut; own_transfers: MoneyOut; savings_rate: Tag; by_category: Record<string, MoneyOut> };
type BudgetLine = { category: string; budget: MoneyOut; actual: MoneyOut; remaining: MoneyOut };
type Report = {
  transactions: number; currency: string; uncategorised: number;
  months: { summary: Summary; budget: BudgetLine[] }[];
  recurring: { counterparty: string; amount: MoneyOut; months: number; last: string }[];
};

const BUDGETS_KEY = "finlab.spending.budgets"; // kept in this browser only
const OWN_KEY = "finlab.spending.own-accounts"; // likewise: your own name is personal data
const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;
const monthName = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export default function SpendingPage() {
  // the upload as the API takes it: XML as text, a binary .xls as base64
  const [statement, setStatement] = useState<{ statement: string } | { file_base64: string } | null>(null);
  const [budgets, setBudgets] = useState<Record<string, string>>({});
  const [own, setOwn] = useState(""); // comma-separated names on your own other accounts
  const [report, setReport] = useState<Report | null>(null);
  const [month, setMonth] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(BUDGETS_KEY);
      if (saved) setBudgets(JSON.parse(saved)); // eslint-disable-line react-hooks/set-state-in-effect -- read once from storage
      setOwn(localStorage.getItem(OWN_KEY) ?? "");
    } catch { /* unreadable storage: start without budgets */ }
  }, []);

  async function analyze(upload: NonNullable<typeof statement>, b: Record<string, string>, o = own) {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/spending/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...upload, budgets: b, own_accounts: o.split(",") }),
      });
      const data = await res.json();
      if (!res.ok) {
        setReport(null);
        setError(typeof data.detail === "string" ? data.detail : "Could not read the statement.");
      } else {
        setReport(data);
        setMonth((m) => (m < data.months.length ? m : data.months.length - 1));
      }
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    let upload: NonNullable<typeof statement>;
    if (/\.xls$/i.test(file.name)) {
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (const byte of bytes) binary += String.fromCharCode(byte);
      upload = { file_base64: btoa(binary) };
    } else {
      upload = { statement: await file.text() };
    }
    setStatement(upload);
    setMonth(Number.MAX_SAFE_INTEGER); // open on the latest month
    analyze(upload, budgets);
  }

  function onBudget(category: string, value: string) {
    const next = { ...budgets, [category]: value };
    if (!value.trim()) delete next[category];
    setBudgets(next);
    localStorage.setItem(BUDGETS_KEY, JSON.stringify(next));
  }

  const m = report?.months[month];
  const categories = m ? [...new Set([...Object.keys(m.summary.by_category), ...Object.keys(budgets)])] : [];
  const line = (c: string) => m?.budget.find((b) => b.category === c);

  return (
    <main className="page">
      <header className="page-header">
        <h1>Spending</h1>
        <p className="lede">
          Where the money went, month by month: income, spending per category, savings rate, recurring payments and
          budget vs actual. Transparent rules, not financial advice.
        </p>
      </header>

      <div className="panel">
        <p className="eyebrow">Statement</p>
        <label className="field">
          CAMT.053 file (XML) from your bank&apos;s download page, or an ABN AMRO XLS export
          <input type="file" accept=".xml,.xls,application/xml,text/xml,application/vnd.ms-excel" onChange={onFile} />
        </label>
        <label className="field">
          Your own accounts (names, comma-separated)
          <input value={own} placeholder="e.g. the name on your savings account"
            onChange={(e) => { setOwn(e.target.value); localStorage.setItem(OWN_KEY, e.target.value); }}
            onBlur={() => statement && analyze(statement, budgets)} />
        </label>
        <p className="meta">
          The file goes only to the finlab API on this computer, is read in memory and is not stored. Budgets stay in this
          browser. Never commit a bank export to the repository.
        </p>
        {busy && <p className="meta" role="status">Reading…</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>

      {report && report.months.length > 0 && m && (
        <>
          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">{report.transactions} booked transactions · {report.currency}</p>
            <table className="ledger">
              <thead>
                <tr><th scope="col">Month</th><td style={NUM}><b>Income</b></td><td style={NUM}><b>Spending</b></td><td style={NUM}><b>Net</b></td><td style={NUM}><b>Savings rate</b></td><td style={NUM}><b>Own transfers</b></td></tr>
              </thead>
              <tbody>
                {report.months.map((r, i) => (
                  <tr key={r.summary.month} aria-current={i === month ? "true" : undefined}>
                    <th scope="row">
                      <button type="button" onClick={() => setMonth(i)} style={{ background: "none", border: 0, padding: 0, font: "inherit", cursor: "pointer", fontWeight: i === month ? 700 : 400 }}>
                        {monthName(r.summary.month)}
                      </button>
                    </th>
                    <td style={NUM}>{r.summary.income.display}</td>
                    <td style={NUM}>{r.summary.spending.display}</td>
                    <td style={NUM}>{r.summary.net.display}</td>
                    <td style={NUM} title={r.summary.savings_rate.missing_reason ?? undefined}>{r.summary.savings_rate.display ?? "—"}</td>
                    <td style={NUM}>{r.summary.own_transfers.display}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="meta">
              Savings rate = (income − spending) ÷ income; blank in a month without income. Money back from someone you paid
              in this file is a refund: it lowers that category&apos;s spending, not income. Own transfers (net moved to your
              own accounts) are in neither. Click a month for its categories.
            </p>
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">{monthName(m.summary.month)}: spending by category vs your budget</p>
            <table className="ledger">
              <thead>
                <tr><th scope="col">Category</th><td style={NUM}><b>Spent</b></td><td style={NUM}><b>Budget / month</b></td><td style={NUM}><b>Left</b></td></tr>
              </thead>
              <tbody>
                {categories.map((c) => {
                  const b = line(c);
                  return (
                    <tr key={c}>
                      <th scope="row">{c}</th>
                      <td style={NUM}>{m.summary.by_category[c]?.display ?? "0.00"}</td>
                      <td style={NUM}>
                        <input aria-label={`Monthly budget for ${c}`} value={budgets[c] ?? ""} onChange={(e) => onBudget(c, e.target.value)}
                               inputMode="decimal" placeholder="—" style={{ width: 90, textAlign: "right" }} />
                      </td>
                      <td style={NUM}>{b ? (b.remaining.value.startsWith("-") ? <b>{b.remaining.display}</b> : b.remaining.display) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
              <button type="button" className="button" disabled={busy || !statement} onClick={() => statement && analyze(statement, budgets)}>
                {busy ? "Updating…" : "Update budget vs actual"}
              </button>
              <p className="meta" style={{ margin: 0 }}>Left = budget − spent; bold when over budget. Budgets are your assumptions.</p>
            </div>
            {report.uncategorised > 0 && (
              <p className="meta">
                {report.uncategorised} outgoing transactions matched no rule and count as Uncategorised. Add patterns in
                src/financelab/services/data/spending_rules.json.
              </p>
            )}
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Recurring payments: same payee and amount in 3+ months</p>
            {report.recurring.length === 0 ? (
              <p className="meta">None found.</p>
            ) : (
              <table className="ledger">
                <thead><tr><th scope="col">Payee</th><td style={NUM}><b>Amount</b></td><td style={NUM}><b>Months</b></td><td style={NUM}><b>Last</b></td></tr></thead>
                <tbody>
                  {report.recurring.map((r) => (
                    <tr key={`${r.counterparty} ${r.amount.value}`}>
                      <th scope="row">{r.counterparty}</th><td style={NUM}>{r.amount.display}</td><td style={NUM}>{r.months}</td><td style={NUM}>{r.last}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="meta">Subscriptions and standing orders worth a second look. A price change splits one into two rows.</p>
          </div>
        </>
      )}
      <p className="meta"><Link href="/">← Home</Link></p>
    </main>
  );
}
