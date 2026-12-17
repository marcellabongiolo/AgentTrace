import { describe, expect, it } from "vitest";
import { resolveTenantApiPath } from "../pages/api/tenant/[...path]";

describe("tenant API proxy path allowlist", () => {
  it("allows organization project listing and tenant trace reads", () => {
    expect(resolveTenantApiPath(["organizations", "org_123", "projects"])).toBe(
      "/api/v1/organizations/org_123/projects",
    );
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "traces"])).toBe(
      "/api/v1/organizations/org_123/projects/proj_456/traces",
    );
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "traces", "trace_789"])).toBe(
      "/api/v1/organizations/org_123/projects/proj_456/traces/trace_789",
    );
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "stats"])).toBe(
      "/api/v1/organizations/org_123/projects/proj_456/stats",
    );
  });

  it("rejects arbitrary paths, malformed identifiers and write endpoints", () => {
    expect(resolveTenantApiPath(["traces"])).toBeNull();
    expect(resolveTenantApiPath(["organizations", "org", "projects", "proj", "keys"])).toBe("/api/v1/organizations/org/projects/proj/keys");
    expect(resolveTenantApiPath(["organizations", "org", "projects", "proj", "keys", "key_123"])).toBe("/api/v1/organizations/org/projects/proj/keys/key_123");
    expect(resolveTenantApiPath(["organizations", "../admin", "projects"])).toBeNull();
    expect(resolveTenantApiPath(["organizations", "org", "projects", "proj", "traces", "bad/id"])).toBeNull();
    expect(resolveTenantApiPath(undefined)).toBeNull();
  });
});
