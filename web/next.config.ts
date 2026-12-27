import type { NextConfig } from "next";

// The browser only talks to this web app. Everything under /api is passed on to our Python API.
const API = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: "standalone", // a small folder with everything it needs to run, for the container
  rewrites: async () => [{ source: "/api/:path*", destination: `${API}/:path*` }],
};

export default config;
