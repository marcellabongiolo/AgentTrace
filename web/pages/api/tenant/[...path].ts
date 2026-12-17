import type { NextApiRequest, NextApiResponse } from "next";
import { resolveUserSession, USER_COOKIE, userAuthConfiguration, requestOriginMatches } from "../../../lib/user-session";

export function resolveTenantApiPath(parts: string[] | string | undefined): string | null {
  if (!Array.isArray(parts) || parts.length < 1) return null;
  const id = /^[A-Za-z0-9_-]{1,128}$/;
  if (parts.length === 2 && parts[0] === "invitations" && parts[1] === "accept") return "/api/v1/invitations/accept";
  if (parts[0] !== "organizations") return null;
  if (parts.length === 1) return "/api/v1/organizations";
  const [_, organizationId, ...tail] = parts;
  if (!id.test(organizationId)) return null;
  if (tail.length === 1 && tail[0] === "projects") return `/api/v1/organizations/${organizationId}/projects`;
  if (tail.length === 3 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "traces") return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/traces`;
  if (tail.length === 4 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "traces" && id.test(tail[3])) return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/traces/${tail[3]}`;
  if (tail.length === 3 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "stats") return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/stats`;
  if (tail.length === 3 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "keys") return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/keys`;
  if (tail.length === 4 && tail[0] === "projects" && id.test(tail[1]) && tail[2] === "keys" && id.test(tail[3])) return `/api/v1/organizations/${organizationId}/projects/${tail[1]}/keys/${tail[3]}`;
  if (tail.length === 1 && tail[0] === "invitations") return `/api/v1/organizations/${organizationId}/invitations`;
  if (tail.length === 2 && tail[0] === "invitations" && id.test(tail[1])) return `/api/v1/organizations/${organizationId}/invitations/${tail[1]}`;
  return null;
}

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  res.setHeader("Cache-Control", "no-store");
  const allowedMethods = ["GET", "POST", "DELETE"];
  if (!allowedMethods.includes(req.method ?? "")) {
    res.setHeader("Allow", "GET, POST, DELETE");
    return res.status(405).json({ error: "Method not allowed" });
  }
  const path = resolveTenantApiPath(req.query.path);
  if (!path) return res.status(404).json({ error: "Not found" });
  const isOrganizationCollection = path === "/api/v1/organizations";
  const isProjectCollection = /\/projects$/.test(path);
  const isKeyCollection = path.endsWith("/keys");
  const isKeyItem = /\/keys\/[A-Za-z0-9_-]{1,128}$/.test(path);
  const isInvitationCollection = /\/invitations$/.test(path);
  const isInvitationItem = /\/invitations\/[A-Za-z0-9_-]{1,128}$/.test(path);
  const isAcceptInvitation = path === "/api/v1/invitations/accept";
  if (
    (req.method === "POST" && !isOrganizationCollection && !isProjectCollection && !isKeyCollection && !isInvitationCollection && !isAcceptInvitation) ||
    (req.method === "DELETE" && !isKeyItem && !isInvitationItem) ||
    (req.method === "GET" && (isOrganizationCollection || isKeyItem || isInvitationCollection || isInvitationItem || isAcceptInvitation))
  ) return res.status(405).json({ error: "Method not allowed" });
  if (req.method !== "GET" && !requestOriginMatches(req.headers)) return res.status(403).json({ error: "Invalid request origin" });
  const token = req.cookies?.[USER_COOKIE];
  const session = await resolveUserSession(token);
  if (!session || !token) return res.status(401).json({ error: "Sign in required" });
  const config = userAuthConfiguration();
  if (!config) return res.status(503).json({ error: "Tenant API unavailable" });
  const query = new URLSearchParams();
  if (typeof req.query.limit === "string" && /^[1-9]\d{0,2}$/.test(req.query.limit)) query.set("limit", req.query.limit);
  if (typeof req.query.status === "string" && ["ok", "error", "running", "success"].includes(req.query.status)) query.set("status", req.query.status);
  const url = new URL(path, config.apiBase);
  url.search = query.toString();
  try {
    const headers: Record<string, string> = { "X-AgentTrace-Session": token };
    const init: RequestInit = { method: req.method, headers, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000) };
    if (req.method === "POST") { headers["Content-Type"] = "application/json"; init.body = JSON.stringify(req.body ?? {}); }
    const upstream = await fetch(url, init);
    const body = await upstream.json().catch(() => ({ error: "Invalid upstream response" }));
    if (!upstream.ok) {
      const status = [401, 403, 404, 409, 422].includes(upstream.status) ? upstream.status : 502;
      return res.status(status).json({ error: body?.detail ?? "Tenant API request failed" });
    }
    return res.status(upstream.status).json(body);
  } catch { return res.status(502).json({ error: "Unable to reach tenant API" }); }
}
