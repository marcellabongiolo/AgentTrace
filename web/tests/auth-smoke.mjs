import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { once } from "node:events";

const origin = "http://127.0.0.1:3100";
const password = "ci-only-dashboard-password";
const userToken = "A".repeat(43);
let reads = 0;
let userSessionActive = false;
const upstream = createServer((req, res) => {
  const send = (status, payload) => {
    res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
    res.end(JSON.stringify(payload));
  };
  if (req.url === "/api/v1/auth/login" && req.method === "POST") {
    let body = "";
    req.on("data", chunk => { body += chunk; });
    req.on("end", () => {
      assert.deepEqual(JSON.parse(body), { email: "owner@example.test", password: "ci-only-user-password" });
      userSessionActive = true;
      send(200, { user: { id: "user-1", email: "owner@example.test" }, session_token: userToken });
    });
    return;
  }
  if (req.url === "/api/v1/auth/me" && req.method === "GET") {
    assert.equal(req.headers["x-agenttrace-session"], userToken);
    if (!userSessionActive) return send(401, { detail: "Invalid session" });
    return send(200, {
      user: { id: "user-1", email: "owner@example.test" },
      organizations: [{ id: "org-1", name: "Acme", slug: "acme", role: "owner" }],
    });
  }
  if (req.url === "/api/v1/auth/logout" && req.method === "POST") {
    assert.equal(req.headers["x-agenttrace-session"], userToken);
    userSessionActive = false;
    return send(200, { ok: true });
  }
  assert.equal(req.headers.authorization, "Bearer ci-only-api-key");
  reads++;
  return send(200, { traces: [] });
});
upstream.listen(0, "127.0.0.1");
await once(upstream, "listening");
const child = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3100"], {
  stdio: "inherit",
  env: {
    ...process.env,
    AGENTTRACE_DASHBOARD_PASSWORD: password,
    AGENTTRACE_SESSION_SECRET: "ci-only-session-secret-at-least-32-characters",
    AGENTTRACE_DASHBOARD_ORIGIN: origin,
    AGENTTRACE_API_KEY: "ci-only-api-key",
    AGENTTRACE_INTERNAL_API_URL: `http://127.0.0.1:${upstream.address().port}`,
  },
});
const call = (path, options = {}) => fetch(origin + path, { redirect: "manual", ...options });
const post = (path, body, extra = {}) => call(path, { method: "POST", headers: { Origin: origin, "Content-Type": "application/json", ...extra }, body: JSON.stringify(body) });
try {
  let ready = false;
  for (let i = 0; i < 100; i++) {
    if (child.exitCode !== null) throw new Error("Dashboard exited before startup");
    try { if ((await call("/login")).status === 200) { ready = true; break; } } catch {}
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  assert.ok(ready, "Production dashboard starts");

  // Persistent user login lives in a server-side HttpOnly cookie.
  assert.equal((await post("/api/user-login", { email: "owner@example.test", password: "ci-only-user-password" }, { Origin: "https://attacker.example" })).status, 403);
  const userLogin = await post("/api/user-login", { email: "owner@example.test", password: "ci-only-user-password" });
  assert.equal(userLogin.status, 200);
  const userCookie = userLogin.headers.get("set-cookie");
  assert.match(userCookie, /agenttrace_user_session=/);
  assert.match(userCookie, /HttpOnly/);
  assert.match(userCookie, /SameSite=Lax/);
  const userSession = userCookie.split(";")[0];
  const userHeaders = { Cookie: userSession };
  const account = await call("/account", { headers: userHeaders });
  assert.equal(account.status, 200);
  const accountHtml = await account.text();
  assert.match(accountHtml, /owner@example.test/);
  assert.match(accountHtml, /Acme/);
  assert.doesNotMatch(accountHtml, new RegExp(userToken));
  assert.equal((await post("/api/user-logout", {}, { ...userHeaders, Origin: "https://attacker.example" })).status, 403);
  assert.equal((await post("/api/user-logout", {}, userHeaders)).status, 200);
  assert.equal((await call("/account", { headers: userHeaders })).headers.get("location"), "/login");

  // The legacy shared-password dashboard remains compatible during migration.
  assert.equal((await call("/")).headers.get("location"), "/login");
  assert.equal((await call("/api/telemetry/traces")).status, 401);
  assert.equal(reads, 0);
  assert.equal((await post("/api/login", { password }, { Origin: "https://other.example" })).status, 403);
  assert.equal((await post("/api/login", { password: "wrong" })).status, 401);
  const login = await post("/api/login", { password });
  assert.equal(login.status, 200);
  const cookie = login.headers.get("set-cookie");
  assert.match(cookie, /HttpOnly/);
  assert.match(cookie, /SameSite=Lax/);
  const session = cookie.split(";")[0];
  const headers = { Cookie: session };
  assert.equal((await call("/", { headers })).status, 200, "SSR shares the legacy login session");
  const data = await call("/api/telemetry/traces", { headers });
  assert.equal(data.status, 200, "Legacy telemetry route shares the login session");
  assert.deepEqual(await data.json(), { traces: [] });
  assert.equal(reads, 1);
  assert.equal((await post("/api/logout", {}, { ...headers, Origin: "https://other.example" })).status, 403);
  assert.equal((await call("/api/telemetry/traces", { headers })).status, 200);
  assert.equal((await post("/api/logout", {}, headers)).status, 200);
  assert.equal((await call("/api/telemetry/traces", { headers })).status, 401, "Captured legacy session cannot be replayed after logout");
  assert.equal((await call("/", { headers })).headers.get("location"), "/login");
  console.log("Production HTTP user and legacy authentication smoke checks passed");
} finally {
  child.kill("SIGTERM");
  upstream.close();
}
