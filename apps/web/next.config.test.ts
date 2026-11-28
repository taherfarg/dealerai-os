import { describe, expect, it } from "vitest";
import nextConfig from "./next.config";

describe("security headers", () => {
  it("go with every page", async () => {
    const rules = await nextConfig.headers!();
    expect(rules).toHaveLength(1);
    expect(rules[0].source).toBe("/:path*");
    const sent = Object.fromEntries(rules[0].headers.map((h) => [h.key, h.value]));
    expect(sent["X-Frame-Options"]).toBe("DENY");
    expect(sent["X-Content-Type-Options"]).toBe("nosniff");
    expect(sent["Strict-Transport-Security"]).toMatch(/^max-age=\d{8,}/);
  });
});
