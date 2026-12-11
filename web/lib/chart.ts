// One text style for every hand-drawn SVG chart, so a screenshot of any chart looks the same on a slide.
// Colours stay currentColor: charts follow the page's light or dark theme, and print black on white.
export const AXIS = { fontSize: 11, fill: "currentColor", fillOpacity: 0.65 } as const; // ticks, axis labels, notes
export const LABEL = { fontSize: 12, fill: "currentColor" } as const; // series names and end-of-line values
