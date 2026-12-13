"use client";

import Link from "next/link";
import { Groups, type MonthGroups } from "./Groups";
import { useEffect, useState, type ChangeEvent } from "react";

// Every number is calculated by the API and arrives as a string; the browser only shows it.
type MoneyOut = { value: string; display: string; currency: string };
type Tag = { value: string | null; display: string | null; missing_reason: string | null };
type Summary = { month: string; income: MoneyOut; spending: MoneyOut; net: MoneyOut; own_transfers: MoneyOut; savings_rate: Tag; by_category: Record<string, MoneyOut> };
type BudgetLine = { category: string; budget: MoneyOut; actual: MoneyOut; remaining: MoneyOut };
type Report = {
  transactions: number; currency: string; uncategorised: number; categorised_share: Tag; categories: string[];
  uncategorised_payees: { name: string; pattern: string; payments: number; total: MoneyOut }[];
  months: { summary: Summary; budget: BudgetLine[]; groups: MonthGroups }[];
  recurring: { counterparty: string; amount: MoneyOut; months: number; last: string }[];
  groups: string[];
  suggestions: Record<string, Suggestion>; // keyed by payee pattern
  large_payment_fence: { value: MoneyOut | null; missing_reason: string | null };
  large_payments: { booked: string; counterparty: string; amount: MoneyOut; category: string }[];
};
type Suggestion = { category: string; reason: string };

const BUDGETS_KEY = "finlab.spending.budgets"; // kept in this browser only
const OWN_KEY = "finlab.spending.own-accounts"; // likewise: your own name is personal data
const RULES_KEY = "finlab.spending.rules"; // your [category, pattern] rules; may hold names, so also browser-only
type RuleRow = [string, string];
const NUM = { whiteSpace: "nowrap", paddingLeft: 16 } as const;
const monthName = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export default function SpendingPage() {
  // the upload as the API takes it: XML as text, a binary .xls as base64
  const [statement, setStatement] = useState<{ statement: string } | { file_base64: string } | null>(null);
  const [budgets, setBudgets] = useState<Record<string, string>>({});
  const [own, setOwn] = useState(""); // comma-separated names on your own other accounts
  const [rules, setRules] = useState<RuleRow[]>([]);
  const [picks, setPicks] = useState<Record<string, string>>({}); // category typed per uncategorised payee
  const [draft, setDraft] = useState<RuleRow>(["", ""]); // a free-form rule being typed
  const [report, setReport] = useState<Report | null>(null);
  const [month, setMonth] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [extra, setExtra] = useState<Record<string, Suggestion>>({}); // from KvK, keyed by payee pattern
  const [asking, setAsking] = useState<string | null>(null); // "kvk" while the lookup runs

  useEffect(() => {
    try {
      const saved = localStorage.getItem(BUDGETS_KEY);
      if (saved) setBudgets(JSON.parse(saved)); // eslint-disable-line react-hooks/set-state-in-effect -- read once from storage
      setOwn(localStorage.getItem(OWN_KEY) ?? "");
      setRules(JSON.parse(localStorage.getItem(RULES_KEY) ?? "[]"));
    } catch { /* unreadable storage: start without budgets */ }
  }, []);

  async function analyze(upload: NonNullable<typeof statement>, b: Record<string, string>, o = own, rl = rules) {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/spending/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...upload, budgets: b, own_accounts: o.split(","), rules: rl }),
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

  const body = (upload: NonNullable<typeof statement>) =>
    JSON.stringify({ ...upload, budgets, own_accounts: own.split(","), rules });

  async function downloadExcel() {
    if (!statement) return;
    const res = await fetch("/api/spending/analyze.xlsx", { method: "POST", headers: { "Content-Type": "application/json" }, body: body(statement) });
    if (!res.ok) return setError("Could not build the Excel file.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = "spending.xlsx";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  // KvK lookup, only on a click: one payee name per lookup, nothing else.
  async function askKvk() {
    if (!report) return;
    const open = report.uncategorised_payees.filter((p) => !suggestion(p.pattern)).slice(0, 20);
    setAsking("kvk");
    setError(null);
    try {
      const res = await fetch("/api/spending/suggest", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ names: open.map((p) => p.name) }),
      });
      const data = await res.json();
      if (!res.ok) return setError(typeof data.detail === "string" ? data.detail : "The lookup failed.");
      const byName = Object.fromEntries(open.map((p) => [p.name, p.pattern]));
      setExtra((x) => ({ ...x, ...Object.fromEntries(Object.entries(data as Record<string, Suggestion>).map(([n, v]) => [byName[n], v])) }));
    } catch {
      setError("Can't reach the finlab API.");
    } finally {
      setAsking(null);
    }
  }

  const suggestion = (pattern: string): Suggestion | undefined => report?.suggestions[pattern] ?? extra[pattern];

  function exportSettings() {
    const blob = new Blob([JSON.stringify({ rules, budgets, own_accounts: own }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "finlab-spending-settings.json";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function importSettings(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      const ok = (r: unknown): r is RuleRow => Array.isArray(r) && r.length === 2 && r.every((x) => typeof x === "string");
      const imported: RuleRow[] = Array.isArray(data.rules) ? data.rules.filter(ok) : [];
      const merged = [...imported, ...rules.filter((r) => !imported.some((i) => i[1] === r[1]))];
      if (data.budgets && typeof data.budgets === "object") {
        const b = Object.fromEntries(Object.entries(data.budgets).filter(([, v]) => typeof v === "string")) as Record<string, string>;
        setBudgets(b);
        localStorage.setItem(BUDGETS_KEY, JSON.stringify(b));
      }
      if (typeof data.own_accounts === "string") {
        setOwn(data.own_accounts);
        localStorage.setItem(OWN_KEY, data.own_accounts);
      }
      saveRules(merged);
    } catch {
      setError("That file is not a FinanceLab settings file.");
    }
    e.target.value = "";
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

  function saveRules(next: RuleRow[]) {
    setRules(next);
    localStorage.setItem(RULES_KEY, JSON.stringify(next));
    if (statement) analyze(statement, budgets, own, next);
  }

  function addRule(category: string, pattern: string) {
    const rule: RuleRow = [category.trim(), pattern.trim().toLowerCase()];
    if (!rule[0] || rule[1].length < 3) return;
    saveRules([rule, ...rules.filter((r) => r[1] !== rule[1])]); // newest first; one rule per pattern
  }

  function onBudget(category: string, value: string) {
    const next = { ...budgets, [category]: value };
    if (!value.trim()) delete next[category];
    setBudgets(next);
    localStorage.setItem(BUDGETS_KEY, JSON.stringify(next));
  }

  const m = report?.months[month];
  // a budget named after a group (e.g. "Eating & going out") is shown in Exhibit 2, not in the category table
  const categories = m ? [...new Set([...Object.keys(m.summary.by_category),
    ...Object.keys(budgets).filter((c) => !report?.groups.includes(c) || c in m.summary.by_category)])] : [];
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
                <tr><th scope="col">Month</th><td style={NUM}><b>Income</b></td><td style={NUM}><b>Spending</b></td><td style={NUM}><b>Net</b></td><td style={NUM}><b>Savings rate</b></td><td style={NUM}><b>Own transfers &amp; investing</b></td></tr>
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
              in this file is a refund: it lowers that category&apos;s spending, not income. Own transfers and investing (net moved to your
              own accounts or investments) are in neither. Click a month for its categories.
            </p>
          </div>

          <Groups months={report.months} index={month} onMonth={setMonth} budgets={budgets} onBudget={onBudget}
            onBudgetDone={() => statement && analyze(statement, budgets)} />

          <div className="panel" style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" className="button" disabled={busy || !statement} onClick={downloadExcel}>Download Excel (live formulas)</button>
            <p className="meta" style={{ margin: 0 }}>
              Every transaction with its category and group; group totals, fixed share, savings rate and the 3-month variance as
              formulas, with a check row against these figures. Contains your transactions: keep the file private.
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
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">
              Categorised: {report.categorised_share.display ?? "—"} of money spent · {report.uncategorised} payments
              to {report.uncategorised_payees.length} payees uncategorised
            </p>
            {report.uncategorised_payees.length === 0 ? (
              <p className="meta">Every payment matched a rule.</p>
            ) : (
              <table className="ledger">
                <thead><tr><th scope="col">Payee (largest first)</th><td style={NUM}><b>Payments</b></td><td style={NUM}><b>Total</b></td><td style={NUM}><b>Suggested (a guess)</b></td><td style={NUM}><b>Category</b></td></tr></thead>
                <tbody>
                  {report.uncategorised_payees.slice(0, 40).map((p) => (
                    <tr key={p.pattern}>
                      <th scope="row">{p.name} <span className="meta">· rule “{p.pattern}”</span></th>
                      <td style={NUM}>{p.payments}</td>
                      <td style={NUM}>{p.total.display}</td>
                      <td style={{ paddingLeft: 16 }}>
                        {(() => {
                          const sg = suggestion(p.pattern);
                          return sg ? (
                            <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
                              <span><b>{sg.category}</b><br /><span className="meta" style={{ fontSize: 12 }}>{sg.reason}</span></span>
                              <button type="button" className="button" disabled={busy} onClick={() => addRule(sg.category, p.pattern)}>Accept</button>
                            </span>
                          ) : <span className="meta">—</span>;
                        })()}
                      </td>
                      <td style={NUM}>
                        <input list="spending-categories" aria-label={`Category for ${p.name}`} value={picks[p.pattern] ?? ""}
                          onChange={(e) => setPicks({ ...picks, [p.pattern]: e.target.value })} style={{ width: 150 }} />{" "}
                        <button type="button" className="button" disabled={busy || !(picks[p.pattern] ?? "").trim() || p.pattern.length < 3}
                          onClick={() => addRule(picks[p.pattern], p.pattern)}>Add rule</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginTop: 12 }}>
              <button type="button" className="button" disabled={busy || !report.uncategorised_payees.some((p) => suggestion(p.pattern))}
                onClick={() => saveRules([...report.uncategorised_payees.flatMap((p) => { const sg = suggestion(p.pattern); return sg ? [[sg.category, p.pattern] as RuleRow] : []; }),
                  ...rules.filter((r) => !report.uncategorised_payees.some((p) => p.pattern === r[1]))])}>
                Accept all suggestions
              </button>
              <button type="button" className="button" disabled={busy || asking !== null} onClick={askKvk}>
                {asking === "kvk" ? "Looking up…" : "Look up in KvK (top 20, about €0.02 each)"}
              </button>
            </div>
            <p className="meta">
              Suggestions are guesses (ESTIMATED) learned from your own labels: a shared word with a payee you labelled, the
              same amount in 3+ months (a subscription), or the same card processor. Nothing changes until you accept one.
              KvK is asked only when you click: it gets one payee name per lookup, no amounts, account numbers or dates. It needs
              KVK_API_KEY in .env and returns the company&apos;s registered activity (SBI code).
            </p>
            {report.uncategorised_payees.length > 40 && (
              <p className="meta">…and {report.uncategorised_payees.length - 40} smaller payees; they move up as you add rules.</p>
            )}
            <datalist id="spending-categories">{report.categories.map((c) => <option key={c} value={c} />)}</datalist>
            <p className="meta">
              A rule matches whole words in the payee and description, ignoring case. Pick an existing category or type a new
              one. Investments and Own transfers are left out of spending.
            </p>
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">Your rules: checked before the built-in ones, top first; kept in this browser only</p>
            <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", marginBottom: 12 }}>
              <button type="button" className="button" onClick={exportSettings}>Save rules &amp; budgets to a file</button>
              <label className="field" style={{ margin: 0 }}>
                Load a saved file
                <input type="file" accept=".json,application/json" onChange={importSettings} />
              </label>
              <p className="meta" style={{ margin: 0 }}>So clearing the browser or switching laptops doesn&apos;t lose them. Loaded rules go on top.</p>
            </div>
            <table className="ledger">
              <tbody>
                {rules.map(([c, p], i) => (
                  <tr key={`${c}|${p}`}>
                    <th scope="row">“{p}”</th><td style={NUM}>{c}</td>
                    <td style={NUM}><button type="button" className="button" disabled={busy} onClick={() => saveRules(rules.filter((_, j) => j !== i))}>Remove</button></td>
                  </tr>
                ))}
                <tr>
                  <th scope="row"><input aria-label="New rule: words to match" placeholder="words to match, e.g. university shop" value={draft[1]} onChange={(e) => setDraft([draft[0], e.target.value])} /></th>
                  <td style={NUM}><input list="spending-categories" aria-label="New rule: category" placeholder="category" value={draft[0]} onChange={(e) => setDraft([e.target.value, draft[1]])} style={{ width: 150 }} /></td>
                  <td style={NUM}><button type="button" className="button" disabled={busy || !draft[0].trim() || draft[1].trim().length < 3}
                    onClick={() => { addRule(draft[0], draft[1]); setDraft(["", ""]); }}>Add</button></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">
              Large one-off payments: above {report.large_payment_fence.value?.display ?? "—"} (Q3 × (Q3 ÷ Q1)³ of all your payment sizes)
            </p>
            {report.large_payment_fence.value === null ? (
              <p className="meta">{report.large_payment_fence.missing_reason}</p>
            ) : report.large_payments.length === 0 ? (
              <p className="meta">None: no payment is far above your usual size.</p>
            ) : (
              <table className="ledger">
                <thead><tr><th scope="col">Date</th><td style={NUM}><b>Payee</b></td><td style={NUM}><b>Category</b></td><td style={NUM}><b>Amount</b></td></tr></thead>
                <tbody>
                  {report.large_payments.map((p) => (
                    <tr key={`${p.booked} ${p.counterparty} ${p.amount.value}`}>
                      <th scope="row">{p.booked}</th><td style={NUM}>{p.counterparty}</td><td style={NUM}>{p.category}</td><td style={NUM}>{p.amount.display}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="meta">
              Q1 and Q3 are the 25th and 75th percentile of your payment sizes. Measured in ratios because most payments are small: a plain Q3 + 3 × (Q3 − Q1) would flag ordinary shopping. Recurring payments (rent) are left out.
              A one-off lifts its group&apos;s month and the next 3 months&apos; average: read Exhibit 2 with these in mind.
            </p>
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
