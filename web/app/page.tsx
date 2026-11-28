import HomeBackground from "@/components/HomeBackground";

export default function Home() {
  return (
    <main>
      <div className="stage">
        <HomeBackground />
        {/* Inkblot look from the Onehart reference: warped edges, ink bleed, printed speckle. */}
        {/* Filter values are in pixels, so smaller type gets a gentler version. */}
        <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
          <InkFilter id="ink" warp={5} bleed={1.1} />
          <InkFilter id="ink-sm" warp={2.4} bleed={0.55} />
        </svg>

        <div className="centre">
          <h1 className="wordmark-xl">Finlab.</h1>
          <div className="centre-below">
            <p className="tagline">Macro, valuation &amp; portfolio</p>
          </div>
        </div>
      </div>
    </main>
  );
}

function InkFilter({ id, warp, bleed }: { id: string; warp: number; bleed: number }) {
  return (
    <filter id={id} x="-5%" y="-15%" width="110%" height="130%" colorInterpolationFilters="sRGB">
      {/* 1. warp the outline so edges wobble like ink on paper */}
      <feTurbulence type="fractalNoise" baseFrequency="0.06" numOctaves="2" seed="4" result="warp" />
      <feDisplacementMap in="SourceGraphic" in2="warp" scale={warp} xChannelSelector="R" yChannelSelector="G" result="rough" />
      {/* 2. blur, then cut hard: the edge spreads and clumps instead of staying smooth */}
      <feGaussianBlur in="rough" stdDeviation={bleed} result="soft" />
      <feComponentTransfer in="soft" result="bleed">
        <feFuncA type="table" tableValues="0 0 0.9 1 1" />
      </feComponentTransfer>
      {/* 3. knock out rare specks, like a print that didn't take ink everywhere */}
      <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="1" seed="9" result="grain" />
      <feColorMatrix in="grain" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -16 0 0 0 12.8" result="speckle" />
      <feComposite in="bleed" in2="speckle" operator="in" />
    </filter>
  );
}
