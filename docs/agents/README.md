# Multi-agent development V1

Start Codex in the reviewed, trusted repository root in a fresh session. Check discovery with `codex debug prompt-input "Inspect available roles"` locally. Look for the five descriptions in the available-agent list. Keep raw prompt output private. If missing, check project trust, working directory, CLI version and TOML errors. Restart after changes.

| Native name and portable instructions | When to delegate |
| --- | --- |
| [scanner_engineer](scanner_engineer.md) | Scanner logic, setup detection and strategy rules |
| [data_integration_engineer](data_integration_engineer.md) | Data validation, cTrader API and pipelines |
| [quantitative_researcher](quantitative_researcher.md) | Backtesting, replay and statistical analysis |
| [qa_engineer](qa_engineer.md) | Automated tests, edge cases and regressions |
| [code_reviewer](code_reviewer.md) | Architecture, security and code quality |

The main agent follows [AGENTS.md](../../AGENTS.md). Each .codex/agents TOML points to [common.md](common.md) and one role. Reuse that pair with the project handoff on other platforms. Keep provider settings in .codex. Agents inherit parent permissions. Read-only assignments are instructions. Use a read-only parent sandbox for technical write restrictions.

## Example request

> MA-01. In parallel, ask scanner_engineer for a wick boundary, data_integration_engineer for a timestamp rejection and quantitative_researcher for a replay cutoff. Static inspection only, no writes or external calls. Record UTC start and end around each inspection, return path and line, then consolidate and verify the findings.

If the client lacks named selection, pass both Markdown paths explicitly, record the fallback and verify the result. If spawning is unavailable, work sequentially and report that limitation.

## Implementation workflow

For an approved validator change, allocate market/data_validation.py to the data engineer and market/test_data_validation.py to QA after agreeing on the interface. Keep shared fixtures with the coordinator. Wait for both before requesting read-only review of the combined diff. Run the affected suites and record any deployment checks separately. For a single typo, edit directly.

Run `python3 -m unittest scripts.test_agent_profiles` with Python 3.11+ to check wiring. See the [trial and V2 recommendations](../validation/2026-12-23/multi-agent.md).
