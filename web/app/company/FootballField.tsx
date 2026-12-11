"use client";

import { post, type MoneyOut, type Tag } from "./CompanyDcf";
import { useEffect, useRef, useState } from "react";

// Every figure arrives as a string. Number() below only places shapes on the chart; the labels
// always show the API's own display strings, so nothing shown is a browser-rounded float.
type Band = { low: MoneyOut; mid: MoneyOut | null; high: MoneyOut };
type Bar = { label: string; basis: string; band: Tag & { value: Band | null } };
type Field = { ticker: string; name: string; as_of: string; price: Tag & { value: MoneyOut | null }; currency: string; bars: Bar[] };

// Save a file the browser built or fetched.
function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

// The chart as a PNG at twice its size, on white: page colours (currentColor, --figure) are written into a copy first,
// because a standalone SVG image can't see the page's CSS.
function savePng(svg: SVGSVGElement, name: string) {
  const css = getComputedStyle(svg);
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("color", "#111111");
  copy.querySelectorAll("[fill='var(--figure)']").forEach((el) => el.setAttribute("fill", css.getPropertyValue("--figure").trim() || "#1f4e79"));
  const { width, height } = svg.viewBox.baseVal;
  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = width * 2;
    canvas.height = height * 2;
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((b) => b && save(b, name), "image/png");
  };
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`;
}

const W = 720, LABEL_W = 170, ROW = 44, TOP = 28, BOTTOM = 34, RIGHT = 24;

// Football field for one company: each method's value-per-share range against today's share price.
export default function FootballField({ ticker, peers, netDebt }: { ticker: string; peers: string[]; netDebt: Record<string, string> }) {
  const request = JSON.stringify({ peers, peer_net_debt: netDebt });
  const key = `${ticker} ${request}`;
  // The answer remembers which request it belongs to; a new request shows "Drawing…" until its own answer
  // arrives, so neither an old chart nor an old error is shown for new inputs.
  const [result, setResult] = useState<{ key: string; f?: Field; error?: string } | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);

  async function onExcel() {
    setSaveError(null);
    try {
      const res = await fetch(`/api/companies/${encodeURIComponent(ticker)}/football-field.xlsx`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: request,
      });
      if (!res.ok) throw new Error(`The API answered ${res.status}.`);
      save(await res.blob(), /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "football-field.xlsx");
    } catch (e) {
      setSaveError(e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message);
    }
  }

  useEffect(() => {
    let live = true;
    post(`/api/companies/${encodeURIComponent(ticker)}/football-field`, JSON.parse(request))
      .then((data) => live && setResult({ key: `${ticker} ${request}`, f: data }))
      .catch((e) => live && setResult({
        key: `${ticker} ${request}`,
        error: e instanceof TypeError ? "Can't reach the finlab API. Is it running on port 8010?" : (e as Error).message,
      }));
    return () => { live = false; };
  }, [ticker, request]);

  const current = result?.key === key ? result : null;
  if (current?.error) return <p className="error" role="alert">{current.error}</p>;
  const f = current?.f;
  if (!f) return <p className="meta">Drawing the football field…</p>;

  const drawn = f.bars.filter((b) => b.band.value);
  const price = f.price.value;
  const points = drawn.flatMap((b) => [Number(b.band.value!.low.value), Number(b.band.value!.high.value)]);
  if (price) points.push(Number(price.value));
  const lo = Math.min(...points), hi = Math.max(...points);
  const pad = (hi - lo) * 0.08 || 1;
  const [x0, x1] = [Math.max(0, lo - pad), hi + pad];
  const x = (v: string) => LABEL_W + ((Number(v) - x0) / (x1 - x0)) * (W - LABEL_W - RIGHT);
  const H = TOP + f.bars.length * ROW + BOTTOM;
  const ticks = Array.from({ length: 5 }, (_, i) => x0 + ((x1 - x0) * i) / 4);

  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <p className="eyebrow">Football field: {f.ticker} value per share ({f.currency})</p>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} width="100%" style={{ minWidth: 560, display: "block", overflow: "visible" }} role="img"
           aria-label={`Valuation ranges for ${f.ticker} against the share price${price ? ` of ${price.display}` : ""}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(String(t))} x2={x(String(t))} y1={TOP - 8} y2={H - BOTTOM} stroke="currentColor" strokeOpacity={0.15} />
            {/* axis tick labels are chart furniture, rounded to whole dollars */}
            <text x={x(String(t))} y={H - BOTTOM + 18} textAnchor="middle" fontSize="11" fill="currentColor" fillOpacity={0.65}>{Math.round(t)}</text>
          </g>
        ))}
        {f.bars.map((b, i) => {
          const y = TOP + i * ROW;
          const v = b.band.value;
          return (
            <g key={b.label}>
              <text x={0} y={y + ROW / 2 + 4} fontSize="13" fill="currentColor">{b.label}</text>
              {v ? (
                <>
                  <rect x={x(v.low.value)} y={y + 10} width={Math.max(2, x(v.high.value) - x(v.low.value))} height={ROW - 20}
                        fill="var(--figure)" opacity={b.label.startsWith("52-week") ? 0.35 : 0.8}>
                    <title>{`${b.label}: ${v.low.display} to ${v.high.display}${v.mid ? `, mid ${v.mid.display}` : ""}`}</title>
                  </rect>
                  {v.mid && <line x1={x(v.mid.value)} x2={x(v.mid.value)} y1={y + 6} y2={y + ROW - 6} stroke="currentColor" strokeWidth={2} />}
                  <text x={x(v.low.value) - 6} y={y + ROW / 2 + 4} textAnchor="end" fontSize="11" fill="currentColor" fillOpacity={0.65}>{v.low.display}</text>
                  <text x={x(v.high.value) + 6} y={y + ROW / 2 + 4} fontSize="11" fill="currentColor" fillOpacity={0.65}>{v.high.display}</text>
                </>
              ) : (
                <text x={LABEL_W} y={y + ROW / 2 + 4} fontSize="11" fill="currentColor" fillOpacity={0.65}>— {b.band.missing_reason}</text>
              )}
            </g>
          );
        })}
        {price && (
          <g>
            <line x1={x(price.value)} x2={x(price.value)} y1={TOP - 12} y2={H - BOTTOM} stroke="currentColor" strokeDasharray="4 4" />
            <text x={x(price.value)} y={TOP - 16} textAnchor="middle" fontSize="11" fill="currentColor">price {price.display}</text>
          </g>
        )}
      </svg>
      <ul className="meta" style={{ margin: "12px 0 0", paddingLeft: 18 }}>
        {f.bars.map((b) => <li key={b.label}><b>{b.label}</b>: {b.basis}</li>)}
      </ul>
      <p className="meta">
        Thick tick = central estimate. Dashed line = share price ({f.price.source ?? f.price.missing_reason}).
        The DCF bar uses the default DCF assumptions. Illustrative model output, not investment advice.
      </p>
      <div className="form-actions">
        <button type="button" className="button" onClick={onExcel}>Download Excel</button>
        <button type="button" className="button" style={{ marginLeft: 8 }}
                onClick={() => svgRef.current && savePng(svgRef.current, `${f.ticker.replace(".", "-")}-football-field-${f.as_of}.png`)}>
          Download PNG
        </button>
      </div>
      {saveError && <p className="error" role="alert">{saveError}</p>}
    </div>
  );
}
