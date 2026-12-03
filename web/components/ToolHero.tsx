import Image from "next/image";
import Link from "next/link";

// The full-screen cover every tool page opens with (after eugenewan.art project pages).
// The top bar is hidden on these pages (TopBar.tsx), so the hero carries the corner links instead.
export default function ToolHero({ src, title, kind, tag }: { src: string; title: string; kind: string; tag: string }) {
  return (
    <header className="tool-hero">
      <Image src={src} alt="" fill priority sizes="100vw" className="tool-hero-img" />
      <nav className="home-links" aria-label="More">
        <Link href="/" className="home-mark" aria-label="Finlab home">F.</Link>
        <Link href="/guide">Guide</Link>
        <Link href="/notes">IBEB</Link>
        <Link href="/blog">Blog</Link>
      </nav>
      <h1>{title}</h1>
      <p className="tool-hero-kind">{kind}</p>
      <p className="tool-hero-tag">{tag}</p>
    </header>
  );
}
