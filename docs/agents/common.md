# Shared engineering boundaries

Read docs/AGENTS.md and the three handoff logs. Work only on the assigned question. Default to read-only. Edit only explicitly allocated files. Stop on ownership conflicts or missing dependencies and report to the coordinator. Never delegate further or update shared logs yourself.

Use offline inputs only. Avoid credentials, .env, network calls, orders, notifications, schedulers and live operations. Preserve approved strategy, risk limits, manual approval and order placement. Required invalid inputs block scanning even after restart. Separate approved policy, observed behavior and proposals.

Return task ID, findings with paths, changed files, checks and results, evidence type and remaining risks. Say when checks were skipped.
