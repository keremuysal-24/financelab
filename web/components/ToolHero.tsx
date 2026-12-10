"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef } from "react";

// Colour each corner link black or white, whichever contrasts more with the patch of photo behind it.
function tintLinks(hero: HTMLElement) {
  const img = hero.querySelector("img");
  if (!img?.complete || !img.naturalWidth) return;
  const box = hero.getBoundingClientRect();
  // where object-fit: cover puts the photo inside the hero
  const scale = Math.max(box.width / img.naturalWidth, box.height / img.naturalHeight);
  const w = img.naturalWidth * scale;
  const h = img.naturalHeight * scale;
  for (const link of hero.querySelectorAll<HTMLAnchorElement>(".home-links a")) {
    const r = link.getBoundingClientRect();
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(r.width);
    canvas.height = Math.ceil(r.height);
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx || !canvas.width || !canvas.height) continue;
    ctx.drawImage(img, (box.width - w) / 2 - (r.left - box.left), (box.height - h) / 2 - (r.top - box.top), w, h);
    const px = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    const linear = (c: number) => (c <= 10 ? c / 3294.6 : ((c / 255 + 0.055) / 1.055) ** 2.4);
    let sum = 0;
    for (let i = 0; i < px.length; i += 4) sum += 0.2126 * linear(px[i]) + 0.7152 * linear(px[i + 1]) + 0.0722 * linear(px[i + 2]);
    // 0.179 is the WCAG luminance where black and white text contrast equally
    link.style.color = sum / (px.length / 4) > 0.179 ? "#000000" : "#ffffff";
  }
}

// The full-screen cover every tool page opens with (after eugenewan.art project pages).
// The top bar is hidden on these pages (TopBar.tsx), so the hero carries the corner links instead.
export default function ToolHero({ src, title, kind, tag }: { src: string; title: string; kind: string; tag: string }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const tint = () => ref.current && tintLinks(ref.current);
    tint(); // the photo may have loaded before React attached onLoad
    window.addEventListener("resize", tint);
    return () => window.removeEventListener("resize", tint);
  }, [src]);
  return (
    <header className="tool-hero" ref={ref}>
      <Image src={src} alt="" fill priority sizes="100vw" className="tool-hero-img" onLoad={() => ref.current && tintLinks(ref.current)} />
      <nav className="home-links" aria-label="More">
        <Link href="/" className="home-mark" aria-label="Finlab home">F.</Link>
        <Link href="/notes">IBEB</Link>
        <Link href="/blog">Blog</Link>
      </nav>
      <h1>{title}</h1>
      <p className="tool-hero-kind">{kind}</p>
      <p className="tool-hero-tag">{tag}</p>
    </header>
  );
}
