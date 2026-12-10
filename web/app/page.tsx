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
              {/* one line over "Fin": a shark fin that doubles as a roof */}
              <span className="wordmark-surf">
                <svg className="wordmark-fin" viewBox="0 0 130 54" aria-hidden="true">
                  <path d="M0 45 C46 45 62 10 112 8 C96 19 95 34 104 45 H130" />
                </svg>
                Fin
              </span>
              lab.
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

