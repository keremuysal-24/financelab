import Link from "next/link";
import BoxTicker from "@/components/BoxTicker";

export default function Home() {
  return (
    <main>
      <div className="stage">
        {/* the site top bar is hidden on home, so Notes and Blog live here */}
        <nav className="home-links" aria-label="More">
          <Link href="/notes">IBEB</Link>
          <Link href="/blog">Blog</Link>
        </nav>
        <div className="home">
          <header className="hero">
            <h1 className="wordmark">
              Finlab
              {/* the shark fin stands in for the full stop */}
              <img className="wordmark-fin" src="/fin.png" alt="" />
            </h1>
            {/* about text: replace with your own words about finlab */}
            <p className="hero-about">
              A research terminal designed for analyzing real companies and markets with transparent, traceable data.
            </p>
          </header>
          <BoxTicker />
        </div>
      </div>
    </main>
  );
}

