"use client";

import { useState, type FormEvent } from "react";

// Values arrive as strings from the API; Number() below only places shapes, labels show the API's display strings.
type Shown = { value: string; display: string };
type Row = { target_return: Shown; volatility: Shown; weights: Shown[]; has_short: boolean };
type Result = {
  start_date: string; end_date: string; observations: number; currency: string; conversion: string | null; symbols: string[];
  assets: { symbol: string; mean_return: Shown; volatility: Shown }[];
  points: { value: Row[] | null; missing_reason: string | null };
};

const W = 640, H = 300, L = 52, B = 34, T = 12, R = 70;

// Efficient frontier with short sales allowed (Guide 8.5b), from stored weekly returns.
export default function Frontier() {
  const [r, setR] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams(Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>);
      const res = await fetch(`/api/portfolio/frontier?${params}`);
      const data = await res.json();
      setR(res.ok ? data : null);
      if (!res.ok) setError(typeof data.detail === "string" ? data.detail : "Please check the inputs.");
    } catch {
      setError("Can't reach the finlab API. Is it running on port 8010?");
    } finally {
      setBusy(false);
    }
  }

  const pts = r?.points.value ?? [];
  const xs = [...pts.map((p) => Number(p.volatility.value)), ...(r?.assets.map((a) => Number(a.volatility.value)) ?? [])];
  const ys = [...pts.map((p) => Number(p.target_return.value)), ...(r?.assets.map((a) => Number(a.mean_return.value)) ?? [])];
  const [x0, x1] = [0, Math.max(...xs, 0.01) * 1.1];
  const [y0, y1] = [Math.min(0, ...ys), Math.max(...ys, 0.01) * 1.1];
  const x = (v: string) => L + (Number(v) - x0) / (x1 - x0) * (W - L - R);
  const y = (v: string) => T + (1 - (Number(v) - y0) / (y1 - y0)) * (H - T - B);
  const ticks = (lo: number, hi: number) => Array.from({ length: 5 }, (_, i) => lo + (hi - lo) * i / 4);
  const shorts = pts.some((p) => p.has_short);

  return (
    <section className="tool-calc" aria-labelledby="frontier-title">
      <p className="tool-label" id="frontier-title">Efficient frontier:</p>
      <p className="tool-hint">
        The lowest volatility for each target return, from these tickers&apos; past weekly returns (closed form, short sales
        allowed). It starts at the minimum-variance portfolio. The mean returns behind it are the weakest input: a few
        years of history are a poor forecast, so read it as the past trade-off, not a recipe.
      </p>
      <form className="tool-form" onSubmit={onSubmit}>
        <label className="tool-field">
          Tickers (2 to 10, comma-separated)
          <input name="symbols" placeholder="e.g. KO, PEP, MSFT" autoComplete="off" required />
        </label>
        <label className="tool-field">
          Years
          <input name="years" defaultValue="5" inputMode="numeric" autoComplete="off" required />
        </label>
        <button className="tool-button" disabled={busy}>{busy ? "Calculating…" : "Draw"}</button>
      </form>
      {error && <p className="tool-error" role="alert">{error}</p>}
      {r?.points.missing_reason && <p className="tool-missing" role="status">Not available: {r.points.missing_reason}</p>}
      {r && pts.length > 0 && (
        <div aria-live="polite">
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block", maxWidth: W }} role="img"
               aria-label={`Efficient frontier of ${r.symbols.join(", ")}: return against volatility`}>
            {/* axis tick labels are chart furniture, rounded to whole percent */}
            {ticks(x0, x1).map((t) => (
              <g key={`x${t}`}>
                <line x1={x(String(t))} x2={x(String(t))} y1={T} y2={H - B} stroke="currentColor" strokeOpacity={0.1} />
                <text x={x(String(t))} y={H - B + 16} textAnchor="middle" fontSize="11" fill="currentColor" fillOpacity={0.65}>{Math.round(t * 100)}%</text>
              </g>
            ))}
            {ticks(y0, y1).map((t) => (
              <g key={`y${t}`}>
                <line x1={L} x2={W - R} y1={y(String(t))} y2={y(String(t))} stroke="currentColor" strokeOpacity={0.1} />
                <text x={L - 6} y={y(String(t)) + 4} textAnchor="end" fontSize="11" fill="currentColor" fillOpacity={0.65}>{Math.round(t * 100)}%</text>
              </g>
            ))}
            <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" fontSize="11" fill="currentColor">volatility per year</text>
            <text x={12} y={T + 8} fontSize="11" fill="currentColor">return per year</text>
            <polyline fill="none" stroke="currentColor" strokeWidth={1.8}
                      points={pts.map((p) => `${x(p.volatility.value)},${y(p.target_return.value)}`).join(" ")} />
            {pts.map((p, i) => (
              <circle key={p.target_return.value} cx={x(p.volatility.value)} cy={y(p.target_return.value)} r={i === 0 ? 5 : 3}
                      fill={p.has_short ? "none" : "currentColor"} stroke="currentColor">
                <title>{`return ${p.target_return.display}, volatility ${p.volatility.display}: ${r.symbols.map((s, j) => `${s} ${p.weights[j].display}`).join(", ")}`}</title>
              </circle>
            ))}
            <text x={x(pts[0].volatility.value) + 8} y={y(pts[0].target_return.value) + 14} fontSize="11" fill="currentColor">min variance</text>
            {r.assets.map((a) => (
              <g key={a.symbol}>
                <rect x={x(a.volatility.value) - 3.5} y={y(a.mean_return.value) - 3.5} width={7} height={7} fill="var(--figure)" />
                <text x={x(a.volatility.value) + 7} y={y(a.mean_return.value) + 4} fontSize="11" fill="currentColor">{a.symbol}</text>
              </g>
            ))}
          </svg>
          <p className="tool-meta">
            Line and dots: frontier portfolios (hover for weights); big dot: minimum variance ({pts[0].target_return.display} at{" "}
            {pts[0].volatility.display}); squares: each ticker alone.{" "}
            {shorts ? <b>Hollow dots hold a short position (a negative weight): a long-only investor can&apos;t reach them.</b> : "No point needs a short position."}
          </p>
          <p className="tool-meta">
            {r.observations} shared weekly returns in {r.currency}, {r.start_date} to {r.end_date}, annualised × 52 · past data, not a forecast
          </p>
          {r.conversion && <p className="tool-meta">{r.conversion}</p>}
        </div>
      )}
    </section>
  );
}
