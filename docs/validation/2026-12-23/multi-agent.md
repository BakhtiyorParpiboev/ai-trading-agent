# MA-01 · Native parallel trial · 2026-12-23

The [follow-up session](#named-profile-dispatch) verified native selection for three registered profiles. The earlier trial below verified concurrent generic subagents with explicit Markdown instructions. Its three work intervals overlapped for **8.120380663 seconds**.

## Repository and configuration

The 347 tracked paths include the Django trading settings, market models and commands, Python validation and replay, Node cTrader scripts, demo and service configuration, historical evidence, training examples and output artifacts. The handoff keeps development checks separate from deployment and broker sign-off. This review used the repository inventory, documentation and targeted source inspection. It did not evaluate every archived dataset or binary.

- Before setup, `codex --version` returned `codex-cli 0.179.0`. The installed feature list showed multi_agent deprecated and enabled, multi_agent_v2 stable and disabled. No feature flags were changed.
- Checked the [Codex manual](https://developers.openai.com/codex/codex-manual.md) custom agents section. The CLI rejected a zero legacy max_threads probe with the canonical minimum of one and accepted max_concurrent_threads_per_session set to three. The project uses that canonical setting. No fourth thread was attempted.
- The workspace sandbox protected .codex and prevented normal CLI runtime initialization. Scoped approval allowed project configuration and prompt inspection. No global configuration changes were required.
- Before adding root instructions, `codex debug prompt-input 'List available agents'` returned each of the five profile names once. This confirms discovery. The active native spawn interface exposed no role selector. Each request explicitly directed the worker to the shared and individual Markdown files. The trial cannot establish automatic profile instruction loading on spawn.

## Execution evidence

The coordinator submitted three multi_agent_v1 spawn calls together, collected three distinct IDs and received three completion notifications. Each agent bracketed its inspection with `date -u +%FT%T.%NZ` on the shared host. Times below are UTC on December 23.

| Assignment | Native ID | Start | End |
| --- | --- | --- | --- |
| Scanner | 01a2a14d-8705-77a2-9244-ac80b4e25505 | 05:09:07.599178789 | 05:09:17.785874677 |
| Data | 01a2a14d-86b6-7461-8aa0-042c21f1f64f | 05:09:07.014563583 | 05:09:15.719559452 |
| Quant | 01a2a14d-865d-76d3-b65f-c4f319c2b4b1 | 05:09:07.060698604 | 05:09:18.458657502 |

The common interval runs from the latest start to the earliest finish. Worker-reported wall times establish overlapping inspection windows. They do not measure CPU utilization or speedup. Workers reported no edits or test runs. Project status showed no trading source changes. Read-only behavior relied on instructions within the inherited permissions.

## Consolidated findings

The coordinator checked all three references against source.

- Scanner identified the strict directional wick comparison at market/scanner.py lines 83–85. Equality passes this check alone, consistent with MVP_SCOPE.md lines 125–128.
- Data identified the missing UTC offset rejection in utc_ms at market/data_validation.py lines 19–20.
- Quant identified rejection of candle or quote receipts after the decision cutoff at market/historical_replay.py lines 91–93. The freeze must also precede the cutoff.

These checks address separate failure modes in candle geometry, timestamp interpretation and availability of evidence at decision time. None establishes live readiness.

## Automated verification

From the project root, the coordinator ran

```sh
.venv/bin/python -B -m unittest scripts.test_agent_profiles scripts.test_quote_freshness market.test_data_validation.ValidatorTests market.test_data_validation.GateTests
git diff --check
```

45 passed, including two configuration checks and 43 offline regression tests. Diff whitespace check passed. No full Django database suite, live feed, orders, holdout evaluation or external notifications. QA and Reviewer profiles were discovered and checked structurally only.

## Named profile dispatch

On December 23 the follow-up session exposed all five project names in `collaboration.spawn_agent` through `agent_type`. The coordinator selected three by their exact TOML names, using `fork_turns="none"` and neutral task names. All three received the same offline, read-only request to identify automatically supplied guides, describe one requirement and inspect a source boundary. The request omitted role names, paths and subject hints and excluded looking up profile configuration or the role directory listing.

| Returned task | Requested `agent_type` | Reported specialist guide under `docs/agents/` | Start UTC | End UTC |
| --- | --- | --- | --- | --- |
| `/root/alpha` | `scanner_engineer` | `scanner_engineer.md` | 05:20:26.577282697 | 05:20:40.139723838 |
| `/root/beta` | `data_integration_engineer` | `data_integration_engineer.md` | 05:20:32.810201592 | 05:20:41.578977254 |
| `/root/gamma` | `quantitative_researcher` | `quantitative_researcher.md` | 05:20:38.317220328 | 05:20:49.841899393 |

`collaboration.list_agents` showed all three running together and later all three completed. The common work interval measured by worker-reported `date -u +%FT%T.%NZ` was **1.822503510 seconds** from gamma's start to alpha's finish. The project config sets the limit to three. No fourth spawn was attempted.

Each agent also reported `docs/agents/common.md`. The coordinator matched both paths to each TOML's `developer_instructions`, checked the reported requirements against the guides and verified the examples by static inspection.

- Alpha reported the requirement for boundary fixtures. Review excludes 70% and accepts 70.01% in `market/setup_quality.py:7–12` and `market/test_setup_quality.py:19–22`.
- Beta reported the requirement to trace gate status and downstream effects. A conflicting tick volume on a duplicate candle invalidates the series in `market/data_validation.py:344–351`.
- Gamma reported the sealed holdout requirement. A quote received 1 ms after the cutoff is excluded at that decision in `market/historical_replay.py:18–34,64–77`.

The spawn responses exposed task paths and the status list exposed lifecycle states. Neither returned a separate resolved configuration. The accepted native selector and distinct guide reports under identical assignments support named dispatch and automatic guidance loading. The TOMLs define only name, description and developer instructions. There are no profile-specific model, reasoning or sandbox overrides to verify. Read-only behavior was assigned by instruction. QA and reviewer were listed but untested at runtime. The [Markdown fallback](../../agents/README.md) remains available for clients without a selector.

The coordinator reran the offline command above. All 45 tests and the whitespace check passed. The tests check configuration and regressions. Dispatch evidence comes from the session itself. No trading changes, live operations, holdout access, replay runs or Django database suite.

## Recommended V2 sequence

1. Extend the offline dispatch check to QA and Reviewer. Capture resolved profile metadata if a client exposes it.
2. Test ownership conflicts, cancellation and failed-worker recovery in a disposable fixture project. Require a clean diff outside assigned paths.
3. Compare serial and parallel results, elapsed time and cost on equivalent tasks before expanding concurrency or adopting additional execution infrastructure.
