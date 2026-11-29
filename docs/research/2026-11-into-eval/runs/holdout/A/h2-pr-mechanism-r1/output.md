먼저 짚고 갈 점이 하나 있습니다. stdin을 열어두는 동작 자체는 이 PR 전에도 있었습니다. 이 PR이 바꾼 것은 **stdin을 언제 닫느냐**입니다. 예전에는 "백그라운드 작업이 없는 첫 `result`"에서 닫았고, 이제는 "CLI가 `idle`이라고 보고한 시점"에서 닫습니다.

---

## 1. 전제: 왜 stdin을 열어둬야 하나

`query()`에 문자열 프롬프트를 주면 SDK는 프롬프트를 stdin에 쓰고 닫으면 됩니다. 그런데 **hooks, `can_use_tool`, SDK MCP 서버**를 쓰면 통신이 양방향이 됩니다.

- CLI가 stdout으로 `control_request`(hook 실행, 권한 확인, MCP 툴 호출)를 보냅니다.
- SDK는 그 응답을 **stdin으로** 돌려보냅니다.

그래서 이 경우 `wait_for_result_and_end_input()`은 "run이 끝났다"는 이벤트를 기다린 뒤에야 `transport.end_input()`을 호출합니다. 이 판단이 너무 이르면 이후 요청에 대한 응답 경로가 사라져 "Stream closed"가 납니다. 판단 조건은 `_has_bidirectional_needs()`입니다.

## 2. 기존 동작과 race

예전 `_read_messages`는 `result`를 받으면 이렇게 처리했습니다.

```python
if self._inflight_tasks:   # #1088에서 추가된 task ledger
    keep open
else:
    self._first_result_event.set()   # → stdin 닫힘
```

`_inflight_tasks`는 `local_agent`, `local_workflow` 타입의 `task_started`와 종료 상태를 추적하는 집합입니다. 문제는 이런 순서로 프레임이 올 때입니다.

```
task_started (subagent)
task_notification (completed)  ← 여기서 ledger가 비어버림
result r1                      ← ledger 비었음 → stdin 닫음 ❌
   … CLI는 subagent 완료를 받아 부모를 다시 깨움 (follow-up turn)
assistant → PreToolUse hook control_request
   → SDK가 응답할 stdin이 없음 → "Stream closed" → 모델은 "툴이 거부됨"으로 인식
result r2
```

subagent가 turn의 `result` **직전에** 끝나면, `result` 시점에 추적 중인 작업은 없습니다. 그래도 그 완료 알림 때문에 후속 turn이 하나 더 남아 있습니다. ledger는 "끝났지만 후속 turn이 남은 작업"과 "정말 아무 일도 없음"을 구분할 정보가 없습니다. 기존 docstring도 "No ledger can close that gap"이라고 이 한계를 인정하고 있었습니다. SDK 쪽 추론만으로는 해결할 수 없는 문제라, CLI에서 run 경계 신호를 받아야 했습니다.

## 3. 해결: CLI의 `session_state_changed`를 run 경계로 사용

### (a) 신호 요청: transport
`subprocess_cli.py`의 `connect()`가 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 설정합니다(`changes.diff:682-685`).
- 사용자가 `options.env`나 프로세스 환경에서 이 변수를 이미 지정했다면 대소문자와 상관없이 건드리지 않습니다. `0`으로 두면 opt-out입니다.
- 이 변수를 받은 CLI는 상태 프레임에 `sdk_host_only: true`를 붙여 보냅니다.
- CLI는 백그라운드 agent가 살아 있거나 그 완료 처리가 남아 있으면 `running`, 더 이상 해줄 turn이 없을 때만 `idle`을 보냅니다.

### (b) 프레임 필터링: `_read_messages`
`session_state_changed`를 받으면 `_on_session_state()`로 상태를 갱신합니다. 그다음 `sdk_host_only`가 붙은 프레임은 `continue`로 버려서 사용자 스트림에 나가지 않게 합니다(`changes.diff:339-345`). 사용자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 opt-in했다면 마킹 없이 오므로 그대로 전달됩니다. 두 경우 모두 run 종료 판단에는 똑같이 쓰입니다.

### (c) run 종료 판정 (상태 머신)
`result`를 받으면(`changes.diff:368-386`):

| 조건 | 동작 |
|---|---|
| `_session_state`가 `None`(구버전 CLI) 또는 `idle`, 혹은 양방향 통신이 불필요 | `_maybe_end_run()`: 기존 ledger 검사 후 종료 |
| `requires_action` (SDK가 요청에 응답 중) | 아무것도 안 함. 뒤따르는 `running`을 기다림 |
| `running` | 종료하지 않고 ceiling 타이머를 켬 |

상태 프레임을 받으면(`_on_session_state`, `changes.diff:444-458`):
- `idle`: 이미 `result`를 받았다면 run을 끝냅니다. `result`보다 먼저 온 `idle`로는 끝내지 않습니다.
- `running` / `requires_action`: `_reopen_run()`을 호출합니다. 이미 끝난 run이라도 CLI가 새 작업을 시작했으니 다시 엽니다.

앞의 race 시나리오에 적용하면 이렇습니다. r1 시점 상태가 `running`이라 stdin을 유지하고, r2 이후 `idle`이 와야 닫습니다. 테스트 `test_task_settled_before_result_keeps_stdin_open_until_idle`가 정확히 이 순서를 검증합니다.

### (d) 이벤트 재생성: `_run_ended_event`와 `_run_final`
기존 `_first_result_event`는 한 번 set되면 되돌릴 수 없었습니다. 이를 `_run_ended_event`로 바꾸고, 다시 열어야 할 때는 **새 `anyio.Event`로 교체**합니다(`_reopen_run`).
- 이미 깨어난 waiter는 그대로 진행해 stdin을 닫습니다. 이후에 대기를 시작하는 waiter만 새 이벤트를 기다립니다.
- stdin이 실제로 닫혔거나 reader가 종료되면 `_run_final = True`가 되고, 그 뒤로는 다시 열리지 않습니다.
- `stream_input()`(AsyncIterable 프롬프트)은 프롬프트를 하나 쓸 때마다 `_reopen_run()`을 호출하고 `_result_received = False`로 되돌립니다. 그래서 마지막 프롬프트는 앞선 프롬프트의 run이 아니라 **자기 run의 종료**를 기다립니다. 예전 docstring에 있던 "여러 메시지를 보내는 AsyncIterable은 첫 turn 경계에서 stdin이 닫힌다"는 한계가, 상태를 보고하는 CLI에서는 해소됩니다.

## 4. 왜 ceiling(상한 타이머)이 필요한가

`idle`만 기다리면 서로를 기다리는 교착 상태가 생길 수 있습니다.

- CLI의 백그라운드 대기 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)은 **stdin이 닫힌 뒤에야** 시간을 재기 시작합니다.
- SDK는 `idle`이 와야 stdin을 닫습니다.
- 그래서 끝나지 않는 작업이 하나 있으면 CLI는 계속 `running`이고 stdin도 영원히 열려 있게 됩니다.

그래서 SDK가 같은 값(기본 10분, `0`이면 무제한, `options.env`가 프로세스 환경보다 우선)으로 직접 타이머를 겁니다(`_arm_run_end_ceiling`, `changes.diff:495-559`).
- **턴 사이 대기 시간만** 잽니다. 메인 스레드 turn이 진행 중이면 켜지 않습니다. `parent_tool_use_id is None`인 `assistant`/`stream_event`를 받으면 `_turn_in_progress = True`가 되고 타이머가 해제됩니다. subagent 메시지는 해당하지 않습니다.
- `requires_action` 상태에서는 타이머를 해제합니다. SDK가 응답하는 동안 stdin이 닫히면 안 되기 때문입니다.
- 타이머는 `result`마다, 그리고 턴 사이에 `running`이 다시 올 때마다 새로 시작합니다.
- 시간이 다 됐는데 추적 중인 agent(`_inflight_tasks`)가 남아 있으면 끊지 않습니다. 그 agent가 끝나는 순간 타이머를 다시 시작합니다(`changes.diff:333-338`). #1088 ledger가 주던 보장을 그대로 유지하는 셈입니다.
- 해제나 재설정이 sleeper가 깨어나는 시점과 겹칠 수 있습니다. 그래서 `_run_end_ceiling_generation` 카운터를 두고, 깨어난 sleeper는 자기 세대 번호가 현재와 다르면 아무것도 하지 않습니다. 단순히 cancel만 하면 막을 수 없는 race를 이 방식으로 막습니다.

## 5. 하위 호환과 실제 효과

- 구버전 CLI는 이 환경변수를 모르므로 상태 프레임을 보내지 않습니다. 그러면 `_session_state`가 `None`으로 남아 예전처럼 "추적 중인 작업이 없는 첫 `result`"에서 닫습니다.
- PR 본문에 따르면 **번들된 CLI 2.1.282는 이 변수를 지원하지 않습니다.** 따라서 이 PR만 적용하고 그 CLI를 쓰면 동작은 예전과 같습니다. 수정 효과는 이 변수를 지원하는 CLI에서 나타납니다.
- run이 길어지는 경우는 CLI가 `running`으로 보고하는 작업(백그라운드 agent, 종료 시점이 정해진 monitor, MCP task)이 있을 때입니다. 백그라운드 shell, 계속 도는 monitor, 오래 실행되는 원격 agent는 CLI가 `running`에서 빼므로 run을 늘리지 않습니다.

## 6. 버려진 대안

- **`end_user_input` control request와 `ResultMessage.turn_results` 추가:** 아직 어떤 릴리스된 CLI에도 없는 변경이 필요하고 공개 API가 늘어나서 버렸습니다.
- **SDK가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 직접 켜고 상태 프레임을 전부 숨기기:** 이 변수는 사용자가 상태 이벤트를 보고 싶을 때 켜는 것인데, SDK가 그 선택권을 가져가게 됩니다. 그래서 SDK 전용 변수와 `sdk_host_only` 마킹으로 둘을 분리했습니다.
- **#1212 (SDK만으로 우회):** 작업이 결과를 못 본 채 끝나면 닫기를 `result` 하나만큼 더 미루는 방식입니다. 평범한 foreground subagent run에서 `query()`가 멈출 수 있고, 후속 turn이 남은 경우와 진짜 끝난 경우를 여전히 구분하지 못합니다.

**한 줄 요약:** SDK의 task 장부만으로는 "작업은 끝났지만 그 완료가 후속 turn을 부를 상황"을 알 수 없습니다. 그래서 run이 끝났는지를 CLI의 `session_state_changed`(`idle`)로 판단하게 바꿨습니다. CLI 쪽 대기 상한은 stdin이 닫혀야 돌기 시작하므로, 같은 상한을 SDK가 턴 사이에 직접 걸어 무한 대기를 막았습니다.