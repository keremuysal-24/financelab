import Link from "next/link";
import { notFound } from "next/navigation";
import Prose from "@/components/Prose";
import { getNotes } from "@/lib/content";

// Every page is prerendered from generateStaticParams, so waiting on params costs nothing here.
export const instant = false;

export function generateStaticParams() {
  return getNotes().map((n) => ({ course: n.course, slug: n.slug }));
}

export default async function NotePage({ params }: PageProps<"/notes/[course]/[slug]">) {
  const { course, slug } = await params;
  const note = getNotes().find((n) => n.course === course && n.slug === slug);
  if (!note) notFound();
  return (
    <main className="page">
      <p className="meta"><Link href="/notes">← Notes</Link> · {note.course}</p>
      <header className="page-header">
        <h1>{note.title}</h1>
        <p className="meta">{note.date} · <span className={`status status-${note.status}`}>{note.status}</span></p>
      </header>
      <Prose>{note.body}</Prose>
    </main>
  );
}
