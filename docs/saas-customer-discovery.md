# AgentTrace customer discovery playbook

Use this guide before committing to public pricing, hosted infrastructure, or a larger feature set. The goal is to learn whether a specific group of developers has a frequent, expensive problem that AgentTrace can solve.

## Who to interview first

Start with 5–8 people who have personally built or maintained Python-based AI-agent workflows in the last six months. Prefer people who have shipped something used by colleagues or customers over people who have only experimented with notebooks.

Aim for a mix of:
- Independent developers building agent-powered products.
- Engineers on small product teams.
- Technical founders responsible for an AI feature in production.

Do not treat friends saying the idea is interesting as demand evidence. Look for recent examples, existing workarounds, and willingness to spend time testing a solution.

## 20-minute interview structure

### 1. Context — 3 minutes

1. What AI-agent workflow have you built or maintained most recently?
2. Who uses it, and how important is it to the product or team?
3. What does a normal execution look like?

### 2. Recent debugging experience — 7 minutes

4. Tell me about the most recent time an agent run failed or behaved unexpectedly.
5. How did you work out what happened?
6. Which information was missing or difficult to find?
7. How often does this kind of investigation happen?
8. What does it cost in engineering time, customer impact, or cloud/provider spend?

Ask for a concrete recent example. Avoid suggesting that tracing, dashboards, or AgentTrace are necessarily the answer.

### 3. Current workflow and alternatives — 5 minutes

9. What tools, logs, dashboards, or scripts do you use today?
10. What works well about that setup?
11. What still requires manual work?
12. Have you tried another observability product? What made you keep or stop using it?

### 4. Concept test — 3 minutes

Only after understanding the current problem, briefly show the local AgentTrace demo.

Explain the current product accurately: a Python SDK records explicit application-provided traces, nested spans, events, metrics, and errors; the dashboard helps inspect those records. The demo is local/self-hosted today, not a hosted service available for purchase.

Ask:
13. Which part, if any, would fit into your current workflow?
14. What would prevent you from trying it?
15. What would you need to see before trusting it with a real development workload?

### 5. Pilot commitment — 2 minutes

16. Would you be willing to schedule a follow-up to test a hosted pilot when one is ready?
17. What specific workflow would you use as the test?
18. Who else would need to approve trying it?

A concrete next step is stronger evidence than a positive opinion. Record a proposed date or an introduction only when the participant offers one.

## Evidence sheet

Complete one copy per interview.

| Field | Notes |
| --- | --- |
| Role / team type | |
| Agent workflow | |
| Recent failure or investigation | |
| Frequency | |
| Time or business impact | |
| Current tools / workaround | |
| Missing capability | |
| Reaction to the demo | |
| Main objection | |
| Pilot workflow | |
| Agreed next step | |

After each interview, rate the evidence:

- **Pain:** 0 = no meaningful problem; 1 = occasional inconvenience; 2 = recurring problem; 3 = costly or urgent problem.
- **Current workaround:** 0 = none needed; 1 = simple logs/scripts; 2 = multiple tools or manual investigation; 3 = expensive or unreliable process.
- **Pilot intent:** 0 = no interest; 1 = general interest; 2 = specific workflow identified; 3 = follow-up or pilot session agreed.

These scores are a note-taking aid, not scientific measurements. Keep direct quotes and examples alongside them.

## Early validation signals

After 5–8 interviews, look for patterns:

- At least three participants independently describe a similar debugging problem.
- Participants can describe its recent frequency and impact.
- The current workaround is concrete and has a cost.
- At least three people identify a real workflow they would test in a pilot.
- The most requested capability overlaps with what AgentTrace already does or can reasonably deliver next.

If these signals do not appear, narrow or change the target customer before building more features.

## Outreach message

> Hi! I’m building AgentTrace, a developer tool for understanding Python AI-agent executions. I’m speaking with engineers who have shipped agent workflows to learn how they debug failures, tool calls, and execution costs today.
>
> I’m not trying to sell anything on this call. Would you be open to a 20-minute conversation about your current workflow? I can also show a short local demo at the end.

## What not to do

- Do not ask “Would you use this?” without first understanding a recent problem.
- Do not pitch features before the participant describes their workflow.
- Do not promise a hosted service, launch date, data retention period, support level, or price that has not been decided.
- Do not collect customer prompts, credentials, or production telemetry during discovery interviews.
- Do not interpret one enthusiastic interview as market validation.

## Decision after the interviews

Write a one-page summary with:
1. The narrowest customer segment that showed repeated pain.
2. The three most common debugging problems.
3. Existing alternatives and why they are insufficient.
4. The smallest hosted pilot that could test the value.
5. The objections and requirements that could block adoption.
6. Whether to proceed, narrow the segment, or revisit the product direction.
