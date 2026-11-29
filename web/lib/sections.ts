// The site's sections, shared by the home page and the section pages.
export type Section = {
  slug: string; // URL path: /<slug>
  name: string;
  about: string;
  status: string;
  built: boolean; // true once the section has a working page of its own
  hero?: string; // full-screen cover photo; a section with one also fades in from its home box
};

export const SECTIONS: Section[] = [
  { slug: "company", name: "Company", about: "Pick a ticker: returns, business, debt and value in one page", status: "Live", built: true },
  { slug: "returns", name: "Returns", about: "Simple return and CAGR between two values", status: "Live", built: true, hero: "/covers/returns-hero.jpg" },
  { slug: "valuation", name: "Valuation", about: "DCF from free cash flow to value per share", status: "Live", built: true },
  { slug: "macro", name: "Macro", about: "Official statistics, labelled and comparable", status: "Planned", built: false },
  { slug: "portfolio", name: "Portfolio", about: "Risk, return and the efficient frontier", status: "Planned", built: false },
  { slug: "data", name: "Data", about: "Import prices from a CSV, checked row by row", status: "Command line", built: false },
  { slug: "reports", name: "Reports", about: "Research write-ups built from the numbers", status: "Planned", built: false },
];
