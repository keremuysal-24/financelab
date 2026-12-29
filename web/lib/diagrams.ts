// Textbook diagrams for the notes, used in Markdown as ![description](#name).
// Coordinates run 0 to 100 on both axes, y upwards. Shapes are illustrative, not data.
type XY = [number, number];
// shifted = the curve after the shock; dashed = a helper curve (indifference curve, trade triangle)
type Line = { pts: XY[]; label: string; shifted?: boolean; dashed?: boolean };
type Point = { x: number; y: number; label?: string; xt?: string; yt?: string; hollow?: boolean; side?: -1 | 1; along?: boolean };
// xt, yt: names on the axes; side: number left or right of a vertical curve; along: a reading on one curve, not a crossing
export type Diagram = {
  title: string; x: string; y: string;
  lines: Line[]; points?: Point[]; arrows?: [XY, XY][];
  notes?: { x: number; y: number; text: string[] }[];
  levels?: { y: number; label: string }[]; // dashed horizontal reference lines
  start?: number; // time paths: where t₀ sits
  frame?: "right" | "box"; // extra axes for diagrams measured from both sides
  fills?: { pts: XY[]; gain?: boolean }[]; // shaded welfare areas: amber = loss, grey = gain
  below?: Diagram; // second panel sharing the x axis, with its own y axis pointing down
};

// A straight line through (x, y), so curves meet exactly at the equilibrium they are drawn through.
const through = (x: number, y: number, slope: number, from: number, to: number): XY[] =>
  [from, to].map((v) => [v, y + slope * (v - x)]);
const curve = (f: (x: number) => number, from: number, to: number): XY[] =>
  Array.from({ length: 41 }, (_, i) => from + ((to - from) * i) / 40).map((x) => [x, f(x)]);

const E = "Exchange rate E (up = weaker currency)";
const Y = "Output Y";
const dd: Line = { pts: through(50, 50, 0.8, 12, 88), label: "DD₁" };
const aa: Line = { pts: through(50, 50, -0.8, 12, 88), label: "AA₁" };
const ddRight: Line = { pts: through(65, 38, 0.8, 22, 92), label: "DD₂", shifted: true };

const foreignReturn = (r: number) => 10 + 2100 / r;
const moneyDemand = (m: number) => 12 + 1900 / m;
const R1 = moneyDemand(40), R2 = moneyDemand(62);

// Bowed-out PPF (quarter ellipse), stopping just above the horizontal axis so its label is readable.
const ppf = (a: number, b: number, stop = 8): XY[] =>
  Array.from({ length: 61 }, (_, i) => ((90 - ((90 - stop) * i) / 60) * Math.PI) / 180).map((t) => [a * Math.cos(t), b * Math.sin(t)]);
// Where that PPF is tangent to a price line of slope -m
const tangent = (a: number, b: number, m: number) => {
  const k = Math.hypot(a * m, b);
  return { x: (a * a * m) / k, y: (b * b) / k };
};
// Cobb-Douglas indifference curve through (x, y); a = MRS × x / y
const indifference = (x: number, y: number, a: number, from: number, to: number) => curve((v) => y * (x / v) ** a, from, to);

// Trade triangle: PPF of radius 62, world price slope 2, preferences a = 0.6
const Q = tangent(62, 62, 2);
const income = Q.y + 2 * Q.x;
const C = { x: income / (2 + 2 / 0.6), y: ((2 / 0.6) * income) / (2 + 2 / 0.6) };
const AUTARKY = tangent(62, 62, Math.sqrt(0.6));
// Rybczynski: same price (slope 1), more labor
const RYB1 = tangent(50, 60, 1), RYB2 = tangent(85, 64, 1);

// Tariff diagrams: supply p = 10 + q, demand p = 110 - q
const supply: Line = { pts: [[4, 14], [82, 92]], label: "S" };
const demand: Line = { pts: [[16, 94], [94, 16]], label: "D" };
const flat = (y: number, label: string, shifted = false): Line => ({ pts: [[0, y], [100, y]], label, shifted });

// Saving and investment against the real interest rate, world rate r* = 62
const saving: Line = { pts: through(50, 45, 0.7, 8, 92), label: "S" };
const investment: Line = { pts: through(50, 45, -0.7, 8, 92), label: "I" };
const S_WORLD = 50 + 17 / 0.7, I_WORLD = 50 - 17 / 0.7;

const T0 = 30;
// flat until t₀, jumps to `jump`, then converges to `end`
const path = (before: number, jump: number, end: number): XY[] =>
  [[0, before], [T0, before], ...curve((t) => end + (jump - end) * Math.exp(-(t - T0) / 16), T0, 96)];

export const DIAGRAMS: Record<string, Diagram> = {
  "asset-market": {
    title: "FX market (top) and money market (bottom)", x: "Interest rate R = rate of return (both panels)", y: E,
    lines: [
      { pts: [[R1, 0], [R1, 92]], label: "home" },
      { pts: [[R2, 0], [R2, 92]], label: "", shifted: true },
      { pts: curve(foreignReturn, 26, 84), label: "foreign" },
    ],
    points: [
      { x: R1, y: foreignReturn(R1), label: "1", xt: "R₁", yt: "E₁", side: 1 },
      { x: R2, y: foreignReturn(R2), label: "2", xt: "R₂", yt: "E₂", side: 1 },
    ],
    arrows: [[[R1 - 2, 80], [R2 + 2, 80]]],
    below: {
      title: "", x: "", y: "Real money M/P (more = further down)",
      lines: [
        { pts: [[0, 40], [92, 40]], label: "M₁/P" },
        { pts: [[0, 62], [92, 62]], label: "M₂/P", shifted: true },
        { pts: curve((m) => m, 24, 90).map(([m]) => [moneyDemand(m), m]), label: "L(R, Y)" },
      ],
      points: [{ x: R1, y: 40, label: "1", xt: "", side: -1 }, { x: R2, y: 62, label: "2", xt: "", side: -1 }],
      arrows: [[[12, 42], [12, 60]]],
    },
  },
  "path-m": {
    title: "Money supply", x: "Time", y: "M", start: T0,
    lines: [{ pts: path(35, 65, 65), label: "" }],
    levels: [{ y: 35, label: "M₁" }, { y: 65, label: "M₂" }],
  },
  "path-p": {
    title: "Price level", x: "Time", y: "P", start: T0,
    lines: [{ pts: path(35, 35, 65), label: "" }],
    levels: [{ y: 35, label: "P₁" }, { y: 65, label: "P₂" }],
  },
  "path-r": {
    title: "Interest rate", x: "Time", y: "R", start: T0,
    lines: [{ pts: path(65, 30, 65), label: "" }],
    levels: [{ y: 65, label: "R₁" }, { y: 30, label: "R₂" }],
  },
  "path-e": {
    title: "Exchange rate", x: "Time", y: E, start: T0,
    lines: [{ pts: path(25, 80, 55), label: "" }],
    levels: [{ y: 25, label: "E₁" }, { y: 80, label: "E₂" }, { y: 55, label: "E₃" }],
    notes: [{ x: 66, y: 85, text: ["overshoots, then settles"] }],
  },
  "dd-aa-monetary": {
    title: "Temporary monetary expansion", x: Y, y: E,
    lines: [dd, aa, { pts: through(65, 62, -0.8, 26, 92), label: "AA₂", shifted: true }],
    points: [{ x: 50, y: 50, label: "1", xt: "Y₁", yt: "E₁" }, { x: 65, y: 62, label: "2", xt: "Y₂", yt: "E₂" }],
    arrows: [[[21, 75], [46, 75]]],
  },
  "dd-aa-fiscal-temporary": {
    title: "Temporary fiscal expansion", x: Y, y: E,
    lines: [dd, aa, ddRight],
    points: [{ x: 50, y: 50, label: "1", xt: "Y₁", yt: "E₁" }, { x: 65, y: 38, label: "2", xt: "Y₂", yt: "E₂" }],
    arrows: [[[59, 55], [83, 55]]],
  },
  "dd-aa-fiscal-permanent": {
    title: "Permanent fiscal expansion", x: Y, y: E,
    lines: [dd, aa, ddRight, { pts: through(50, 26, -0.8, 12, 76), label: "AA₂", shifted: true }],
    points: [{ x: 50, y: 50, label: "1", yt: "E₁" }, { x: 50, y: 26, label: "2", xt: "Yᶠ", yt: "E₂" }],
    arrows: [[[59, 55], [83, 55]], [[20, 71], [20, 53]]],
  },
  "peg-demand-shock": {
    title: "Demand falls under a peg", x: Y, y: E,
    lines: [
      dd, aa,
      { pts: through(30, 50, 0.8, 10, 70), label: "DD₂", shifted: true },
      { pts: through(30, 50, -0.8, 10, 78), label: "AA₂", shifted: true },
    ],
    points: [
      { x: 50, y: 50, label: "1", xt: "Yᶠ", yt: "E₀" },
      { x: 40, y: 58, label: "2", hollow: true },
      { x: 30, y: 50, label: "3", xt: "Y₃" },
    ],
    arrows: [[[78, 74], [62, 74]], [[83, 22], [67, 22]]],
  },
  devaluation: {
    title: "Devaluation", x: Y, y: E,
    lines: [
      { pts: through(30, 50, 0.8, 10, 80), label: "DD" },
      { pts: through(30, 50, -0.8, 10, 78), label: "AA₁" },
      { pts: through(50, 66, -0.8, 18, 92), label: "AA₂", shifted: true },
    ],
    points: [{ x: 30, y: 50, label: "1", xt: "Y₁", yt: "E₀" }, { x: 50, y: 66, label: "2", xt: "Yᶠ", yt: "E₁" }],
    arrows: [[[45, 40], [79, 40]]],
  },
  "dd-aa-xx": {
    title: "DD-AA with the current account", x: Y, y: E,
    lines: [{ ...dd, label: "DD" }, { ...aa, label: "AA" }, { pts: through(50, 50, 0.35, 8, 92), label: "XX" }],
    points: [{ x: 50, y: 50, xt: "Yᶠ", yt: "E₁" }],
    notes: [{ x: 50, y: 88, text: ["above XX: CA surplus"] }, { x: 72, y: 8, text: ["below XX: CA deficit"] }],
  },
  swan: {
    title: "Internal and external balance", x: "Fiscal expansion (G up or T down)", y: E,
    lines: [
      { pts: through(50, 50, -0.8, 10, 90), label: "II" },
      { pts: through(50, 50, 0.8, 10, 90), label: "XX" },
    ],
    points: [{ x: 50, y: 50 }],
    notes: [
      { x: 50, y: 90, text: ["Overemployment", "CA surplus"] },
      { x: 82, y: 53, text: ["Overemployment", "CA deficit"] },
      { x: 50, y: 16, text: ["Unemployment", "CA deficit"] },
      { x: 18, y: 53, text: ["Unemployment", "CA surplus"] },
    ],
  },
  "rs-rd-supply": {
    title: "US supply rises", x: "Relative output Y_US/Y_EU", y: "Real exchange rate q (up = US goods cheaper)",
    lines: [
      { pts: [[40, 4], [40, 92]], label: "RS₁" },
      { pts: [[62, 4], [62, 92]], label: "RS₂", shifted: true },
      { pts: through(40, 42, 0.7, 8, 90), label: "RD" },
    ],
    points: [{ x: 40, y: 42, label: "1", side: -1, yt: "q₁" }, { x: 62, y: 57.4, label: "2", side: -1, yt: "q₂" }],
    arrows: [[[42, 80], [60, 80]]],
  },
  "rs-rd-demand": {
    title: "Demand for US goods rises", x: "Relative output Y_US/Y_EU", y: "Real exchange rate q (up = US goods cheaper)",
    lines: [
      { pts: [[50, 4], [50, 92]], label: "RS" },
      { pts: through(50, 60, 0.7, 8, 88), label: "RD₁" },
      { pts: through(50, 40, 0.7, 12, 92), label: "RD₂", shifted: true },
    ],
    points: [{ x: 50, y: 60, label: "1", side: -1, yt: "q₁" }, { x: 50, y: 40, label: "2", side: -1, yt: "q₂" }],
    arrows: [[[61, 66], [84, 66]]],
  },
  "gg-ll": {
    title: "When does joining pay off?", x: "Economic integration with the area", y: "Gains and losses from joining",
    lines: [
      { pts: through(50, 50, 0.7, 8, 90), label: "GG" },
      { pts: through(50, 50, -0.7, 8, 90), label: "LL" },
    ],
    points: [{ x: 50, y: 50, xt: "θ₁" }],
    notes: [{ x: 22, y: 50, text: ["losses > gains:", "stay out"] }, { x: 80, y: 50, text: ["gains > losses:", "join"] }],
  },
  "ricardo-ppf": {
    title: "Ricardian PPF with trade", x: "Cheese Q_C", y: "Wine Q_W",
    lines: [
      { pts: [[0, 40], [60, 0]], label: "" },
      { pts: [[0, 75], [60, 0]], label: "", shifted: true },
      { pts: indifference(32, 32 * 7 / 12, 8 / 7, 19, 80), label: "", dashed: true },
      { pts: indifference(32, 35, 8 / 7, 20, 80), label: "", dashed: true },
    ],
    points: [{ x: 32, y: 32 * 7 / 12, label: "A" }, { x: 60, y: 0, label: "Q" }, { x: 32, y: 35, label: "C" }],
    notes: [{ x: 9, y: 24, text: ["PPF"] }, { x: 17, y: 77, text: ["trade line"] }],
  },
  "ricardo-rs-rd": {
    title: "World relative supply and demand", x: "World relative quantity of cheese", y: "Relative price P_C/P_W",
    lines: [
      { pts: [[0, 30], [45, 30], [45, 70], [100, 70]], label: "RS" },
      { pts: through(45, 52, -0.9, 8, 85), label: "RD" },
    ],
    points: [{ x: 45, y: 52, label: "1", yt: "P", side: 1 }],
    levels: [{ y: 30, label: "H" }, { y: 70, label: "F" }],
  },
  "ricardo-wage": {
    title: "Many goods: the relative wage", x: "Relative labor supply L/L*", y: "Relative wage w/w*",
    lines: [
      { pts: [[5, 92], [12, 75], [28, 75], [34, 58], [52, 58], [60, 40], [76, 40], [86, 22]], label: "RD" },
      { pts: [[56, 0], [56, 92]], label: "RS" },
    ],
    points: [{ x: 56, y: 49, label: "1", side: 1 }],
    notes: [{ x: 80, y: 74, text: ["steps above 1:", "Home makes them"] }, { x: 26, y: 26, text: ["steps below 1:", "Foreign makes them"] }],
  },
  "specific-factors-wage": {
    title: "The price of manufactures rises", x: "Labor (manufactures → from left, food ← from right)", y: "Wage w", frame: "right",
    // M₂ is M₁ × 1.6, so the curve rises by the full 60% while the wage rises only 23% (45 to 55.4)
    lines: [
      { pts: through(50, 45, -0.7, 8, 88), label: "M₁" },
      { pts: through(50, 72, -1.12, 26, 84), label: "M₂", shifted: true },
      { pts: through(50, 45, 0.7, 8, 90), label: "F" },
    ],
    points: [
      { x: 50, y: 45, label: "1", xt: "L₁", yt: "w₁" },
      { x: 118 / 1.82, y: 10 + (0.7 * 118) / 1.82, label: "2", xt: "L₂", yt: "w₂" },
    ],
    arrows: [[[32, 60], [32, 89]]],
  },
  "specific-factors-ppf": {
    title: "Bowed-out PPF", x: "Manufactures", y: "Food",
    lines: [{ pts: ppf(75, 75), label: "PPF" }, { pts: through(tangent(75, 75, 1).x, tangent(75, 75, 1).y, -1, 14, 84), label: "price line" }],
    points: [{ ...tangent(75, 75, 1), label: "Q" }],
  },
  "factor-intensity": {
    title: "Factor intensity", x: "Land per worker T/L", y: "Wage relative to rent w/r",
    lines: [{ pts: [[0, 0], [40, 90]], label: "cloth" }, { pts: [[0, 0], [90, 70]], label: "food" }],
    points: [
      { x: 45 / 2.25, y: 45, xt: "cloth", along: true },
      { x: (45 * 9) / 7, y: 45, xt: "food", yt: "w/r", along: true },
    ],
  },
  "ss-curve": {
    title: "Goods prices and factor prices", x: "Wage relative to rent w/r", y: "Relative price of cloth P_C/P_F",
    lines: [{ pts: curve((w) => 9.5 * Math.sqrt(w), 6, 88), label: "SS" }],
    points: [
      { x: 30, y: 9.5 * Math.sqrt(30), label: "1", xt: "(w/r)₁", yt: "P₁", along: true },
      { x: 62, y: 9.5 * Math.sqrt(62), label: "2", xt: "(w/r)₂", yt: "P₂", along: true },
    ],
  },
  "factor-box": {
    title: "Box diagram", x: "Total labor", y: "Total land", frame: "box",
    lines: [{ pts: [[0, 0], [84, 42]], label: "cloth" }, { pts: [[42, 7.2], [100, 100]], label: "food" }],
    points: [{ x: 60 / 1.1, y: 30 / 1.1, label: "1", xt: "L_C", yt: "T_C" }],
    notes: [{ x: 16, y: 90, text: ["cloth: from", "bottom left"] }, { x: 70, y: 90, text: ["food: from", "top right"] }],
  },
  "trade-triangle": {
    title: "PPF with trade", x: "Export good (Q, D)", y: "Import good (Q, D)",
    lines: [
      { pts: ppf(62, 62), label: "PPF" },
      { pts: through(Q.x, Q.y, -2, 20, 60), label: "price line", shifted: true },
      { pts: indifference(C.x, C.y, 0.6, 21, 78), label: "U", dashed: true },
      { pts: [[C.x, C.y], [C.x, Q.y], [Q.x, Q.y]], label: "", dashed: true },
    ],
    points: [{ ...AUTARKY, label: "A", along: true }, { ...Q, label: "Q", side: 1 }, { ...C, label: "C", side: 1 }],
    notes: [{ x: 14, y: 42, text: ["imports"] }, { x: 41, y: 20, text: ["exports"] }],
  },
  rybczynski: {
    title: "More labor, same prices", x: "Labor-intensive good", y: "Capital-intensive good",
    lines: [
      { pts: ppf(50, 60), label: "PPF₁" },
      { pts: ppf(85, 64, 4), label: "PPF₂", shifted: true },
      { pts: through(RYB1.x, RYB1.y, -1, 6, 56), label: "P" },
      { pts: through(RYB2.x, RYB2.y, -1, 30, 86), label: "P", shifted: true },
    ],
    points: [{ ...RYB1, label: "1" }, { ...RYB2, label: "2" }],
  },
  "tot-supply": {
    title: "World supply of your export rises", x: "World Q_export/Q_import", y: "Your terms of trade P_export/P_import",
    lines: [{ ...dd, label: "RS₁" }, { ...aa, label: "RD" }, { ...ddRight, label: "RS₂" }],
    points: [{ x: 50, y: 50, label: "1", yt: "T₁" }, { x: 65, y: 38, label: "2", yt: "T₂" }],
    arrows: [[[59, 55], [83, 55]]],
  },
  "tot-demand": {
    title: "World demand for your export rises", x: "World Q_export/Q_import", y: "Your terms of trade P_export/P_import",
    lines: [{ ...dd, label: "RS" }, { ...aa, label: "RD₁" }, { pts: through(65, 62, -0.8, 26, 92), label: "RD₂", shifted: true }],
    points: [{ x: 50, y: 50, label: "1", yt: "T₁" }, { x: 65, y: 62, label: "2", yt: "T₂" }],
    arrows: [[[21, 75], [46, 75]]],
  },
  "saving-investment": {
    title: "Saving, investment and the CA", x: "Saving S, investment I", y: "Real interest rate r",
    lines: [saving, investment, flat(62, "r*")],
    points: [{ x: I_WORLD, y: 62, xt: "I₁" }, { x: S_WORLD, y: 62, xt: "S₁" }],
    notes: [{ x: 50, y: 66, text: ["CA surplus = S₁ − I₁"] }],
  },
  "saving-falls": {
    title: "Government saving falls", x: "Saving S, investment I", y: "Real interest rate r",
    lines: [{ ...saving, label: "S" }, investment, flat(62, "r*"), { pts: through(50, 62, 0.7, 10, 84), label: "S′", shifted: true }],
    points: [{ x: I_WORLD, y: 62, xt: "I₁" }, { x: 50, y: 62, xt: "S₂" }, { x: S_WORLD, y: 62, xt: "S₁" }],
    arrows: [[[86, 72], [66, 72]]],
  },
  "tariff-small": {
    title: "Tariff in a small country", x: "Quantity", y: "Price",
    fills: [{ pts: [[20, 30], [35, 30], [35, 45]] }, { pts: [[65, 30], [80, 30], [65, 45]] }],
    lines: [supply, demand, flat(30, "P_W"), flat(45, "P_W + t", true)],
    points: [
      { x: 20, y: 30, xt: "S₁" }, { x: 35, y: 45, xt: "S₂" },
      { x: 65, y: 45, xt: "D₂" }, { x: 80, y: 30, xt: "D₁" },
    ],
    notes: [
      { x: 12, y: 35, text: ["a"] }, { x: 31, y: 32, text: ["b"] },
      { x: 50, y: 35, text: ["c"] }, { x: 69, y: 32, text: ["d"] },
    ],
  },
  "tariff-large": {
    title: "Tariff in a large country", x: "Quantity", y: "Price",
    fills: [
      { pts: [[30, 40], [40, 40], [40, 50]] }, { pts: [[60, 40], [70, 40], [60, 50]] },
      { pts: [[40, 30], [60, 30], [60, 40], [40, 40]], gain: true },
    ],
    lines: [supply, demand, flat(40, "P_W"), flat(50, "P_T", true), flat(30, "P_T*", true)],
    points: [
      { x: 30, y: 40, xt: "S₁" }, { x: 40, y: 50, xt: "S₂" },
      { x: 60, y: 50, xt: "D₂" }, { x: 70, y: 40, xt: "D₁" },
    ],
    notes: [
      { x: 14, y: 43, text: ["a"] }, { x: 37.5, y: 41.5, text: ["b"] }, { x: 50, y: 43, text: ["c"] },
      { x: 62.5, y: 41.5, text: ["d"] }, { x: 50, y: 33, text: ["e"] },
    ],
  },
  // PP: P = 15 + 1440/n. CC: average cost = 15 + 0.9n, and 15 + 0.45n once the market has doubled.
  "scale-cc-pp": {
    title: "Trade makes the market bigger", x: "Number of firms (varieties) n", y: "Price P, average cost AC",
    lines: [
      { pts: curve((n) => 15 + 1440 / n, 19, 92), label: "PP" },
      { pts: [[5, 19.5], [86, 92.4]], label: "CC₁" },
      { pts: [[5, 17.25], [92, 56.4]], label: "CC₂", shifted: true },
    ],
    points: [
      { x: 40, y: 51, label: "1", xt: "n₁", yt: "P₁" },
      { x: Math.sqrt(3200), y: 15 + 0.45 * Math.sqrt(3200), label: "2", xt: "n₂", yt: "P₂" },
    ],
    arrows: [[[78, 83], [78, 53]]],
  },
};
