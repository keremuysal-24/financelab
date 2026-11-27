"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

// WebGL only exists in the browser, so the gradient is never rendered on the server.
const Gradient = dynamic(() => import("./ShaderBackground"), { ssr: false });

export default function HomeBackground() {
  // Compiling the shader blocks the main thread for a moment, so start it only once the page has painted.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if ("requestIdleCallback" in window) {
      const id = window.requestIdleCallback(() => setReady(true), { timeout: 1500 });
      return () => window.cancelIdleCallback(id);
    }
    const id = setTimeout(() => setReady(true), 300); // Safari has no requestIdleCallback
    return () => clearTimeout(id);
  }, []);

  return (
    <div className="stage-bg" aria-hidden="true">
      {ready && <Gradient />}
    </div>
  );
}
