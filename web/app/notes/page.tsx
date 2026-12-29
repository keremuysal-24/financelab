import Link from "next/link";
import type { Metadata } from "next";
import { getNotes } from "@/lib/content";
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
        <p className="lede">Course notes.</p>
      </header>
      {courses.map((course) => {
        const own = notes.filter((n) => n.course === course);
        // a course with a single note: its heading is the link, with no list below
        if (own.length === 1) {
          return (
            <section key={course} className="entry-group">
              <h2><Link href={`/notes/${course}/${own[0].slug}`}>{courseName(course)}</Link></h2>
            </section>
          );
        }
        return (
          <section key={course} className="entry-group">
            <h2>{courseName(course)}</h2>
            {own.length === 0 && <p className="meta">No notes yet. Add them in web/content/notes/{course}/.</p>}
            <ul className="entry-list">
              {own.map((n) => (
                <li key={n.slug}>
                  <Link href={`/notes/${n.course}/${n.slug}`}>{n.title}</Link>
                  <span className="meta">{n.date}</span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </main>
  );
}
