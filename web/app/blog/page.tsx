import Link from "next/link";
import type { Metadata } from "next";
import { getPosts } from "@/lib/content";

export const metadata: Metadata = { title: "Blog · finlab" };

export default function BlogPage() {
  const posts = getPosts();
  return (
    <main className="page">
      <header className="page-header">
        <h1>Blog</h1>
        <p className="lede">Short researched pieces on finance topics, with sources.</p>
      </header>
      {posts.length === 0 && <p className="lede">No posts yet. Add a file under web/content/blog/.</p>}
      <ul className="entry-list entry-group">
        {posts.map((p) => (
          <li key={p.slug}>
            <Link href={`/blog/${p.slug}`}>{p.title}</Link>
            <span className="meta">{p.date}</span>
            <p className="entry-summary">{p.summary}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
