import { AXIS, LABEL } from "@/lib/chart";
import { DIAGRAMS, type Diagram as Spec } from "@/lib/diagrams";

const W = 326, H = 264, L = 34, R = 54, T = 44, B = 40;
const px = (x: number) => L + (x / 100) * (W - L - R);
const PLOT = H - T - B;

export default function Diagram({ name, alt }: { name: string; alt: string }) {
  const d = DIAGRAMS[name];
  if (!d) throw new Error(`No diagram called "${name}" in lib/diagrams.ts`);
  const height = d.below ? H + PLOT + 26 : H;
  return (
    <svg className="diagram" viewBox={`0 0 ${W} ${height}`} width={W} role="img" aria-label={alt}>
      <text x={L} y={14} {...LABEL} fontWeight={600}>{d.title}</text>
      <text x={L} y={34} {...AXIS}>{d.y}</text>
      <text x={W - R} y={H - 6} textAnchor="end" {...AXIS}>{d.x}</text>
      <Panel d={d} axis={H - B} up={1} />
      {d.below && <Panel d={d.below} axis={H + 4} up={-1} />}
      {d.below && <text x={L} y={height - 5} {...AXIS}>{d.below.y}</text>}
    </svg>
  );
}

// One set of axes. axis = pixel height of the horizontal axis; up = 1 for a normal panel, -1 when y points down.
function Panel({ d, axis, up }: { d: Spec; axis: number; up: 1 | -1 }) {
  const py = (y: number) => axis - up * (y / 100) * PLOT;
  const dash = { stroke: "currentColor", strokeOpacity: 0.35, strokeDasharray: "3 3" };
  return (
    <g>
      <path d={`M${L} ${py(102)}V${axis}H${W - R}${d.frame ? `V${py(100)}` : ""}${d.frame === "box" ? `H${L}` : ""}`}
            fill="none" stroke="currentColor" strokeOpacity={0.65} />
      {d.fills?.map((f) => (
        <polygon key={String(f.pts)} points={f.pts.map(([a, b]) => `${px(a)},${py(b)}`).join(" ")}
                 fill={f.gain ? "currentColor" : "var(--figure)"} fillOpacity={f.gain ? 0.12 : 0.3} />
      ))}
      {d.levels?.map((l) => (
        <g key={l.label}>
          <line x1={L} x2={W - R} y1={py(l.y)} y2={py(l.y)} {...dash} />
          <text x={L - 6} y={py(l.y) + 4} textAnchor="end" {...LABEL}>{l.label}</text>
        </g>
      ))}
      {d.start !== undefined && (
        <g>
          <line x1={px(d.start)} x2={px(d.start)} y1={py(100)} y2={axis} {...dash} />
          <text x={px(d.start)} y={axis + 16} textAnchor="middle" {...LABEL}>t₀</text>
        </g>
      )}
      {d.points?.map((p) => (
        <g key={`${p.x} ${p.y}`}>
          {p.yt && <line x1={L} x2={px(p.x)} y1={py(p.y)} y2={py(p.y)} {...dash} />}
          {p.yt && <text x={L - 6} y={py(p.y) + 4} textAnchor="end" {...LABEL}>{p.yt}</text>}
          {p.xt !== undefined && <line x1={px(p.x)} x2={px(p.x)} y1={py(p.y)} y2={axis} {...dash} />}
          {p.xt && <text x={px(p.x)} y={axis + 16} textAnchor="middle" {...LABEL}>{p.xt}</text>}
        </g>
      ))}
      {d.lines.map((l, i) => {
        const [x, y] = l.pts[l.pts.length - 1];
        return (
          <g key={i}>
            <polyline points={l.pts.map(([a, b]) => `${px(a)},${py(b)}`).join(" ")} fill="none"
                      stroke={l.shifted ? "var(--figure)" : "currentColor"} strokeWidth={l.dashed ? 1.25 : 2}
                      strokeDasharray={l.dashed ? "5 4" : undefined} strokeLinejoin="round" />
            <text x={px(x) + 5} y={py(y) + 4} {...LABEL}>{l.label}</text>
          </g>
        );
      })}
      {d.arrows?.map(([from, to]) => {
        const [x1, y1, x2, y2] = [px(from[0]), py(from[1]), px(to[0]), py(to[1])];
        const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
        return (
          <g key={`${from} ${to}`} stroke="var(--figure)" strokeWidth={1.5} fill="none">
            <line x1={x1} y1={y1} x2={x2} y2={y2} />
            <path d="M-6 -4L0 0L-6 4" transform={`translate(${x2} ${y2}) rotate(${angle})`} />
          </g>
        );
      })}
      {d.points?.map((p) => (
        <g key={`${p.x} ${p.y}`}>
          <circle cx={px(p.x)} cy={py(p.y)} r={4} fill={p.hollow ? "var(--canvas)" : "currentColor"} stroke="currentColor" strokeWidth={1.5} />
          {p.label && <text x={px(p.x) + (p.side ?? 0) * 9} y={py(p.y) - 9} textAnchor="middle" {...LABEL} fontWeight={600}>{p.label}</text>}
        </g>
      ))}
      {d.notes?.map((n) => (
        <text key={n.text[0] + n.x} y={py(n.y)} textAnchor="middle" {...AXIS}>
          {n.text.map((t, i) => <tspan key={t} x={px(n.x)} dy={i ? 14 : 0}>{t}</tspan>)}
        </text>
      ))}
    </g>
  );
}
