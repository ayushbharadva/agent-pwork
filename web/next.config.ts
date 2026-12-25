import type { NextConfig } from "next";

// The browser only talks to this web app. Everything under /api is passed on to our Python API.
const API = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  rewrites: async () => [{ source: "/api/:path*", destination: `${API}/:path*` }],
  experimental: { proxyTimeout: 180_000 }, // reading a long paper can take more than the usual 30 seconds
};

export default config;
