// Notes and blog posts are Markdown files under web/content/, read at build time.
//   content/notes/<course>/<slug>.md  ->  /notes/<course>/<slug>
//   content/blog/<slug>.md            ->  /blog/<slug>
// Each file starts with a front matter block of `key: value` lines between `---` fences.
import fs from "node:fs";
import path from "node:path";

const ROOT = path.join(process.cwd(), "content");

export const NOTE_STATUSES = ["learning", "revised", "confident"] as const;
export type NoteStatus = (typeof NOTE_STATUSES)[number];

export type Note = { course: string; slug: string; title: string; date: string; status: NoteStatus; body: string };

// Each category reuses a section colour (tone-<tone> in globals.css) for its picture tiles.
export const BLOG_CATEGORIES = [
  { name: "Markets", tone: "portfolio" },
  { name: "Macro", tone: "macro" },
  { name: "Valuation", tone: "valuation" },
] as const;
export type BlogCategory = (typeof BLOG_CATEGORIES)[number]["name"];

// image is optional: a path under web/public, e.g. /blog/yield-curve.png
// placeholder: yes marks filler articles, so the page labels them
export type Post = {
  slug: string; title: string; date: string; summary: string; category: BlogCategory; image?: string; placeholder: boolean; body: string;
};

// shortcut: only flat `key: value` lines, no YAML lists or nesting; switch to a YAML parser if notes need them.
export function parseFrontmatter(text: string): { data: Record<string, string>; body: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(text);
  if (!m) return { data: {}, body: text };
  const data: Record<string, string> = {};
  for (const line of m[1].split(/\r?\n/)) {
    const i = line.indexOf(":");
    if (i > 0) data[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return { data, body: text.slice(m[0].length) };
}

// A missing field stops the build with the file name, instead of showing a blank title or date.
function need(data: Record<string, string>, key: string, file: string): string {
  const v = data[key];
  if (!v) throw new Error(`${file}: front matter is missing "${key}"`);
  return v;
}

function mdFiles(dir: string): string[] {
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith(".md")) : [];
}

const newestFirst = (a: { date: string }, b: { date: string }) => b.date.localeCompare(a.date);

export function getNotes(): Note[] {
  const dir = path.join(ROOT, "notes");
  if (!fs.existsSync(dir)) return [];
  const courses = fs.readdirSync(dir, { withFileTypes: true }).filter((d) => d.isDirectory());
  return courses
    .flatMap((c) =>
      mdFiles(path.join(dir, c.name)).map((f) => {
        const file = path.join("notes", c.name, f);
        const { data, body } = parseFrontmatter(fs.readFileSync(path.join(ROOT, file), "utf8"));
        const status = need(data, "status", file);
        if (!NOTE_STATUSES.includes(status as NoteStatus)) {
          throw new Error(`${file}: status must be one of ${NOTE_STATUSES.join(", ")}, got "${status}"`);
        }
        return {
          course: c.name, slug: f.slice(0, -3), body, status: status as NoteStatus,
          title: need(data, "title", file), date: need(data, "date", file),
        };
      }),
    )
    .sort(newestFirst);
}

export function getPosts(): Post[] {
  const dir = path.join(ROOT, "blog");
  return mdFiles(dir)
    .map((f) => {
      const file = path.join("blog", f);
      const { data, body } = parseFrontmatter(fs.readFileSync(path.join(ROOT, file), "utf8"));
      const category = need(data, "category", file);
      if (!BLOG_CATEGORIES.some((c) => c.name === category)) {
        throw new Error(`${file}: category must be one of ${BLOG_CATEGORIES.map((c) => c.name).join(", ")}, got "${category}"`);
      }
      return {
        slug: f.slice(0, -3), body, category: category as BlogCategory, image: data.image || undefined, placeholder: data.placeholder === "yes",
        title: need(data, "title", file), date: need(data, "date", file), summary: need(data, "summary", file),
      };
    })
    .sort(newestFirst);
}
