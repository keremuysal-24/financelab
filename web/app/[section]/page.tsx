import { notFound } from "next/navigation";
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
    <main className="page">
      <header className="page-header">
        <h1>{s.name}</h1>
        <p className="lede">{s.about}.</p>
      </header>
      <p className="panel" style={{ marginTop: 28 }}>
        <span className="eyebrow">{s.status}</span>
        <br />
        This section isn&apos;t built yet, so there&apos;s nothing to calculate here.
      </p>
    </main>
  );
}
