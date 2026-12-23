# Agent handoff

Start here. These files track the engineering handoff; the parent task is in Notion.

- [Upcoming tasks](upcoming-tasks.md): what to do next and how to verify it.
- [Issues and human review](review-required.md): blockers, missing evidence, and decisions that need a person.
- [Completed tasks](completed-tasks.md): verified outcomes with links to evidence.

Use the [feed quality contract](feed-quality-contract.md) for expected behavior, the [decision log](decisions.md) for agreed choices, and the [feed recovery runbook](runbooks/feed-recovery.md) for diagnosis and restart verification. Draft rules and unresolved settings are not evidence of implemented behavior.

Read the three logs before starting. Use a stable task ID across them. At the end of a work session, update the next action or move verified work to Completed. If a task is blocked, keep it in Upcoming, mark it blocked, and link to the issue. Record the exact question, who can answer it if known, and what can continue in the meantime.

Keep detailed reports and artifacts in [validation/](validation/) and link to them instead of copying them into the logs. For verification, record the command or scenario, the result, and whether the evidence used synthetic, replay, or live data. A passing synthetic test does not establish live feed health.

Use the [existing feed decision](research/mvp-feed-evaluation.md) as the baseline. Do not assume a live feed is active or treat manual chart evidence as an automated feed. For this phase, scanning must stay blocked when required data is unusable, including after restart until the required data passes validation.
****

## Development coordination

Follow the [repository orchestration rules](../AGENTS.md) and [specialist guide](agents/README.md). The main agent owns the handoff logs for delegated work.
