import Link from "next/link";
import { notFound } from "next/navigation";
import Prose from "@/components/Prose";
import { getPosts } from "@/lib/content";

// Every page is prerendered from generateStaticParams, so waiting on params costs nothing here.
export const instant = false;

export function generateStaticParams() {
  const params = getPosts().map((p) => ({ slug: p.slug }));
  // The build needs at least one entry; with no posts yet, this one just renders the 404 page.
  return params.length ? params : [{ slug: "none" }];
}

export default async function PostPage({ params }: PageProps<"/blog/[slug]">) {
  const { slug } = await params;
  const post = getPosts().find((p) => p.slug === slug);
  if (!post) notFound();
  return (
    <main className="page">
      <p className="meta"><Link href="/blog">← Blog</Link></p>
      <header className="page-header">
        <h1>{post.title}</h1>
        <p className="meta">{post.category} · {post.date}</p>
      </header>
      <Prose>{post.body}</Prose>
    </main>
  );
}
