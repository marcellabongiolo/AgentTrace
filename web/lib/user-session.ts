import type { IncomingHttpHeaders } from "node:http";

export const USER_COOKIE = "agenttrace_user_session";
const SESSION_TTL_SECONDS = 8 * 60 * 60;
const DEFAULT_UPSTREAM = "http://api:8000";

export function userAuthConfiguration() {
  const origin = process.env.AGENTTRACE_DASHBOARD_ORIGIN ?? "http://localhost:3000";
  const apiBase = process.env.AGENTTRACE_INTERNAL_API_URL ?? DEFAULT_UPSTREAM;
  try {
    const originUrl = new URL(origin);
    const apiUrl = new URL(apiBase);
    const localOrigin = ["localhost", "127.0.0.1", "[::1]"].includes(originUrl.hostname);
    if (
      originUrl.origin !== origin ||
      originUrl.username ||
      originUrl.password ||
      !(originUrl.protocol === "https:" || (localOrigin && originUrl.protocol === "http:")) ||
      !["http:", "https:"].includes(apiUrl.protocol) ||
      apiUrl.username ||
      apiUrl.password ||
      apiUrl.pathname !== "/" ||
      apiUrl.search ||
      apiUrl.hash
    ) return null;
    return { origin, apiBase: apiUrl.toString(), secure: originUrl.protocol === "https:" };
  } catch {
    return null;
  }
}

export function userSessionCookie(token: string, clear = false): string {
  const config = userAuthConfiguration();
  const flags = [
    "HttpOnly",
    "SameSite=Lax",
    "Path=/",
    `Max-Age=${clear ? 0 : SESSION_TTL_SECONDS}`,
  ];
  if (config?.secure) flags.push("Secure");
  return `${USER_COOKIE}=${clear ? "" : token}; ${flags.join("; ")}`;
}

function authUrl(path: string): URL {
  const config = userAuthConfiguration();
  if (!config) throw new Error("User authentication is not configured");
  return new URL(path, config.apiBase.endsWith("/") ? config.apiBase : `${config.apiBase}/`);
}

export type AuthActionResult = {
  status: number;
  retryAfter: string | null;
};

async function postAuthAction(
  path: string,
  body: Record<string, string>,
): Promise<AuthActionResult> {
  try {
    const response = await fetch(authUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10000),
    });
    return {
      status: response.status,
      retryAfter: response.headers.get("Retry-After"),
    };
  } catch {
    return { status: 502, retryAfter: null };
  }
}

export async function requestEmailVerification(email: string): Promise<AuthActionResult> {
  if (typeof email !== "string" || email.trim().length < 3 || email.length > 320) {
    return { status: 400, retryAfter: null };
  }
  return postAuthAction("/api/v1/auth/signup", { email: email.trim() });
}

export async function verifyEmailAddress(
  token: string,
  password: string,
): Promise<AuthActionResult> {
  if (
    typeof token !== "string" ||
    !/^[A-Za-z0-9_-]{32,128}$/.test(token) ||
    typeof password !== "string" ||
    password.length < 12 ||
    password.length > 1024
  ) {
    return { status: 400, retryAfter: null };
  }
  return postAuthAction("/api/v1/auth/verify-email", { token, password });
}

export async function authenticateUser(email: string, password: string): Promise<string | null> {
  if (typeof email !== "string" || typeof password !== "string" ||
      email.length < 3 || email.length > 320 || password.length < 1 || password.length > 1024) {
    return null;
  }
  const response = await fetch(authUrl("/api/v1/auth/login"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) return null;
  const payload: unknown = await response.json();
  if (!payload || typeof payload !== "object" || !("session_token" in payload)) return null;
  const token = (payload as { session_token?: unknown }).session_token;
  return typeof token === "string" && /^[A-Za-z0-9_-]{43}$/.test(token) ? token : null;
}

export type UserSession = {
  user: { id: string; email: string; [key: string]: unknown };
  organizations: Array<{ id: string; name: string; slug: string; role: string }>;
};

export async function resolveUserSession(token: string | undefined): Promise<UserSession | null> {
  if (!token || !/^[A-Za-z0-9_-]{43}$/.test(token)) return null;
  try {
    const response = await fetch(authUrl("/api/v1/auth/me"), {
      method: "GET",
      headers: { "X-AgentTrace-Session": token },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return null;
    const payload: unknown = await response.json();
    if (!payload || typeof payload !== "object" || !("user" in payload) || !("organizations" in payload)) return null;
    const session = payload as UserSession;
    if (!session.user || typeof session.user.id !== "string" || typeof session.user.email !== "string" || !Array.isArray(session.organizations)) return null;
    return session;
  } catch {
    return null;
  }
}

export async function revokeUserSession(token: string | undefined): Promise<void> {
  if (!token || !/^[A-Za-z0-9_-]{43}$/.test(token)) return;
  try {
    await fetch(authUrl("/api/v1/auth/logout"), {
      method: "POST",
      headers: { "X-AgentTrace-Session": token },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
  } catch {
    // The browser cookie is still cleared by the caller; backend expiry remains the fallback.
  }
}

export function requestOriginMatches(headers: IncomingHttpHeaders): boolean {
  const config = userAuthConfiguration();
  return !!config && headers.origin === config.origin;
}
