# fix: keep stdin open until the CLI reports idle so follow-up turns are served (#1190)

- URL: https://github.com/anthropics/claude-agent-sdk-python/pull/1279
- Author: qing-ant
- Merged: 2026-09-25T17:29:39Z
- Merge commit: dbc975eb2771acac751258a8c3b08100cdc54a50
- Files: e2e-tests/test_run_end.py (+189/-0), src/claude_agent_sdk/_internal/client.py (+2/-1), src/claude_agent_sdk/_internal/query.py (+264/-52), src/claude_agent_sdk/_internal/transport/subprocess_cli.py (+14/-0), src/claude_agent_sdk/client.py (+2/-1), tests/test_query.py (+624/-4), tests/test_run_end_subprocess.py (+210/-0), tests/test_transport.py (+58/-0)

## Description

Fixes #1190. Builds on the background-task tracking added for #1088 / #1103.

## The bug

`query()` with hooks, `can_use_tool` or SDK MCP servers keeps stdin open so the CLI can ask the SDK questions. It closed stdin at the first result that arrived with no tracked background task in flight.

A subagent that finishes just before the turn's result is already untracked at that result. Its completion still wakes the parent for a follow-up turn, and that turn's hook, permission and SDK MCP requests then fail with "Stream closed". The model reports that the tool was refused. Task bookkeeping cannot tell that result from the last one.

## The fix

The CLI already reports when no follow-up turn is owed, through `session_state_changed` messages:
- It reports `running` while a background agent is live or its completion is still to be handled.
- It reports `idle` only once the session is done.

The SDK asks for these messages the same way the TypeScript SDK does:
- With `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`, the CLI sends them marked `sdk_host_only: true`.
- If the caller also set `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`, they come unmarked. That variable stays the caller's own opt-in to seeing them.

Changes:
- **`SubprocessCLITransport`:** sets `CLAUDE_CODE_SDK_READS_SESSION_STATE=1` unless the caller's `options.env` or the process environment already names the variable (any case). Setting it to `0` opts out. The SDK no longer sets `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`.
- **Hidden messages:** `Query` drops only the messages marked `sdk_host_only`, for both `query()` and `ClaudeSDKClient`. Unmarked ones (the caller opted in) reach the caller. Both kinds drive the run end the same way.
- **`Query`, when the run ends:**
  - at the `idle` that follows a result;
  - at a result that follows `idle`;
  - at a result when the CLI sent no state (an older CLI), or when nothing needs stdin;
  - never at an `idle` that comes before any result.
- **Bounded wait:** the CLI's own background-wait ceiling only starts once stdin is closed. So `Query` also ends the run if the CLI still reports `running` `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` after a result with no new turn.
  - The value is read from `options.env`, then the inherited environment. The default is 10 minutes; `0` means no limit.
  - The ceiling restarts at each result, and whenever the CLI reports `running` again between turns.
  - It counts only the wait between turns. It is not armed while a main-thread turn is under way (from its first `assistant`/`stream_event` until its result), or while the SDK is answering a request (`requires_action`).
  - A tracked background agent still in flight (#1088) is not cut off. The ceiling starts over once the last one settles, so the ledger's guarantee holds as it does without state.
- **`AsyncIterable` prompts:** each prompt written reopens the run, and so does work the CLI takes up after the run ended (`running`, `requires_action`, a main-thread turn). The last prompt waits for its own run, not an earlier one's. Once stdin is closed it stays closed.
- **Older CLIs:** a CLI too old to know the variable sends no state. The SDK then closes stdin at the first result with no tracked task in flight, which is today's behaviour; the #1088 task ledger still applies.

No public API changes. This matches the TypeScript SDK, which follows the same contract.

### Behaviour change

A one-shot run with callbacks now stays open for as long as the CLI reports work that can still wake the session, up to the ceiling between turns:
- **Keeps the run open:** background agents, bounded monitors and MCP tasks.
- **Doesn't extend the run:** background shells, persistent monitors and long-running remote agents. The CLI excludes these from its `running` report, so stdin still closes at `idle` as before.

The fix takes effect with a CLI that knows `CLAUDE_CODE_SDK_READS_SESSION_STATE`. The bundled 2.1.282 predates it, so with that CLI runs close stdin at the first result as they do today.

This replaces two earlier approaches in this PR:
- a new `end_user_input` control request plus result folding (`ResultMessage.turn_results`), which needed a CLI change no released CLI has and added public API;
- turning on `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS` and hiding every state message from the caller.

## Testing

**Unit tests:**
- `tests/test_query.py::TestStdinStaysOpenUntilIdle`: a background agent that settled before the result keeps stdin open through the second result, and stdin closes at `idle`. Also covers:
  - marked messages dropped, unmarked passed through;
  - no state at all (closes at the first result);
  - `idle` just before a result;
  - `idle` before any result;
  - `idle` with a tracked task still in flight;
  - a single-message `AsyncIterable` prompt;
  - a later prompt waiting for its own run;
  - a stream reopened by `running` / `requires_action` after `idle`.
- `tests/test_query.py::TestRunEndCeiling`:
  - the ceiling ends the run with no `idle` (asyncio and trio);
  - a main-thread turn stops it; subagent messages don't;
  - `requires_action` stops it, including when the result arrives mid-request;
  - it is not armed mid-turn;
  - it leaves a tracked agent alone and starts over once the agent settles;
  - `0` and huge values wait for `idle`;
  - a stream the ceiling ended reopens for a main-thread turn;
  - no ceiling is armed once stdin is closed.
- `TestRunEndCeilingFromEnv` covers parsing the variable: default, `0`, `options.env` over the environment, and invalid values falling back to the default.
- `tests/test_transport.py`: `CLAUDE_CODE_SDK_READS_SESSION_STATE` is set only when neither `options.env` nor the process environment names it, in any case. `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS` is never set.
- `tests/test_run_end_subprocess.py` (new) runs `query()` against a stand-in CLI that speaks the new contract. It checks three things: the follow-up turn's hook is answered on stdin; marked messages stay hidden while opted-in ones show; the ceiling closes stdin when `idle` never comes.
- ruff, mypy and the full unit suite (1587 passed, 6 skipped) pass.

**E2E** (`e2e-tests/test_run_end.py`, haiku):
- `test_hook_run_ends_with_one_result`: a string prompt with a hook still gives exactly one result, and no state messages leak into the stream.
- `test_follow_up_turn_after_a_background_subagent_is_served`: the model starts a background subagent and ends its turn, then writes a file when the subagent finishes. The `Write` hook must run in that follow-up turn. It runs in two variants:
  - `sdk`: the SDK asks for the messages. It skips when the CLI sends no `sdk_host_only` messages, i.e. a CLI that predates the variable.
  - `caller`: the caller sets `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS=1` and sees the messages.

| | outcome |
| --- | --- |
| CLI 2.1.282, `caller` | pass (idle-based run end with a real CLI) |
| CLI 2.1.282, `sdk` | skipped (CLI predates the variable) |
| CLI 2.1.282 behind a shim that marks state messages the way newer CLIs do, both variants | pass |

- **Full e2e suite, CLI 2.1.282:** 46 passed, 1 skipped (the `sdk` variant above), 1 failed. The failure is `test_include_partial_messages_thinking_deltas`, from the local machine (haiku producing no thinking deltas); it fails the same way on `main`.
- **Ceiling with a real CLI** (2.1.282 behind the same shim, `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=5000`, a background subagent left running): the SDK closed stdin 5.0 s after the first result.

## Related

- #1212 attempts an SDK-only mitigation by deferring the close for one extra result after a task settles unobserved. It can hang `query()` on a plain foreground-subagent run, and it can't tell a pending follow-up turn from the end of the run.
- #1088 / #1103: the original report and the task-ledger mitigation, which stays as the fallback for CLIs without state events.


---
_Generated by [Claude Code](https://claude.ai/code)_
