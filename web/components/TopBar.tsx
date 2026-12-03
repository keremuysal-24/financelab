"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SECTIONS } from "@/lib/sections";

const LINKS = [
  { href: "/guide", label: "Guide" },
  { href: "/notes", label: "IBEB" },
  { href: "/blog", label: "Blog" },
];

// Is the link for this page (or one under it)?
function isCurrent(href: string, path: string) {
  return path === href || path.startsWith(`${href}/`);
}

export default function TopBar() {
  const path = usePathname();
  // the homepage and tool pages with a full-screen hero carry their own corner links instead
  if (path === "/" || SECTIONS.some((s) => s.hero && (path === `/${s.slug}` || path.startsWith(`/${s.slug}/`)))) return null;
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
