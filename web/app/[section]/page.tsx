import Link from "next/link";
import { notFound } from "next/navigation";
import { ViewTransition } from "react";
import ToolHero from "@/components/ToolHero";
import { SECTIONS } from "@/lib/sections";

// One page for every section that has no page of its own yet (Returns has app/returns).
// Any other URL hits notFound() below.

// Every page is prerendered from generateStaticParams, so waiting on params costs nothing here.
export const instant = false;

export function generateStaticParams() {
  return SECTIONS.filter((s) => !s.built).map((s) => ({ section: s.slug }));
}

export default async function SectionPage({ params }: PageProps<"/[section]">) {
  const { section } = await params;
  const s = SECTIONS.find((x) => x.slug === section);
  if (!s) notFound();
  return (
    // slides up and fades in over the home page when opened from a home box (CSS: .tool-in in globals.css)
    <ViewTransition enter={{ "open-tool": "tool-in", default: "none" }} default="none">
    <div className="tool-page">
      {s.hero && <ToolHero src={s.hero} title={s.name.toLowerCase()} kind={s.status} tag="Not built yet" />}
      <main className="tool-body">
        <section>
          <p className="tool-label">What it will do:</p>
          <p className="tool-summary">{s.about}. This section isn&apos;t built yet, so there&apos;s nothing to calculate here.</p>
        </section>
        <p className="tool-foot"><Link href="/">All tools</Link></p>
      </main>
    </div>
    </ViewTransition>
  );
}
