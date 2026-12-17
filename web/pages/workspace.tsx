import type { GetServerSideProps } from "next";
import React, { useEffect, useState } from "react";
import { resolveUserSession, USER_COOKIE, userSessionCookie, type UserSession } from "../lib/user-session";
import type { TraceDetail, TraceStats, TraceSummary } from "../lib/api";

type Project = { id: string; name: string; slug: string; environment: string };
type Props = { session: UserSession };
const emptyStats: TraceStats = { trace_count: 0, error_count: 0, error_rate: 0, avg_duration: 0, span_count: 0 };

export const getServerSideProps: GetServerSideProps<Props> = async ({ req, res }) => {
  res.setHeader("Cache-Control", "no-store");
  const session = await resolveUserSession(req.cookies[USER_COOKIE]);
  if (!session) {
    res.setHeader("Set-Cookie", userSessionCookie("", true));
    return { redirect: { destination: "/login", permanent: false } };
  }
  return { props: { session } };
};

export default function WorkspacePage({ session }: Props) {
  const [organizationId, setOrganizationId] = useState(session.organizations[0]?.id ?? "");
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [stats, setStats] = useState<TraceStats>(emptyStats);
  const [selected, setSelected] = useState<TraceDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setProjects([]); setProjectId(""); setTraces([]); setSelected(null); setStats(emptyStats);
    if (!organizationId) return () => { active = false; };
    void fetch(`/api/tenant/organizations/${encodeURIComponent(organizationId)}/projects`, { cache: "no-store" })
      .then(async response => { if (!response.ok) throw new Error(`Project request failed (${response.status})`); return response.json() as Promise<Project[]>; })
      .then(items => { if (active) { setProjects(items); setProjectId(items[0]?.id ?? ""); } })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : "Unable to load projects"); });
    return () => { active = false; };
  }, [organizationId]);

  useEffect(() => {
    let active = true;
    setTraces([]); setSelected(null); setStats(emptyStats);
    if (!organizationId || !projectId) return () => { active = false; };
    setLoading(true); setError("");
    const root = `/api/tenant/organizations/${encodeURIComponent(organizationId)}/projects/${encodeURIComponent(projectId)}`;
    void Promise.all([
      fetch(`${root}/traces`, { cache: "no-store" }).then(async r => { if (!r.ok) throw new Error(`Trace request failed (${r.status})`); return r.json() as Promise<TraceSummary[]>; }),
      fetch(`${root}/stats`, { cache: "no-store" }).then(async r => { if (!r.ok) throw new Error(`Stats request failed (${r.status})`); return r.json() as Promise<TraceStats>; }),
    ]).then(([items, summary]) => { if (active) { setTraces(items); setStats(summary); } })
      .catch(err => { if (active) setError(err instanceof Error ? err.message : "Unable to load telemetry"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [organizationId, projectId]);

  const loadDetail = async (traceId: string) => {
    const root = `/api/tenant/organizations/${encodeURIComponent(organizationId)}/projects/${encodeURIComponent(projectId)}/traces/${encodeURIComponent(traceId)}`;
    try {
      const response = await fetch(root, { cache: "no-store" });
      if (!response.ok) throw new Error(`Trace detail request failed (${response.status})`);
      setSelected(await response.json() as TraceDetail);
    } catch (err) { setError(err instanceof Error ? err.message : "Unable to load trace detail"); }
  };

  const fieldStyle = { background: "#111827", border: "1px solid #334155", color: "#f8fafc", borderRadius: 8, padding: 10 };
  return <main style={{ minHeight: "100vh", background: "#070b14", color: "#f8fafc", fontFamily: "system-ui", padding: 28 }}>
    <div style={{ maxWidth: 1100, margin: "0 auto" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div><h1>TracePilot workspace</h1><p>Signed in as {session.user.email}</p></div>
        <nav style={{ display: "flex", gap: 14, alignItems: "center" }}><a href="/onboarding" style={{ color: "#93c5fd" }}>Create workspace</a><a href="/keys" style={{ color: "#93c5fd" }}>Project keys</a><button onClick={async () => { const r = await fetch("/api/user-logout", { method: "POST" }); if (r.ok) window.location.assign("/login"); }}>Sign out</button></nav>
      </header>
      <section aria-label="Project selection" style={{ display: "flex", gap: 12, flexWrap: "wrap", margin: "24px 0" }}>
        <label>Organization<br/><select aria-label="Organization" style={fieldStyle} value={organizationId} onChange={e => setOrganizationId(e.target.value)}>
          {session.organizations.map(org => <option key={org.id} value={org.id}>{org.name} · {org.role}</option>)}
        </select></label>
        <label>Project<br/><select aria-label="Project" style={fieldStyle} value={projectId} onChange={e => setProjectId(e.target.value)} disabled={!projects.length}>
          {projects.map(project => <option key={project.id} value={project.id}>{project.name} · {project.environment}</option>)}
        </select></label>
      </section>
      {error && <p role="alert" style={{ color: "#fca5a5" }}>{error}</p>}
      {!session.organizations.length ? <p role="status">Your account has no active organization membership yet.</p> :
        !projects.length && !error ? <p role="status">No active projects in this organization.</p> :
        <><section aria-label="Project statistics" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(140px,1fr))", gap: 12 }}>
          {[["Traces", stats.trace_count], ["Errors", stats.error_count], ["Spans", stats.span_count], ["Error rate", `${(stats.error_rate * 100).toFixed(1)}%`], ["Average duration", `${(stats.avg_duration * 1000).toFixed(1)} ms`]].map(([label, value]) => <div key={label} style={{ background: "#111827", border: "1px solid #273244", borderRadius: 10, padding: 16 }}><div style={{ color: "#94a3b8" }}>{label}</div><strong style={{ fontSize: 24 }}>{value}</strong></div>)}
        </section>
        <section style={{ marginTop: 24 }}><h2>Recent traces</h2>{loading ? <p role="status">Loading telemetry…</p> : traces.length === 0 ? <p>No traces in this project yet.</p> :
          <div style={{ display: "grid", gridTemplateColumns: "minmax(240px, 0.8fr) minmax(0,2fr)", gap: 20 }}>
            <div>{traces.map(trace => <button key={trace.trace_id} onClick={() => void loadDetail(trace.trace_id)} style={{ ...fieldStyle, display: "block", width: "100%", textAlign: "left", marginBottom: 8 }}>
              <strong>{trace.name}</strong><br/><small>{trace.status} · {trace.span_count} spans · {trace.trace_id}</small>
            </button>)}</div>
            <div>{selected ? <><h3>{selected.name}</h3><code>{selected.trace_id}</code><p>Status: {selected.status}</p>{selected.error && <p>{selected.error}</p>}<pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", background: "#111827", padding: 14, borderRadius: 8 }}>{JSON.stringify(selected.spans, null, 2)}</pre></> : <p>Select a trace to inspect its spans.</p>}</div>
          </div>}</section></>}
    </div>
  </main>;
}
