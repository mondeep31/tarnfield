import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  output: "standalone",
  // proxy.ts passes uploads to the API. Anything over the limit is cut short, so it sits above the API's own 25 MB.
  experimental: { proxyClientMaxBodySize: "30mb", proxyTimeout: 120_000 },
};
export default config;
