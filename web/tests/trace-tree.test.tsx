// @vitest-environment jsdom
import React from "react";
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import TraceTree from "../components/TraceTree";
import { SpanData } from "../lib/api";

function makeSpan(span_id: string, parent_id: string | null, name: string): SpanData {
  return {
    span_id,
    trace_id: "trace-1",
    parent_id,
    name,
    start_time: 1,
    end_time: 2,
    duration: 1,
    status: "ok",
    error: null,
    events: [],
    metrics: {},
  };
}

afterEach(() => cleanup());

describe("TraceTree", () => {
  it("renders normal parent and child spans", () => {
    render(
      <TraceTree
        spans={[
          makeSpan("root", null, "agent.run"),
          makeSpan("child", "root", "search_documents"),
        ]}
      />,
    );

    expect(screen.getByRole("button", { name: /agent\.run/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /search_documents/ })).toBeTruthy();
  });

  it("keeps spans visible when their parent is not included in the trace", () => {
    render(<TraceTree spans={[makeSpan("orphan", "missing-parent", "orphaned operation")]} />);

    const unlinked = screen.getByRole("region", { name: "Unlinked spans" });
    expect(unlinked).toBeTruthy();
    expect(screen.getByRole("button", { name: /orphaned operation/ })).toBeTruthy();
  });

  it("renders disconnected cyclic spans once without recursing indefinitely", () => {
    render(
      <TraceTree
        spans={[
          makeSpan("cycle-a", "cycle-b", "cycle A"),
          makeSpan("cycle-b", "cycle-a", "cycle B"),
        ]}
      />,
    );

    expect(screen.getAllByRole("button", { name: /cycle A/ })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: /cycle B/ })).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Unlinked spans" })).toBeTruthy();
  });
});
