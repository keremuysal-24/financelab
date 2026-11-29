"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SECTIONS } from "@/lib/sections";

const LINKS = [
  { href: "/tools", label: "Tools" },
  { href: "/guide", label: "Guide" },
  { href: "/notes", label: "IBEB" },
  { href: "/blog", label: "Blog" },
];

// Is the link for this page? Tools also covers each tool's own page (/returns, /valuation, …).
function isCurrent(href: string, path: string) {
  if (path === href || path.startsWith(`${href}/`)) return true;
  return href === "/tools" && SECTIONS.some((s) => path === `/${s.slug}`);
}

export default function TopBar() {
  const path = usePathname();
  // the homepage and tool pages with a full-screen hero carry their own corner links instead
  if (path === "/" || SECTIONS.some((s) => s.hero && path === `/${s.slug}`)) return null;
  return (
    <header className="topbar">
      <nav className="topbar-links" aria-label="Sections">
        <Link href="/" className="topbar-logo" aria-label="Finlab home">F</Link>
        {LINKS.map(({ href, label }) => (
          <Link key={href} href={href} aria-current={isCurrent(href, path) ? "page" : undefined}>
            {label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
