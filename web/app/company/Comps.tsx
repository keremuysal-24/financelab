"use client";

import { apiFailure } from "@/lib/api";
import { NUM, TAG, millions, post, raw, type MoneyOut, type Tag } from "./CompanyDcf";
import FootballField from "./FootballField";
import { useEffect, useRef, useState, type FormEvent } from "react";

// Every number arrives from the API as a string; this section only displays them.
type Row = {
  ticker: string; name: string; period_end: string; price: Tag; shares: Tag; claims: Tag; claims_ifrs16: Tag; lease_basis: string;
  values: Record<string, Tag>; multiples: Record<string, Tag>; currency: string;
};
type Shown = { value: string; display: string };
type Stats = { count: number; excluded: string[]; low: Shown; q1: Shown; median: Shown; q3: Shown; high: Shown };
type Implied = { low: MoneyOut; mid: MoneyOut; high: MoneyOut };
type Comps = {
  as_of: string; target: Row; peers: Row[];
  stats: Record<string, Tag & { value: Stats | null }>;
  implied_per_share: Record<string, Tag & { value: Implied | null }>;
};

const MULTIPLES: [string, string][] = [["ev_ebitda", "EV/EBITDA"], ["ev_ebit", "EV/EBIT"], ["pe", "P/E"], ["ev_ebitda_ifrs16", "EV/EBITDA, IFRS 16 basis"]];
const AMOUNTS: [string, string][] = [["market_cap", "Mkt cap"], ["enterprise_value", "EV"], ["ebitda", "EBITDA"]];
const STATS: (keyof Stats)[] = ["low", "q1", "median", "q3", "high"];
const STAT_LABEL: Record<string, string> = { low: "Low", q1: "Q1", median: "Median", q3: "Q3", high: "High" };

type Member = { ticker: string; lei: string | null; stored: boolean; load: string };
type PeerSets = { about: string; sets: { name: string; members: Member[] }[] };

const tickers = (text: string) => text.split(/[\s,;]+/).map((t) => t.trim()).filter(Boolean);

// One cell: the figure (amounts in millions), its provenance letter, and its source or missing reason on hover.
function Cell({ t, m, bold }: { t: Tag; m?: boolean; bold?: boolean }) {
  if (t.value === null) return <td style={NUM} title={t.missing_reason ?? undefined}>—</td>;
  const text = m ? millions(raw(t)) : t.display;
  return <td style={NUM} title={t.source ?? t.provenance.toLowerCase()}>{bold ? <b>{text}</b> : text} <sup>{TAG[t.provenance]}</sup></td>;
}

function CompanyRow({ r, target }: { r: Row; target?: boolean }) {
  return (
    <tr className={target ? "ledger-total" : undefined}>
      <th scope="row" title={`${r.name} · leases: ${r.lease_basis}`}>{target ? <b>{r.ticker} (target)</b> : r.ticker} <sup>{r.lease_basis === "IFRS 16" ? "IFRS" : "US"}</sup></th>
      <td style={NUM}>{r.period_end}</td>
      <Cell t={r.price} />
      {AMOUNTS.map(([k]) => <Cell key={k} t={r.values[k]} m />)}
      {MULTIPLES.map(([k]) => <Cell key={k} t={r.multiples[k]} bold={target} />)}
    </tr>
  );
}

// The Comps tab of the Company page: value a fetched company at its peers' multiples.
export default function TradingComps({ ticker }: { ticker: string | null }) {
  const [c, setC] = useState<Comps | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [asked, setAsked] = useState<{ target: string; peers: string[] } | null>(null);
  const [typed, setTyped] = useState<Record<string, string>>({}); // ticker -> net debt you entered, millions of its reporting currency
  const [typedShares, setTypedShares] = useState<Record<string, string>>({}); // ticker -> diluted shares you entered, millions
  const [presets, setPresets] = useState<PeerSets | null>(null);
  const [preset, setPreset] = useState<string>("");
  const peersRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetch("/api/peer-sets").then((r) => (r.ok ? r.json() : null)).then(setPresets).catch(() => setPresets(null));
  }, []);

  function onPreset(name: string) {
    setPreset(name);
    const set = presets?.sets.find((s) => s.name === name);
    if (set && peersRef.current) peersRef.current.value = set.members.map((m) => m.ticker).filter((t) => t !== ticker).join(" ");
  }
  const toLoad = presets?.sets.find((s) => s.name === preset)?.members.filter((m) => !m.stored && m.lei) ?? [];

  async function compare(target: string, peers: string[], netDebt: Record<string, string>, shares: Record<string, string> = {}) {
    setBusy("Comparing…");
    setC(await post(`/api/companies/${encodeURIComponent(target)}/comps`, { peers, net_debt: netDebt, shares }));
    setAsked({ target, peers });
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const target = ticker!;
    const peers = tickers(String(form.get("peers")));
    setError(null);
    setC(null);
    setTyped({});
    try {
      if (form.has("refresh")) {
        for (const t of peers) {  // the page already fetched the target; one at a time: the SEC asks for a gentle request rate
          setBusy(`Fetching ${t}…`);
          await post(`/api/companies/${encodeURIComponent(t)}/fetch`);
        }
      }
      await compare(target, peers, {});
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function onRecalculate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const all = [...new FormData(e.currentTarget)].map(([k, v]) => [k, String(v).trim()] as const);
    const entered = Object.fromEntries(all.filter(([k]) => !k.startsWith("shares:")));
    const shares = Object.fromEntries(all.filter(([k]) => k.startsWith("shares:")).map(([k, v]) => [k.slice(7), v]));
    setError(null);
    try {
      await compare(asked!.target, asked!.peers, entered, shares);
      setTyped(entered);
      setTypedShares(shares);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  // The same peer set and net debt as on screen, as an Excel sheet with live formulas.
  async function onDownload() {
    setBusy("Building the sheet…");
    setError(null);
    try {
      const res = await fetch(`/api/companies/${encodeURIComponent(asked!.target)}/comps.xlsx`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ peers: asked!.peers, net_debt: typed, shares: typedShares }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : apiFailure(res.status));
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `${asked!.target}-comps.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (err as Error).message);
    } finally {
      setBusy(null);
    }
  }

  // Companies whose 10-K net debt can't be read, plus any you already overrode.
  const needDebt = c ? [c.target, ...c.peers].filter((r) => r.claims.value === null || typed[r.ticker]) : [];
  // ESEF reports often have no usable share count (Guide 3.6): the reader types it, as on the DCF form
  const needShares = c ? [c.target, ...c.peers].filter((r) => r.shares.value === null || typedShares[r.ticker]) : [];

  const excluded = c ? [...new Set(MULTIPLES.flatMap(([k, l]) => (c.stats[k].value?.excluded ?? []).map((x) => `${l} · ${x}`)))] : [];
  const price = c?.target.price;

  return (
    <section className="tool-calc" id="trading-comps" aria-labelledby="trading-comps-title">
      <p className="tool-label" id="trading-comps-title">Trading comparables (peer multiples):</p>
      <p className="tool-hint">
        What would the market pay for this company, judging by what it pays for similar ones? Pick at least three
        peers in the same business. Each peer&apos;s EV/EBITDA, EV/EBIT and P/E come from its latest 10-K
        and share price. The target is then valued at the peers&apos; Q1, median and Q3 multiples.
      </p>
      <form className="panel form" onSubmit={onSubmit} aria-labelledby="trading-comps-title">
        <p className="field">Target<b>{ticker ?? "load a company above"}</b></p>
        {presets && (
          <label className="field">
            Preset peer set (AEX)
            <select value={preset} onChange={(e) => onPreset(e.target.value)}>
              <option value="">Type your own</option>
              {presets.sets.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
            </select>
          </label>
        )}
        <label className="field field-wide">
          Peer tickers (space or comma separated)
          <input ref={peersRef} name="peers" placeholder="e.g. PEP KDP MNST" autoComplete="off" required />
        </label>
        {preset && <p className="meta field-wide">{presets?.about}</p>}
        {toLoad.length > 0 && (
          <div className="meta field-wide">
            Not stored yet: these EU companies load from the command line first (filings.xbrl.org is too slow for the page):
            <ul>{toLoad.map((m) => <li key={m.ticker}><code>{m.load}</code></li>)}</ul>
          </div>
        )}
        <label className="field field-check">
          <input type="checkbox" name="refresh" defaultChecked />
          Fetch the latest 10-K and prices first (one SEC request per company)
        </label>
        <div className="form-actions">
          <button className="button" disabled={!!busy || !ticker}>{busy ?? "Compare"}</button>
        </div>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {c && (
        <>
          <div className="panel" style={{ overflowX: "auto" }} aria-live="polite">
            <p className="eyebrow">Peer multiples (amounts in millions of each company&apos;s reporting currency, last fiscal year)</p>
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Ticker</th><td style={NUM}><b>FY end</b></td><td style={NUM}><b>Price</b></td>
                  {AMOUNTS.map(([k, l]) => <td style={NUM} key={k}><b>{l}</b></td>)}
                  {MULTIPLES.map(([k, l]) => <td style={NUM} key={k}><b>{l}</b></td>)}
                </tr>
              </thead>
              <tbody>
                {c.peers.map((r) => <CompanyRow key={r.ticker} r={r} />)}
                {STATS.map((s) => (
                  <tr key={s}>
                    <th scope="row">{s === "median" ? <b>Peer median</b> : `Peer ${STAT_LABEL[s]}`}</th>
                    <td colSpan={2 + AMOUNTS.length} />
                    {MULTIPLES.map(([k]) => {
                      const st = c.stats[k];
                      const v = st.value?.[s] as Shown | undefined;
                      return <td style={NUM} key={k} title={st.missing_reason ?? undefined}>{v ? (s === "median" ? <b>{v.display}</b> : v.display) : "—"}</td>;
                    })}
                  </tr>
                ))}
                <CompanyRow r={c.target} target />
              </tbody>
            </table>
            <p className="meta">
              Hover a cell for its source or why it is missing · S sourced, C calculated, A assumption ·
              peer statistics leave the target out · IFRS / US: the standard each company reports under
            </p>
            <p className="meta">
              EV/EBITDA, IFRS 16 basis: every company with leases in EV and the lease charge out of EBITDA. IFRS reporters
              already are; a US GAAP reporter gets EV + operating lease liability over EBITDA + operating lease cost. Use it
              when the peer set mixes the two standards. A US company stored before this column existed needs one re-fetch.
            </p>
            {excluded.length > 0 && <p className="meta">Left out: {excluded.join("; ")}</p>}
            <div className="form-actions">
              <button type="button" className="button" onClick={onDownload} disabled={!!busy || !asked}>
                {busy ?? "Download Excel (live formulas)"}
              </button>
            </div>
          </div>

          {(needDebt.length > 0 || needShares.length > 0) && (
            <form className="panel form" onSubmit={onRecalculate} aria-label="Figures you enter">
              {needShares.length > 0 && <p className="eyebrow">Diluted shares you enter (millions)</p>}
              {needShares.map((r) => (
                <label className="field" key={`shares:${r.ticker}`}>
                  {r.ticker}
                  <input name={`shares:${r.ticker}`} inputMode="decimal" autoComplete="off" defaultValue={typedShares[r.ticker] ?? ""} placeholder="from the annual report (EPS note)" />
                  <span className="meta" style={{ overflowWrap: "anywhere" }}>{r.shares.value === null ? r.shares.missing_reason : `your input: ${r.shares.display}`}</span>
                </label>
              ))}
              {needDebt.length > 0 && <p className="eyebrow">Net debt you enter (millions, in each company&apos;s reporting currency)</p>}
              {needDebt.map((r) => (
                <label className="field" key={r.ticker}>
                  {r.ticker}
                  <input name={r.ticker} inputMode="decimal" autoComplete="off" defaultValue={typed[r.ticker] ?? ""} placeholder="from the 10-K balance sheet" />
                  <span className="meta" style={{ overflowWrap: "anywhere" }}>{r.claims.value === null ? r.claims.missing_reason : `your input: ${r.claims.source}`}</span>
                </label>
              ))}
              {needDebt.length > 0 && <p className="meta">Debt (bonds, loans, commercial paper, finance leases) minus cash and short-term securities. Negative means net cash. Leave blank to use the 10-K.</p>}
              <div className="form-actions">
                <button className="button" disabled={!!busy}>{busy ?? "Recalculate"}</button>
              </div>
            </form>
          )}

          <div className="panel" style={{ overflowX: "auto" }}>
            <p className="eyebrow">
              Implied value per share for {c.target.ticker} ({c.target.currency})
              {price?.value != null && <> · share price {price.display}</>}
            </p>
            <table className="ledger">
              <thead><tr><th scope="col">At the peers&apos;</th><td style={NUM}><b>Q1</b></td><td style={NUM}><b>Median</b></td><td style={NUM}><b>Q3</b></td></tr></thead>
              <tbody>
                {MULTIPLES.map(([k, l]) => {
                  const t = c.implied_per_share[k];
                  return (
                    <tr key={k}>
                      <th scope="row">{l}</th>
                      {t.value
                        ? [t.value.low, t.value.mid, t.value.high].map((m, i) => <td style={NUM} key={i}>{i === 1 ? <b>{m.display}</b> : m.display}</td>)
                        : <td style={NUM} colSpan={3} title={t.missing_reason ?? undefined}>— {t.missing_reason}</td>}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="meta">
              EV multiples: (multiple × target metric − net debt − minorities + associates) / diluted shares.
              P/E: multiple × net income / diluted shares. Prices as of {c.as_of}; figures are the last fiscal year,
              not last twelve months. Illustrative model output, not investment advice.
            </p>
          </div>
          {asked && <FootballField ticker={asked.target} peers={asked.peers} netDebt={typed} />}
        </>
      )}
    </section>
  );
}
