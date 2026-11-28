import type { NextConfig } from "next";

/**
 * Sent with every page. The app is never framed (clickjacking), never needs a
 * camera, a microphone or a location, and is only served over HTTPS outside a
 * laptop, where a browser ignores HSTS on plain http anyway.
 *
 * ponytail: no Content-Security-Policy. Next's inline scripts need a nonce per
 * request to keep one strict; add it when a page renders anything a customer
 * wrote as HTML, which today none does (React escapes it).
 */
export const SECURITY_HEADERS = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  // Next's development badge sits in a corner of the screen, and the corners
  // are taken: the account button, and both ends of the phone's navigation
  // bar. Compile and runtime errors are still shown without it.
  devIndicators: false,
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }];
  },
};

export default nextConfig;
