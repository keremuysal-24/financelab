"use client";

import Link from "next/link";
import Image, { getImageProps } from "next/image";
import { useEffect, useRef } from "react";
import { preload } from "react-dom";
import { SECTIONS } from "@/lib/sections";

// Motion copied from the Framer "Ticker" on eugenewan.art (speed 0.4, 10% easing per frame).
const SPEED = 0.4; // px moved per unit of wheel/scroll delta, and px per frame when drifting
const EASE = 0.1; // each frame the row closes 10% of the gap to where it is heading
const SETS = 3; // one real set + two copies, so the loop never shows a gap on wide screens

export default function BoxTicker() {
  // Fetch each tool's hero photo now, so it is on screen while the page slides in rather than popping in after.
  // fill + sizes="100vw" must match the hero <Image> so the browser picks the same file.
  for (const s of SECTIONS) {
    if (!s.hero) continue;
    const { props } = getImageProps({ src: s.hero, alt: "", fill: true, sizes: "100vw" });
    preload(props.src, { as: "image", imageSrcSet: props.srcSet, imageSizes: props.sizes });
  }
  const row = useRef<HTMLUListElement>(null);

  useEffect(() => {
    const ul = row.current!;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Touch screens drift on their own; with a mouse the row moves only when you scroll.
    const drift = matchMedia("(pointer: coarse)").matches && !reduce;
    const ease = reduce ? 1 : EASE;

    let loop = 0; // width of one set of boxes, gap included
    const measure = () => {
      loop = (ul.children[SECTIONS.length] as HTMLElement).offsetLeft - (ul.children[0] as HTMLElement).offsetLeft;
    };
    measure();

    let target = 0, shown = 0, lastY = scrollY, raf = 0;
    const frame = () => {
      if (!drift) target -= (scrollY - lastY) * SPEED;
      else target -= SPEED;
      lastY = scrollY;
      shown += (target - shown) * ease;
      // wrap by exactly one set so the jump lands on an identical copy
      if (shown < 0) { shown += loop; target += loop; }
      else if (shown >= loop) { shown -= loop; target -= loop; }
      ul.style.transform = `translateX(${-shown}px)`;
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);

    // When the page can't scroll, the wheel drives the row instead.
    const wheel = (e: WheelEvent) => {
      if (document.documentElement.scrollHeight > innerHeight) return;
      e.preventDefault();
      target -= e.deltaY * SPEED;
    };
    addEventListener("wheel", wheel, { passive: false });
    addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(raf);
      removeEventListener("wheel", wheel);
      removeEventListener("resize", measure);
    };
  }, []);

  return (
    <section className="ticker" aria-label="Sections">
      <ul ref={row}>
        {Array.from({ length: SETS }, (_, set) =>
          SECTIONS.map((s) => (
            // copies stay clickable (they're what's on screen after a loop) but are hidden from screen readers and Tab
            <li key={`${set}-${s.slug}`} aria-hidden={set > 0 || undefined}>
              <Link href={`/${s.slug}`} transitionTypes={s.hero ? ["open-tool"] : undefined} className={`box tone-${s.slug}`} tabIndex={set > 0 ? -1 : undefined}>
                <div className="box-sleeve">
                  {/* cover: the tool's hero photo; sections with no page yet keep their tone colour */}
                  <div className={`box-cover${s.hero ? " box-cover-photo" : ""}`} aria-hidden="true">
                    {s.hero && <Image src={s.hero} alt="" fill sizes="265px" className="box-cover-img" />}
                    <span>{s.name}</span>
                  </div>
                </div>
                <div className="box-text">
                  <strong>{s.name}</strong>
                  <span>{s.about}</span>
                </div>
              </Link>
            </li>
          )),
        )}
      </ul>
    </section>
  );
}
