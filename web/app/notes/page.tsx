import Link from "next/link";
import type { Metadata } from "next";
import { getNotes, NOTE_STATUSES } from "@/lib/content";

export const metadata: Metadata = { title: "Notes · finlab" };

export default function NotesPage() {
  const notes = getNotes();
  const courses = [...new Set(notes.map((n) => n.course))].sort();
  return (
    <main className="page">
      <header className="page-header">
        <h1>Notes</h1>
        <p className="lede">Course notes, and how far each topic has sunk in.</p>
      </header>
      {courses.length === 0 && <p className="lede">No notes yet. Add a file under web/content/notes/&lt;course&gt;/.</p>}
      {courses.map((course) => {
        const own = notes.filter((n) => n.course === course);
        return (
          <section key={course} className="entry-group">
            <h2>{course}</h2>
            {/* progress: how many topics are at each status */}
            <p className="meta">
              {NOTE_STATUSES.map((s) => `${own.filter((n) => n.status === s).length} ${s}`).join(" · ")}
            </p>
            <ul className="entry-list">
              {own.map((n) => (
                <li key={n.slug}>
                  <Link href={`/notes/${n.course}/${n.slug}`}>{n.title}</Link>
                  <span className="meta">{n.date} · <span className={`status status-${n.status}`}>{n.status}</span></span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </main>
  );
}
