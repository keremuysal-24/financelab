import type { NextConfig } from "next";

// The Python API (FastAPI) runs separately; proxying /api keeps it one site for the browser (no CORS).
const API_URL = process.env.FINANCELAB_API_URL ?? "http://localhost:8010";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
