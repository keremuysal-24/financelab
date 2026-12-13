"use client";

import { useState, type ReactNode } from "react";
import { AXIS, LABEL } from "@/lib/chart";

// Every number arrives from the API as a string; this file only draws it.
// Consulting exhibit layout: number + action title (the so-what), unit line, chart, source line.
type MoneyOut = { value: string; display: string; currency: string };
type Tag<T> = { value: T | null; display: string | null; missing_reason: string | null };
type GroupLine = {
  group: string; kind: "fixed" | "variable"; amount: MoneyOut; share: Tag<string>;
  average_3m: Tag<MoneyOut>; change: Tag<MoneyOut>; categories: Record<string, MoneyOut>;
};
export type MonthGroups = { groups: GroupLine[]; fixed: MoneyOut; variable: MoneyOut; fixed_share: Tag<string> };
type BudgetLine = { category: string; budget: MoneyOut; actual: MoneyOut; remaining: MoneyOut };
type Month = {
  summary: { month: string; spending: MoneyOut; savings_rate: Tag<string> }; groups: MonthGroups; budget: BudgetLine[];
};
type BudgetProps = { budgets: Record<string, string>; onBudget: (name: string, value: string) => void; onBudgetDone: () => void };

const FIXED = "var(--figure)";
const VARIABLE = "#9a958c"; // neutral grey: variable spend is the "rest", fixed is the accent
const ADVERSE = "#dc3c3d"; // status colours, always next to ▲/▼ and a signed number
const FAVOURABLE = "#0aac23";
const HAIR = { stroke: "currentColor", strokeOpacity: 0.25, strokeWidth: 1 } as const;
const NUM = { whiteSpace: "nowrap", paddingLeft: 16, textAlign: "right" } as const;

const label = (iso: string, style: "long" | "short") =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { month: style, year: style === "long" ? "numeric" : "2-digit", timeZone: "UTC" });
// Charts show whole units, like a slide; the table keeps cents.
const whole = (m: MoneyOut) => Math.round(Number(m.value)).toLocaleString("en-GB");
const signed = (m: MoneyOut) => (Number(m.value) > 0 ? `+${m.display}` : m.display);

function Exhibit({ n, title, unit, children }: { n: number; title: ReactNode; unit: string; children: ReactNode }) {
  return (
    <figure style={{ margin: "0 0 40px" }}>
      <p className="eyebrow" style={{ margin: "0 0 4px" }}>Exhibit {n}</p>
      <p style={{ fontSize: 18, fontWeight: 700, margin: "0 0 2px", maxWidth: "70ch" }}>{title}</p>
      <p className="meta" style={{ margin: "0 0 12px" }}>{unit}</p>
      <div style={{ borderTop: "2px solid currentColor", paddingTop: 14 }}>{children}</div>
      <figcaption className="meta" style={{ fontSize: 12 }}>Source: your uploaded bank statement; FinanceLab analysis.</figcaption>
    </figure>
  );
}

const Legend = ({ total }: { total?: boolean }) => (
  <p className="meta" style={{ marginTop: 4 }}>
    <span style={{ color: FIXED }}>■</span> fixed (housing, insurance, subscriptions, tuition) · <span style={{ color: VARIABLE }}>■</span> variable
    {total && <> · <span>■</span> subtotal</>}
  </p>
);

export function Groups({ months, index, onMonth, ...budget }: { months: Month[]; index: number; onMonth: (i: number) => void } & BudgetProps) {
  const m = months[index];
  const g = m.groups;
  const cur = m.summary.spending.currency;
  const name = label(m.summary.month, "long");
  const top = g.groups[0];
  const rising = g.groups
    .filter((l) => l.change.value && Number(l.change.value.value) > 0)
    .sort((a, b) => Number(b.change.value!.value) - Number(a.change.value!.value))[0];
  const hasAverage = g.groups.some((l) => l.average_3m.value);

  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <p className="eyebrow">Where the money went</p>
      {!top ? (
        <p className="meta">No spending this month.</p>
      ) : (
        <>
          <Exhibit n={1} unit={`Spending build-up by group, ${cur}, ${name}`}
            title={<>Fixed costs were {g.fixed_share.display ?? "—"} of the {m.summary.spending.display} spent; {top.group} was the largest item</>}>
            <Waterfall m={m} />
            <Legend total />
          </Exhibit>

          <Exhibit n={2} unit={`${cur}, ${name} against the average of the 3 months before`}
            title={!hasAverage ? "Not enough history yet for a 3-month comparison"
              : rising ? <>{rising.group} is furthest above its 3-month average ({signed(rising.change.value!)})</>
              : "Every group is at or below its 3-month average"}>
            <Variance g={g} total={m.summary.spending} lines={m.budget} {...budget} />
          </Exhibit>

          <Exhibit n={3} unit={`Spending per month, ${cur}; fixed share under each month. Click a column to open that month.`}
            title={<>Monthly spending, {label(months[0].summary.month, "long")} – {label(months[months.length - 1].summary.month, "long")}</>}>
            <Monthly months={months} index={index} onMonth={onMonth} />
            <Legend />
          </Exhibit>

          <Exhibit n={4} unit="Savings rate per month = (income − spending) ÷ income; a gap where a month had no income"
            title={<>Savings rate was {m.summary.savings_rate.display ?? "not measurable"} in {name}</>}>
            <Savings months={months} index={index} onMonth={onMonth} />
          </Exhibit>
        </>
      )}
    </div>
  );
}

// Exhibit 1: a bridge that builds the month's total: fixed groups → fixed subtotal → variable groups → total.
function Waterfall({ m }: { m: Month }) {
  const g = m.groups;
  type Step = { name: string; value: MoneyOut; kind: "fixed" | "variable" | "subtotal" };
  const steps: Step[] = [
    ...g.groups.filter((l) => l.kind === "fixed").map((l) => ({ name: l.group, value: l.amount, kind: l.kind })),
    { name: "Fixed", value: g.fixed, kind: "subtotal" },
    ...g.groups.filter((l) => l.kind !== "fixed").map((l) => ({ name: l.group, value: l.amount, kind: l.kind })),
    { name: "Total", value: m.summary.spending, kind: "subtotal" },
  ];
  const max = Math.max(Number(m.summary.spending.value), 1);
  const SLOT = 76, BAR = 46, H = 200, TOP = 20, BOTTOM = 40;
  const W = Math.max(steps.length * SLOT, 640);
  const y = (v: number) => TOP + H - (Math.max(0, v) / max) * H;
  let run = 0;
  return (
    <svg viewBox={`0 0 ${W} ${TOP + H + BOTTOM}`} width="100%" style={{ maxWidth: W }} role="img"
      aria-label={`Spending build-up by group, ${label(m.summary.month, "long")}`}>
      <line x1={0} x2={W} y1={TOP + H} y2={TOP + H} {...HAIR} strokeOpacity={0.5} />
      {steps.map((s, i) => {
        const v = Number(s.value.value);
        const from = s.kind === "subtotal" ? 0 : run;
        const to = s.kind === "subtotal" ? v : run + v;
        run = to;
        const x = i * SLOT + (SLOT - BAR) / 2, c = x + BAR / 2;
        const fill = s.kind === "fixed" ? FIXED : s.kind === "variable" ? VARIABLE : "currentColor";
        const bold = s.kind === "subtotal" ? 700 : 400;
        const [l1, l2] = s.name.includes(" & ") ? [`${s.name.split(" & ")[0]} &`, s.name.split(" & ")[1]] : [s.name, ""];
        return (
          <g key={s.name}>
            <title>{`${s.name}: ${s.value.display}`}</title>
            <rect x={x} y={y(to)} width={BAR} height={Math.max(1, y(from) - y(to))} fill={fill} />
            {i < steps.length - 1 && <line x1={x + BAR} x2={x + SLOT} y1={y(to)} y2={y(to)} {...HAIR} />}
            <text x={c} y={y(to) - 5} textAnchor="middle" {...LABEL} fontSize={11} fontWeight={bold}>{whole(s.value)}</text>
            <text x={c} y={TOP + H + 14} textAnchor="middle" {...AXIS} fontSize={10} fontWeight={bold}>
              <tspan x={c}>{l1}</tspan>{l2 && <tspan x={c} dy={12}>{l2}</tspan>}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// Exhibit 2: an FP&A-style variance table with a diverging bar for the change vs the 3-month average.
function Variance({ g, total, lines, budgets, onBudget, onBudgetDone }: { g: MonthGroups; total: MoneyOut; lines: BudgetLine[] } & BudgetProps) {
  const [open, setOpen] = useState<string | null>(null);
  const BAR_W = 140;
  const maxAbs = Math.max(...g.groups.map((l) => Math.abs(Number(l.change.value?.value ?? 0))), 1);
  return (
    <>
      <table className="ledger">
        <thead>
          <tr>
            <th scope="col" style={{ whiteSpace: "nowrap" }}>Group (click to expand)</th><td style={NUM}><b>This month</b></td>
            <td style={NUM}><b>Share</b></td><td style={NUM}><b>3-month avg</b></td><td style={NUM}><b>Δ vs avg</b></td>
            <td style={{ paddingLeft: 16, textAlign: "center", width: BAR_W + 16 }}><b>▼ less · more ▲</b></td>
            <td style={NUM}><b>Budget / month</b></td><td style={NUM}><b>Left</b></td>
          </tr>
        </thead>
        <tbody>
          {g.groups.flatMap((l) => {
            const d = l.change.value ? Number(l.change.value.value) : null;
            const w = d === null ? 0 : (Math.abs(d) / maxAbs) * (BAR_W / 2);
            return [
              <tr key={l.group}>
                <th scope="row" style={{ whiteSpace: "nowrap" }}>
                  <button type="button" aria-expanded={open === l.group} onClick={() => setOpen(open === l.group ? null : l.group)}
                    style={{ background: "none", border: 0, padding: 0, font: "inherit", cursor: "pointer", color: "inherit" }}>
                    {open === l.group ? "▾" : "▸"} {l.group}
                  </button>
                  <span style={{ marginLeft: 8, fontSize: 11, color: "var(--muted)" }}>{l.kind}</span>
                </th>
                <td style={NUM}>{l.amount.display}</td>
                <td style={NUM}>{l.share.display ?? "—"}</td>
                <td style={NUM} title={l.average_3m.missing_reason ?? undefined}>{l.average_3m.value?.display ?? "—"}</td>
                <td style={NUM} title={l.change.missing_reason ?? undefined}>
                  {l.change.value ? `${d! > 0 ? "▲ " : d! < 0 ? "▼ " : ""}${signed(l.change.value)}` : "—"}
                </td>
                <td style={{ paddingLeft: 16 }}>
                  <svg width={BAR_W} height={14} aria-hidden="true">
                    <line x1={BAR_W / 2} x2={BAR_W / 2} y1={0} y2={14} {...HAIR} strokeOpacity={0.5} />
                    {d !== null && d !== 0 && (
                      <rect x={d > 0 ? BAR_W / 2 : BAR_W / 2 - w} y={3} width={w} height={8} fill={d > 0 ? ADVERSE : FAVOURABLE} />
                    )}
                  </svg>
                </td>
                <td style={NUM}>
                  <input aria-label={`Monthly budget for ${l.group}`} value={budgets[l.group] ?? ""} inputMode="decimal" placeholder="—"
                    onChange={(e) => onBudget(l.group, e.target.value)} onBlur={onBudgetDone} style={{ width: 80, textAlign: "right" }} />
                </td>
                <td style={NUM}>{(() => {
                  const b = lines.find((x) => x.category === l.group);
                  return b ? (b.remaining.value.startsWith("-") ? <b style={{ color: ADVERSE }}>▲ {b.remaining.display}</b> : b.remaining.display) : "—";
                })()}</td>
              </tr>,
              ...(open === l.group
                ? Object.entries(l.categories).map(([c, v]) => (
                    <tr key={`${l.group}/${c}`} className="meta">
                      <td style={{ paddingLeft: 24 }}>{c}</td><td style={NUM}>{v.display}</td><td /><td /><td /><td /><td /><td />
                    </tr>
                  ))
                : []),
            ];
          })}
          <tr style={{ borderTop: "2px solid currentColor" }}>
            <th scope="row">Total</th><td style={NUM}><b>{total.display}</b></td><td style={NUM}>100%</td><td /><td /><td /><td /><td />
          </tr>
        </tbody>
      </table>
      <p className="meta">Δ = this month − the average of the 3 months before (blank until the file has them). Red ▲ = more spent than usual.
        Budgets per group are your assumptions; Left = budget − this month (red when over).</p>
    </>
  );
}

// Exhibit 3: stacked columns (fixed at the base) with the total on top and the fixed share as a memo row.
function Monthly({ months, index, onMonth }: { months: Month[]; index: number; onMonth: (i: number) => void }) {
  const H = 170, SLOT = 46, BAR = 30, TOP = 18, BOTTOM = 44;
  const max = Math.max(...months.map((m) => Number(m.summary.spending.value)), 1);
  const h = (v: number) => (Math.max(0, v) / max) * H;
  const W = Math.max(months.length * SLOT, 640); // a fixed minimum, so few months don't blow up the text
  return (
    <svg viewBox={`0 0 ${W} ${TOP + H + BOTTOM}`} width="100%" style={{ maxWidth: W }} role="img" aria-label="Spending per month, fixed and variable">
      <line x1={0} x2={W} y1={TOP + H} y2={TOP + H} {...HAIR} strokeOpacity={0.5} />
      {months.map((m, i) => {
        const f = h(Number(m.groups.fixed.value)), v = h(Number(m.groups.variable.value));
        const x = i * SLOT + (SLOT - BAR) / 2, c = x + BAR / 2, on = i === index;
        return (
          <g key={m.summary.month} onClick={() => onMonth(i)} style={{ cursor: "pointer" }}>
            <title>{`${label(m.summary.month, "long")}: ${m.summary.spending.display} (fixed ${m.groups.fixed.display}, variable ${m.groups.variable.display})`}</title>
            <rect x={i * SLOT} y={0} width={SLOT} height={TOP + H + BOTTOM} fill="transparent" />
            <rect x={x} y={TOP + H - f} width={BAR} height={f} fill={FIXED} />
            <rect x={x} y={TOP + H - f - v} width={BAR} height={Math.max(0, v - 1)} fill={VARIABLE} />
            <text x={c} y={TOP + H - f - v - 5} textAnchor="middle" {...LABEL} fontSize={10} fontWeight={on ? 700 : 400}>{whole(m.summary.spending)}</text>
            <text x={c} y={TOP + H + 14} textAnchor="middle" {...AXIS} fontSize={10} fontWeight={on ? 700 : 400} fillOpacity={on ? 1 : 0.65}>
              {label(m.summary.month, "short")}
            </text>
            <text x={c} y={TOP + H + 29} textAnchor="middle" {...AXIS} fontSize={9}>{m.groups.fixed_share.display ?? "—"}</text>
            {on && <path d={`M${c - 4} ${TOP + H + 42} h8 l-4 -5 z`} fill="currentColor" />}
          </g>
        );
      })}
    </svg>
  );
}

// Exhibit 4: savings rate per month, columns from a zero line (negative: spent more than came in).
function Savings({ months, index, onMonth }: { months: Month[]; index: number; onMonth: (i: number) => void }) {
  const H = 150, SLOT = 46, BAR = 30, TOP = 18, BOTTOM = 22;
  const rates = months.map((m) => (m.summary.savings_rate.value === null ? null : Number(m.summary.savings_rate.value)));
  const hi = Math.max(0, ...rates.map((r) => r ?? 0)), lo = Math.min(0, ...rates.map((r) => r ?? 0));
  const span = Math.max(hi - lo, 0.01);
  const y = (r: number) => TOP + ((hi - r) / span) * H;
  const W = Math.max(months.length * SLOT, 640);
  return (
    <svg viewBox={`0 0 ${W} ${TOP + H + BOTTOM + 12}`} width="100%" style={{ maxWidth: W }} role="img" aria-label="Savings rate per month">
      <line x1={0} x2={W} y1={y(0)} y2={y(0)} {...HAIR} strokeOpacity={0.5} />
      {months.map((m, i) => {
        const r = rates[i], x = i * SLOT + (SLOT - BAR) / 2, c = x + BAR / 2, on = i === index;
        return (
          <g key={m.summary.month} onClick={() => onMonth(i)} style={{ cursor: "pointer" }}>
            <title>{`${label(m.summary.month, "long")}: ${m.summary.savings_rate.display ?? m.summary.savings_rate.missing_reason}`}</title>
            <rect x={i * SLOT} y={0} width={SLOT} height={TOP + H + BOTTOM + 12} fill="transparent" />
            {r !== null && <rect x={x} y={Math.min(y(r), y(0))} width={BAR} height={Math.max(1, Math.abs(y(r) - y(0)))} fill={r < 0 ? ADVERSE : "currentColor"} fillOpacity={r < 0 ? 1 : 0.75} />}
            <text x={c} y={r === null ? y(0) - 5 : r < 0 ? y(r) + 12 : y(r) - 5} textAnchor="middle" {...LABEL} fontSize={10} fontWeight={on ? 700 : 400}>
              {r === null ? "n/a" : `${Math.round(r * 100)}%`}
            </text>
            <text x={c} y={TOP + H + BOTTOM + 6} textAnchor="middle" {...AXIS} fontSize={10} fontWeight={on ? 700 : 400} fillOpacity={on ? 1 : 0.65}>
              {label(m.summary.month, "short")}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
