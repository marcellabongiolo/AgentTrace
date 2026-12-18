import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  USER_COOKIE,
  authenticateUser,
  requestEmailVerification,
  verifyEmailAddress,
  requestOriginMatches,
  resolveUserSession,
  revokeUserSession,
  userAuthConfiguration,
  userSessionCookie,
} from "./user-session";

const token = "A".repeat(43);

beforeEach(() => {
  vi.stubEnv("AGENTTRACE_DASHBOARD_ORIGIN", "https://dashboard.example.test");
  vi.stubEnv("AGENTTRACE_INTERNAL_API_URL", "http://api:8000");
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("persistent dashboard user sessions", () => {
  it("validates the server-side origin and internal API configuration", () => {
    expect(userAuthConfiguration()).toEqual({
      origin: "https://dashboard.example.test",
      apiBase: "http://api:8000/",
      secure: true,
    });
    expect(requestOriginMatches({ origin: "https://dashboard.example.test" })).toBe(true);
    expect(requestOriginMatches({ origin: "https://attacker.example" })).toBe(false);
    vi.stubEnv("AGENTTRACE_INTERNAL_API_URL", "http://api:8000/untrusted-prefix");
    expect(userAuthConfiguration()).toBeNull();
  });

  it("sets an HttpOnly, SameSite cookie with Secure on HTTPS", () => {
    const value = userSessionCookie(token);
    expect(value).toContain(`${USER_COOKIE}=${token}`);
    expect(value).toContain("HttpOnly");
    expect(value).toContain("SameSite=Lax");
    expect(value).toContain("Secure");
    expect(value).toContain("Max-Age=28800");
    expect(userSessionCookie("", true)).toContain("Max-Age=0");
  });

  it("exchanges credentials server-side and returns only the opaque session token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ session_token: token, user: { id: "u1", email: "owner@example.test" } }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    await expect(authenticateUser("owner@example.test", "a-strong-password")).resolves.toBe(token);
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, options] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(String(url)).toBe("http://api:8000/api/v1/auth/login");
    expect(options.method).toBe("POST");
    expect(options.cache).toBe("no-store");
    expect(JSON.parse(String(options.body))).toEqual({
      email: "owner@example.test",
      password: "a-strong-password",
    });
    expect(await authenticateUser("x", "p")).toBeNull();
  });

  it("requests signup without receiving or exposing a verification token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ message: "If this address can be registered, a verification link will be sent." }),
      { status: 202, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    await expect(requestEmailVerification("new@example.test")).resolves.toEqual({
      status: 202,
      retryAfter: null,
    });
    const [url, options] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(String(url)).toBe("http://api:8000/api/v1/auth/signup");
    expect(options.method).toBe("POST");
    expect(options.cache).toBe("no-store");
    expect(JSON.parse(String(options.body))).toEqual({ email: "new@example.test" });
  });

  it("submits the email token and chosen password server-side", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ verified: true }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    await expect(verifyEmailAddress(token, "a-strong-password")).resolves.toEqual({
      status: 200,
      retryAfter: null,
    });
    const [url, options] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(String(url)).toBe("http://api:8000/api/v1/auth/verify-email");
    expect(JSON.parse(String(options.body))).toEqual({
      token,
      password: "a-strong-password",
    });
    await expect(verifyEmailAddress("invalid", "weak")).resolves.toEqual({
      status: 400,
      retryAfter: null,
    });
  });

  it("resolves organization memberships without exposing the token to the browser", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      JSON.stringify({
        user: { id: "u1", email: "owner@example.test" },
        organizations: [{ id: "o1", name: "Acme", slug: "acme", role: "owner" }],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    const session = await resolveUserSession(token);
    expect(session?.user.email).toBe("owner@example.test");
    expect(session?.organizations[0].role).toBe("owner");
    const [, options] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(new Headers(options.headers).get("X-AgentTrace-Session")).toBe(token);
    expect(options.cache).toBe("no-store");
    expect(await resolveUserSession("invalid")).toBeNull();
  });

  it("revokes the backend session server-side", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await revokeUserSession(token);
    expect(fetchMock).toHaveBeenCalledOnce();
    const [, options] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(options.method).toBe("POST");
    expect(new Headers(options.headers).get("X-AgentTrace-Session")).toBe(token);
  });
});
