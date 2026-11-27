"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export default function TopBar() {
  const path = usePathname();
  return (
    <header className="topbar">
      <Link href="/" className="logo" aria-current={path === "/" ? "page" : undefined}>Finlab</Link>
    </header>
  );
}
