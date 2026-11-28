"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export default function TopBar() {
  const path = usePathname();
  // highlighted while on the section or any page inside it (e.g. /notes/macro-101/is-lm)
  const nav = (href: string, label: string) => (
    <Link href={href} className="logo nav-link" aria-current={path.startsWith(href) ? "page" : undefined}>{label}</Link>
  );
  return (
    <header className="topbar">
      <nav className="nav-side nav-left">{nav("/tools", "Tools")}</nav>
      <Link href="/" className="logo" aria-current={path === "/" ? "page" : undefined}>Finlab</Link>
      <nav className="nav-side">{nav("/notes", "Notes")}{nav("/blog", "Blog")}</nav>
    </header>
  );
}
