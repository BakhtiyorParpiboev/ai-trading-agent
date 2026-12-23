# Engineering coordination

Apply [the project handoff](docs/AGENTS.md) across this repository. Read it and its three task logs first. Preserve existing work, trading rules, manual order placement, risk controls and feed gates. Development agents operate offline.

The main agent coordinates each task. Specialists follow their assignment and [shared boundaries](docs/agents/common.md).

1. Identify the task ID, acceptance criteria, risks, dependencies and affected paths. Handle simple work directly. Separate independent questions from work that needs an earlier result.
2. Select only necessary [specialists](docs/agents/README.md). Run at most three open subagents per session at once. Only the main agent delegates. Wait for prerequisites before starting dependent work.
3. Record each assignment in the conversation with inputs, expected evidence, mode and exclusive write paths. Default to read-only. Reserve shared files and task logs for the main agent. Never give overlapping paths to active writers or edit their files yourself. Serialize shared changes. Pause and reconcile unexpected edits without discarding local work.
4. Wait for every relevant result. Close finished workers before reusing slots. Check findings against source, inspect all changes and resolve disagreements. If a worker fails, confirm it stopped before reclaiming its files. Finish locally or record the blocker.
5. Run relevant automated tests on the integrated result before marking implementation complete. Report commands, results, skipped coverage and evidence type. Keep failed or unverified implementation open. Update the existing handoff logs under the same ID and link detailed evidence in docs/validation/.
