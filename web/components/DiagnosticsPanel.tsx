import React, { useState } from "react";

interface Finding { span_id: string; event_index: number; reason: string }
interface Report {
  sample_size: number;
  traces: {
    trace_id: string;
    tool_findings: Finding[];
    context_findings: Finding[];
    reliability: { retry_events: number; timeout_events: number; affected_spans: number };
    comparison: null | {
      baseline_id: string;
      duration_delta_seconds: number | null;
      divergence: null | { reason: string; index: number; observed_step: string | null; baseline_step: string | null };
    };
  }[];
  clusters: { agent: string; task_id: string | null; reason: string; step_index: number | null;
    observed_step: string | null; baseline_step: string | null; count: number }[];
}

export default function DiagnosticsPanel({ traceId }: { traceId?: string }) {
  const [report, setReport] = useState<Report | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function load() {
    setBusy(true);
    setError(false);
    setReport(null);
    try {
      const response = await fetch("/api/telemetry/diagnostics", { cache: "no-store" });
      if (!response.ok) throw new Error("Diagnostics unavailable");
      setReport(await response.json() as Report);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  const selected = report?.traces.find(item => item.trace_id === traceId);
  return (
    <section aria-label="Failure diagnostics" style={{ border: "1px solid #334155", borderRadius: 12, padding: 16, marginBottom: 20 }}>
      <h2>Failure diagnostics</h2>
      <button type="button" disabled={busy} onClick={() => void load()}>Analyze recent traces</button>
      {busy && <p role="status">Analyzing traces...</p>}
      {error && <p role="alert">Unable to load diagnostics. Please retry.</p>}
      {report && <>
        <p>Snapshot: {report.sample_size} recent traces. Baselines are limited to this sample.</p>
        <h3>Failure clusters</h3>
        {report.clusters.length === 0 ? <p>No completed failures in sample.</p> :
          <ul>{report.clusters.map((cluster, i) => <li key={i}>
            {cluster.agent} / {cluster.task_id ?? "Unknown task"}: {cluster.reason}
            {" — "}{cluster.observed_step ?? cluster.baseline_step ?? "Unknown step"} ({cluster.count})
          </li>)}</ul>}
        <h3>Selected trace diagnostics</h3>
        {!selected ? <p>Select a trace included in this snapshot.</p> : <>
          <p>Retries: {selected.reliability.retry_events} · Timeouts: {selected.reliability.timeout_events} · Affected spans: {selected.reliability.affected_spans}</p>
          <h4>Tool and context evidence</h4>
          {selected.tool_findings.length + selected.context_findings.length === 0 ?
            <p>No explicit diagnostic signals recorded.</p> :
            <ul>{[...selected.tool_findings, ...selected.context_findings].map((finding, i) =>
              <li key={i}>{finding.reason} — span {finding.span_id}, event {finding.event_index + 1}</li>)}</ul>}
          <h4>Trace comparison</h4>
          {selected.comparison ? <>
            <p>Baseline: {selected.comparison.baseline_id}</p>
            <p>{selected.comparison.divergence ? 
              `First observable divergence: ${selected.comparison.divergence.reason} at step ${selected.comparison.divergence.index + 1} (${selected.comparison.divergence.observed_step ?? "missing"} vs ${selected.comparison.divergence.baseline_step ?? "missing"})` :
              "No observable step divergence."}</p>
            <p>Duration delta: {selected.comparison.duration_delta_seconds ?? "Unavailable"} seconds</p>
          </> : <p>No applicable compatible baseline in sample.</p>}
        </>}
        <p>Observed evidence is not proof of root cause. Analyze again to refresh this snapshot.</p>
      </>}
    </section>
  );
}
