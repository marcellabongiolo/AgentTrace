# Failure diagnostics

AgentTrace analyzes application-recorded telemetry, not hidden model reasoning.
The diagnostic workflow is inspired by practical debugging: identify the first
observable divergent step, inspect tool and context evidence, compare with a
successful execution, and group recurring signatures.

## Reproduce locally

Follow the README's protected Docker setup and export the configured API key
in the demo terminal. Run:

```bash
python -m agenttrace.examples.monitoring_demo --export --runs 3
```

Sign in to the dashboard, refresh traces, select the failed execution and
click **Analyze recent traces**. The third run intentionally fails at
`prepare_summary`. Expect a status mismatch against a prior successful
execution, one recorded retry, one timeout, truncated-context and retrieval
mismatch findings, and a failure cluster. These are synthetic signals, not
measurements from a live LLM. Repeated demo runs can increase cluster counts.

## Instrumentation contract

Use `@tracer.trace_agent("research", task_id="research-v1")` with a stable,
non-sensitive task identifier shared by comparable executions. Do not reuse
the same identifier for materially different tasks. Use span events:

| Event | Attributes / convention |
| --- | --- |
| tool_call | outcome=error or timeout; output_valid=false; expects_nonempty=true with result_count=0 |
| context | truncated=true or required_context_present=false |
| retrieval | matches_expected_document=false |
| retry | One event per actual additional attempt |
| timeout | One event per timeout, unless already represented by tool_call outcome=timeout |

Flags must be provided by the application. Missing flags are not evidence of
success. Avoid secrets, prompts, personal data and raw document contents in
telemetry and identifiers. The demo hashes its fixture query for task identity;
hashing arbitrary sensitive input is not a privacy guarantee.

## Architecture and limitations

SDK -> ingestion API -> SQLite -> diagnostic report -> authenticated read-only
Next.js proxy -> dashboard.

- First divergence compares sequential top-level spans by name and status.
  Incomplete or overlapping sequences are not compatible.
- Comparison selects the latest compatible prior completed successful trace
  with the same agent name and task ID.
- Clustering groups completed failures by observable divergence signature,
  with separate no-baseline and no-observable-divergence categories.
- Tool and context findings use explicit event attributes; they are not
  semantic validation or proof of causality.
- Reliability counts recorded events and affected spans, not unique incidents.
- GET /api/v1/diagnostics accepts limit=1..200 (default 50). Baselines and
  clusters are limited to that recent sample. The dashboard uses the default
  and loads a snapshot on demand. It does not automatically refresh it.
- Reports omit raw event messages but include trace IDs, agent names, task
  IDs and step names. These fields may still be sensitive.
- The API uses its existing optional bearer-key protection; the dashboard
  proxy requires a valid session and permits GET only. Keep the API private
  and configure credentials as described in the security guide.
- The local MVP uses bounded in-memory analysis and individual SQLite reads.
  It is not a production-scale or transactionally consistent analytics engine.

## Verification

Python tests cover diagnostic functions, API authentication and limits, and
the synthetic demo pipeline. React tests cover on-demand loading and errors.
CI also checks lint, typecheck, builds and Docker images. These automated
checks do not substitute for manual browser testing or a production load test.
