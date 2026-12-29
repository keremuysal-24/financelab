import { test } from "node:test";
import assert from "node:assert/strict";
import { DIAGRAMS } from "./diagrams.ts";

// Every marked equilibrium must sit where two curves cross, e.g. DD₂ and AA₁ at (65, 38):
// DD₂ is drawn through it, and AA₁ gives 50 − 0.8 × (65 − 50) = 38.
test("each marked point lies on two curves (one if it is a reading along a curve)", () => {
  for (const [name, d] of Object.entries(DIAGRAMS).flatMap(([n, x]) => [x, ...(x.below ? [x.below] : [])].map((v) => [n, v] as const))) {
    for (const p of d.points ?? []) {
      const on = d.lines.filter(({ pts }) => pts.slice(1).some(([x2, y2], i) => {
        const [x1, y1] = pts[i];
        const t = ((p.x - x1) * (x2 - x1) + (p.y - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2);
        const c = Math.min(1, Math.max(0, t));
        return Math.hypot(p.x - x1 - c * (x2 - x1), p.y - y1 - c * (y2 - y1)) < 0.2;
      }));
      assert.ok(on.length >= (p.along ? 1 : 2), `${name}: point ${p.label ?? ""} (${p.x}, ${p.y}) is on ${on.length} curve(s)`);
    }
  }
});
