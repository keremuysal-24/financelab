import Link from "next/link";
import type { Metadata } from "next";
import { getNotes, NOTE_STATUSES } from "@/lib/content";
import { COURSES, courseName } from "@/lib/courses";

export const metadata: Metadata = { title: "IBEB · finlab" };

export default function NotesPage() {
  const notes = getNotes();
  // listed courses first, in list order, then any other notes folders
  const courses = [...new Set([...COURSES.map((c) => c.slug), ...notes.map((n) => n.course).sort()])];
  return (
    <main className="page">
      <header className="page-header">
        <h1>IBEB</h1>
        <p className="lede">Course notes, and how far each topic has sunk in.</p>
      </header>
      {courses.map((course) => {
        const own = notes.filter((n) => n.course === course);
        return (
          <section key={course} className="entry-group">
            <h2>{courseName(course)}</h2>
            {/* progress: how many topics are at each status */}
            {own.length > 0 && <p className="meta">
              {NOTE_STATUSES.map((s) => `${own.filter((n) => n.status === s).length} ${s}`).join(" · ")}
            </p>}
            {own.length === 0 && <p className="meta">No notes yet. Add them in web/content/notes/{course}/.</p>}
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
