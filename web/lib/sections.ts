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
  { slug: "company", name: "Company", about: "One ticker: screen, DCF, trading comps and football field", status: "Live", built: true, hero: "/covers/company-hero.jpg" },
  { slug: "returns", name: "Returns", about: "Simple return and CAGR between two values", status: "Live", built: true, hero: "/covers/returns-hero.jpg" },
  { slug: "macro", name: "Macro", about: "Dutch inflation, NL vs the euro area, ECB rates and the yield curve", status: "Live", built: true, hero: "/covers/macro-hero.jpg" },
  { slug: "portfolio", name: "Portfolio", about: "Volatility, Sharpe, drawdown and VaR from stored prices", status: "Live", built: true, hero: "/covers/portfolio-hero.jpg" },
  { slug: "data", name: "Data", about: "Quality checks on every stored price series: gaps, stale prices, outliers, feed age", status: "Live", built: true, hero: "/covers/data-servers.jpg" }, // Photo: panumas nikhomkhai on Pexels (pexels.com/photo/37730212), Pexels licence
  { slug: "reports", name: "Reports", about: "Research write-ups built from the numbers", status: "Planned", built: false, hero: "/covers/reports-newspapers.jpg" }, // Photo: Suzy Hazelwood on Pexels (pexels.com/photo/3866816), Pexels licence
];
