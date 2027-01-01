/** @type {import('next').NextConfig} */
// Browser-facing API base (NEXT_PUBLIC_API_URL): empty means same-origin
// relative "/api/v1" — browser never sees localhost:8000 or backend:8000.
// Rewrite destination (NEXT_PUBLIC_API_URL_INTERNAL): server-side only,
// used by the Next.js proxy to resolve Docker service DNS.
function normalizeApiUrl(raw, fallback) {
  const value = (raw || fallback || "")
    .trim()
    .replace(/\/api\/v1\/?$/, "")
    .replace(/\/$/, "");
  if (!value) return value;
  return /^https?:\/\//i.test(value) ? value : `http://${value}`;
}
const apiBase = normalizeApiUrl(process.env.NEXT_PUBLIC_API_URL, "");
const apiInternalUrl = normalizeApiUrl(
  process.env.NEXT_PUBLIC_API_URL_INTERNAL,
  "http://backend:8000"
);

const nextConfig = {
  // Standalone output: the production image ships a minimal server.js
  // instead of the full node_modules — materially lower RAM and faster
  // cold start on Render's 512MB free frontend service.
  output: "standalone",
  experimental: {
    instrumentationHook: true,  // Batch 79: self-ping keep-alive (see src/instrumentation.ts)
  },
  reactStrictMode: true,
  eslint: {
    ignoreDuringBuilds: true,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiInternalUrl}/api/:path*`,
      },
      {
        source: "/ws/:path*",
        destination: `${apiInternalUrl}/ws/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
