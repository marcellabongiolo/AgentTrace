# AgentTrace SaaS product roadmap

**Status:** planning document. AgentTrace is currently a local/self-hosted MVP; this roadmap does not imply that a hosted service, paid plans, or public customer onboarding are available.

## Product direction

AgentTrace should become a hosted observability service for teams building Python-based AI agents.

**Target customer:** small product and engineering teams shipping AI-agent workflows that need to understand what happened during an execution without collecting hidden model reasoning.

**Customer problem:** when an agent run fails, slows down, or becomes expensive, developers need a clear record of the application-provided trace, nested spans, tool-call events, metrics, errors, and diagnostic context.

**Product promise:** instrument an agent with the Python SDK, send structured telemetry to AgentTrace, and inspect executions and failures in one workspace.

The product records explicit application-provided telemetry. It should not collect hidden chain-of-thought. Prompt and completion capture are not part of the initial product promise.

Use the [customer discovery playbook](saas-customer-discovery.md) to run the first interviews and capture evidence before deciding on prices or feature scope.

## What the current repository provides

The following capabilities are represented in the current codebase and README:

- Python SDK for traces, nested spans, events, metrics, and errors.
- FastAPI ingestion and query service.
- SQLite persistence and a PostgreSQL storage implementation.
- Next.js dashboard for trace search, filtering, and inspection.
- Organization and project concepts, tenant-oriented trace storage, project ingestion keys, and organization invitations.
- Failure diagnostics and an optional provider-usage instrumentation preview.
- Docker-based local development and GitHub Actions checks.

These are a technical foundation, not evidence of a running hosted SaaS.

## What is still needed before selling a hosted service

| Area | Current position | Product milestone |
| --- | --- | --- |
| Hosted application | Local/self-hosted setup | Operated cloud environment with a documented release process |
| Data platform | SQLite and PostgreSQL implementations | Select and operate the managed production database and define data lifecycle expectations |
| Customer experience | Dashboard and organization/project workflows | Smooth first-project setup, SDK quickstart, useful empty states, and guided first trace |
| Plans and entitlements | No published plans or commercial limits | Define plan capabilities and measurable usage units |
| Billing | No subscription checkout or billing lifecycle | Select a billing provider and implement subscription, payment, invoice, cancellation, and plan-change journeys |
| Usage visibility | Trace and span telemetry exists | Customer-facing usage summary and clear plan consumption |
| Operations | Local Docker and CI | Production monitoring, backups, restore practice, incident process, and customer support |
| Launch readiness | Portfolio MVP | Independent review and an explicit go/no-go checklist before accepting customer data |

## Recommended phases

### Phase 1 — Validate the problem

Do not start by guessing prices or building a large feature set.

1. Interview 5–8 developers or small teams that have shipped Python AI-agent workflows.
2. Ask them to describe the last agent failure that was difficult to diagnose.
3. Show the existing local demo and ask which trace details would change their debugging workflow.
4. Recruit 3 design partners willing to test an early hosted pilot when it is ready.

**Exit criteria:** a repeated problem, a clearly defined first user, and at least three willing pilot teams.

### Phase 2 — Make the first hosted pilot dependable

Prepare one narrow hosted experience for invited design partners. Establish the operational model, data lifecycle, support process, and independent technical review before using real customer workloads.

Keep the pilot small enough that one founder can support it. Do not promise a service level or production guarantee until it can be measured and operated consistently.

**Exit criteria:** pilot teams can onboard, send their first trace, diagnose a real workflow, and receive timely support; the service can be backed up, restored, monitored, and maintained.

### Phase 3 — Package the product

Use pilot behavior and operating costs to define commercial plans. Candidate plan dimensions:

- Monthly trace volume or another usage unit that correlates with infrastructure cost.
- Number of projects and team members.
- Data retention period.
- Collaboration and diagnostic capabilities.
- Support expectations.

Potential packaging hypothesis:

| Plan | Intended customer | Positioning |
| --- | --- | --- |
| Developer | Individual builder | Learn and evaluate with a constrained allowance |
| Team | Small product team | Shared workspace, collaboration, and higher usage |
| Business | Larger or operationally critical team | Higher allowances, longer retention, and a defined support arrangement |

These are packaging hypotheses, not published offers. Prices, limits, retention periods, and feature entitlements must be validated against customer demand and measured operating costs before publication.

**Exit criteria:** customers understand the plans, usage is visible, subscription changes are handled predictably, and the business can estimate gross margin per customer.

### Phase 4 — Public launch

1. Publish a product site with accurate feature descriptions and a transparent status page.
2. Publish pricing, terms, privacy information, support expectations, and cancellation instructions.
3. Open self-service registration only after the launch-readiness review is complete.
4. Start with a limited launch cohort and expand based on reliability, retention, and support load.

## First-run experience

The core activation path should be:

1. Create a workspace.
2. Create a project for an environment such as development or production.
3. Copy a short Python SDK quickstart.
4. Send the first trace.
5. See the trace appear in the dashboard.
6. Inspect a span, event, metric, or failure.
7. Invite a teammate when collaboration is needed.

Measure the time from account creation to the first useful trace. This is the most important early activation metric.

## Metrics to learn from

Start with a small set of product and business measurements:

- **Activation:** percentage of new workspaces that receive a first trace.
- **Time to value:** time from account creation to first useful trace.
- **Engagement:** active workspaces inspecting traces each week.
- **Retention:** workspaces that continue sending and inspecting telemetry after the first week and first month.
- **Expansion:** projects, teammates, and usage growing within an account.
- **Unit economics:** infrastructure and support cost per active workspace and per usage unit.

Do not optimize vanity metrics such as raw sign-ups before teams reach the first-trace moment.

## Founder-friendly operating principles

- Ship one coherent customer journey before adding a broad feature catalog.
- Keep the initial target customer narrow: Python teams building AI-agent workflows.
- Prefer a small design-partner cohort over an unrestricted public launch.
- Avoid fixed usage limits and public prices until real pilot workloads and operating costs are understood.
- Keep the local/self-hosted path useful while the hosted service matures.
- State clearly which features are implemented, preview, planned, or unavailable.

## Immediate next actions

1. Confirm the first target customer and conduct discovery interviews.
2. Prepare a short demo script around a real debugging problem.
3. Recruit the first design partners.
4. Define the hosted pilot acceptance checklist and independent review gate.
5. Measure pilot usage and operating cost before finalizing plans or prices.

## Current release boundary

The repository remains a local/self-hosted portfolio MVP. The open email-verification work in PR #80 is not a release approval. Do not interpret this roadmap as permission to expose the current deployment publicly or accept production customer data.
