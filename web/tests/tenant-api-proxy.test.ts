import { describe, expect, it } from "vitest";
import { resolveTenantApiPath } from "../pages/api/tenant/[...path]";

describe("tenant API proxy path allowlist", () => {
  it("allows organization bootstrap, project creation, reads and invitations", () => {
    expect(resolveTenantApiPath(["organizations"])).toBe("/api/v1/organizations");
    expect(resolveTenantApiPath(["organizations", "org_123", "projects"])).toBe("/api/v1/organizations/org_123/projects");
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "traces"])).toBe("/api/v1/organizations/org_123/projects/proj_456/traces");
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "traces", "trace_789"])).toBe("/api/v1/organizations/org_123/projects/proj_456/traces/trace_789");
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "stats"])).toBe("/api/v1/organizations/org_123/projects/proj_456/stats");
    expect(resolveTenantApiPath(["organizations", "org_123", "projects", "proj_456", "keys"])).toBe("/api/v1/organizations/org_123/projects/proj_456/keys");
    expect(resolveTenantApiPath(["organizations", "org_123", "invitations"])).toBe("/api/v1/organizations/org_123/invitations");
    expect(resolveTenantApiPath(["organizations", "org_123", "invitations", "invite_123"])).toBe("/api/v1/organizations/org_123/invitations/invite_123");
    expect(resolveTenantApiPath(["invitations", "accept"])).toBe("/api/v1/invitations/accept");
  });

  it("rejects arbitrary paths and malformed identifiers", () => {
    expect(resolveTenantApiPath(["traces"])).toBeNull();
    expect(resolveTenantApiPath(["organizations", "../admin", "projects"])).toBeNull();
    expect(resolveTenantApiPath(["organizations", "org", "projects", "proj", "traces", "bad/id"])).toBeNull();
    expect(resolveTenantApiPath(["organizations", "org", "invitations", "bad/id"])).toBeNull();
    expect(resolveTenantApiPath(undefined)).toBeNull();
  });
});
