// @vitest-environment jsdom
import React from "react";
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import DiagnosticsPanel from "../components/DiagnosticsPanel";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("loads diagnostic evidence on demand", async () => {
  const fetcher = vi.fn().mockResolvedValue({ ok: true, json: async () => ({
    sample_size: 1, clusters: [], traces: [{
      trace_id: "a", tool_findings: [{ span_id: "s", event_index: 0, reason: "tool_timeout" }],
      context_findings: [], reliability: { retry_events: 1, timeout_events: 1, affected_spans: 1 },
      comparison: null,
    }],
  }) });
  vi.stubGlobal("fetch", fetcher);
  render(<DiagnosticsPanel traceId="a" />);
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Analyze recent traces" }));
  expect(await screen.findByText(/tool_timeout/)).toBeTruthy();
  expect(screen.getByText(/Retries: 1/)).toBeTruthy();
});

it("shows an accessible error on request failure", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
  render(<DiagnosticsPanel />);
  fireEvent.click(screen.getByRole("button", { name: "Analyze recent traces" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Unable to load");
});
