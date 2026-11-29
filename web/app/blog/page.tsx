import Link from "next/link";
import type { Metadata } from "next";
import { BLOG_CATEGORIES, getPosts, type Post } from "@/lib/content";

export const metadata: Metadata = { title: "Blog · finlab" };

// News-front layout: lead story on top, a column per category under it,
// a "Latest" list beside them and a topics box on the right.
export default function BlogPage() {
  const posts = getPosts();
  const [lead, ...rest] = posts;
  if (!lead) {
    return (
      <main className="page">
        <header className="page-header"><h1>Blog</h1></header>
        <p className="lede">No posts yet. Add a file under web/content/blog/.</p>
      </main>
    );
  }
  // the lead's bullets: the next posts in its own category
  const related = rest.filter((p) => p.category === lead.category).slice(0, 2);
  return (
    <main className="news">
      <div className="news-main">
        <article className="lead">
          <Link href={`/blog/${lead.slug}`} className="lead-art"><Art post={lead} /></Link>
          <div>
            <h1 className="lead-title"><Link href={`/blog/${lead.slug}`}>{lead.title}</Link></h1>
            <Meta post={lead} />
            <p className="lead-summary">{lead.summary}</p>
            {related.length > 0 && (
              <ul className="lead-related">
                {related.map((p) => <li key={p.slug}><Link href={`/blog/${p.slug}`}>{p.title}</Link></li>)}
              </ul>
            )}
          </div>
        </article>

        <div className="news-cols">
          {BLOG_CATEGORIES.map((c) => {
            const [top, ...more] = rest.filter((p) => p.category === c.name);
            return (
              <section key={c.name} id={c.name.toLowerCase()} className="news-col">
                <h2 className="news-head">{c.name}</h2>
                {top ? (
                  <>
                    <Link href={`/blog/${top.slug}`} className="news-card">
                      <span className="news-card-art"><Art post={top} /></span>
                      <span className="news-card-title">{top.title}</span>
                    </Link>
                    <Meta post={top} />
                    <ul className="news-more">
                      {more.slice(0, 2).map((p) => <li key={p.slug}><Link href={`/blog/${p.slug}`}>{p.title}</Link></li>)}
                    </ul>
                  </>
                ) : (
                  <p className="meta">No posts yet.</p>
                )}
              </section>
            );
          })}
        </div>
      </div>

      {/* newest first; there is no view tracking, so this can't honestly be called "Popular" */}
      <aside className="news-latest">
        <h2 className="news-head">Latest</h2>
        <ol>
          {posts.slice(0, 6).map((p) => (
            <li key={p.slug}>
              <Link href={`/blog/${p.slug}`}>{p.title}</Link>
              <Meta post={p} />
            </li>
          ))}
        </ol>
      </aside>

      <aside className="news-side">
        <div className="news-box">
          <h2 className="news-head">Topics</h2>
          <ul className="news-topics">
            {BLOG_CATEGORIES.map((c) => (
              <li key={c.name}>
                <a href={`#${c.name.toLowerCase()}`}><span className={`topic-dot tone-${c.tone}`} />{c.name}</a>
                <span className="meta">{posts.filter((p) => p.category === c.name).length} posts</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="news-box">
          <h2 className="news-head">About</h2>
          <p className="meta">Short articles on finance topics, written to learn. Every claim cites its source.</p>
        </div>
      </aside>
    </main>
  );
}

// The post's picture, or a tile in its category's colour when it has none.
function Art({ post }: { post: Post }) {
  if (post.image) return <img src={post.image} alt="" className="art-img" />;
  const tone = BLOG_CATEGORIES.find((c) => c.name === post.category)!.tone;
  return <span className={`art-tile tone-${tone}`}>{post.category}</span>;
}

function Meta({ post }: { post: Post }) {
  return (
    <p className="meta news-meta">
      {post.category} · {post.date}
      {post.placeholder && <span className="status">placeholder</span>}
    </p>
  );
}
