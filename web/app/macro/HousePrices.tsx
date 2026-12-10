"use client";

import { useEffect, useState } from "react";

// Values arrive as strings from the API so they are never turned into floats.
type Tag = { value: string | null; display: string | null; missing_reason: string | null };
type Fall = { value: { depth: { display: string }; peak_date: string | null; trough_date: string | null; recovery_date: string | null } | null; missing_reason: string | null };
type Month = {
  month: string; index: string; published: Tag; ours: Tag; agrees: boolean | null; inflation: Tag; real: Tag;
  sales: number | null; average_price: Tag;
};
type Houses = { source: string; unit: string; loaded_at: string; months: Month[]; worst_fall: Fall; worst_real_fall: Fall; real_since: string | null };

const monthName = (iso: string) =>
  new Date(`${iso.slice(0, 7)}-01T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });

function FallText({ f, label }: { f: Fall; label: string }) {
  const v = f.value;
  if (!v) return <p className="tool-meta">{label}: not available ({f.missing_reason})</p>;
  return (
    <p className="tool-meta">
      {label}: <b>{v.depth.display}</b>
      {v.peak_date && v.trough_date && <> from {monthName(v.peak_date)} to {monthName(v.trough_date)}</>}
      {v.peak_date && (v.recovery_date ? <>, back at the peak by {monthName(v.recovery_date)}</> : <>, not yet recovered</>)}.
    </p>
  );
}

// The housing market every Dutch macro team watches: prices of existing homes, nominal and after inflation.
export default function HousePrices() {
  const [data, setData] = useState<Houses | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/macro/house-prices")
      .then(async (res) => {
        const body = await res.json();
        if (res.ok) setData(body);
        else setError(typeof body.detail === "string" ? body.detail : "Could not load the house prices.");
      })
      .catch(() => setError("Can't reach the finlab API. Is it running on port 8010?"));
  }, []);

  const latest = data?.months[0];

  return (
    <section className="tool-calc" aria-labelledby="houses-title">
      <p className="tool-label" id="houses-title">Dutch house prices:</p>
      <p className="tool-hint">
        CBS&rsquo;s price index of existing owner-occupied homes, from every sale registered at the Kadaster. Real growth
        takes out CPI inflation: (1 + house prices) / (1 + inflation) − 1. The average sale price also moves when the mix
        of homes sold changes, so the index is the better measure of price change.
      </p>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {!data && !error && <p className="tool-hint">Loading…</p>}
      {data && latest && (
        <>
          <div className="tool-results" aria-live="polite">
            <div>
              <p className="tool-label">Year on year, {monthName(latest.month)}</p>
              <p className="tool-figure">{latest.published.display ?? latest.ours.display ?? "–"}</p>
              <p className="tool-meta">index {latest.index} ({data.unit})</p>
            </div>
            <div>
              <p className="tool-label">Real, after CPI</p>
              <p className="tool-figure">{latest.real.display ?? "–"}</p>
              <p className="tool-meta">{latest.real.missing_reason ?? `CPI inflation ${latest.inflation.display}`}</p>
            </div>
            <div>
              <p className="tool-label">Average sale price</p>
              <p className="tool-figure">{latest.average_price.display ? `€${latest.average_price.display.replace(/\.00$/, "")}` : "–"}</p>
              <p className="tool-meta">{latest.sales === null ? "sales not published" : `${latest.sales.toLocaleString("en-GB")} homes sold`}</p>
            </div>
          </div>
          <table className="tool-table">
            <thead>
              <tr><th scope="col">Month</th><th scope="col">Index</th><th scope="col">CBS</th><th scope="col">Recomputed</th><th scope="col">CPI inflation</th><th scope="col">Real</th></tr>
            </thead>
            <tbody>
              {data.months.map((m) => (
                <tr key={m.month}>
                  <th scope="row">{monthName(m.month)}</th>
                  <td>{m.index}</td>
                  <td>{m.published.display ?? "–"}</td>
                  <td>{m.ours.display ?? "–"}{m.agrees === false ? " (differs)" : ""}</td>
                  <td>{m.inflation.display ?? "–"}</td>
                  <td>{m.real.display ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <FallText f={data.worst_fall} label="Worst fall on record, nominal" />
          <FallText f={data.worst_real_fall} label={`Worst fall after inflation${data.real_since ? `, since ${monthName(data.real_since)} (where the stored CPI starts)` : ""}`} />
          <p className="tool-meta">
            Source: {data.source}, credit: CBS · loaded {new Date(data.loaded_at).toLocaleDateString("en-GB")} · refresh with
            python -m financelab.ingestion.cbs
          </p>
        </>
      )}
    </section>
  );
}
