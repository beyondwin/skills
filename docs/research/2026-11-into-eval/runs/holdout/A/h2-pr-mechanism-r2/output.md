## 요약

stdin을 열어두는 것 자체는 원래도 하던 일입니다. 이 PR이 바꾼 건 **언제 닫느냐를 판단하는 근거**입니다. 예전에는 SDK가 task 기록을 보고 "이제 끝났겠지"라고 추측했습니다. 이제는 CLI가 직접 보내는 `session_state_changed: idle`을 기다렸다가 닫습니다.

---

## 1. stdin이 왜 필요한가

`query()`에 hooks, `can_use_tool`, SDK MCP 서버 중 하나라도 있으면 통신이 양방향이 됩니다.

```
CLI ──stdout──▶ SDK   control_request  (hook 실행해줘 / 이 툴 허용해? / MCP 툴 호출)
CLI ◀──stdin── SDK   control_response
```

CLI가 질문을 보냈는데 stdin이 이미 닫혀 있으면 응답을 받을 수 없습니다. 그러면 CLI는 "Stream closed"로 처리하고, 모델은 툴이 거부됐다고 보고합니다. 그래서 `wait_for_result_and_end_input()`은 `_has_bidirectional_needs()`가 참이면 "run이 끝났다"는 이벤트가 올 때까지 `end_input()`을 미룹니다.

## 2. 기존 방식과 그 구멍

**기존 로직(#1088 ledger):**
- `_track_task_lifecycle()`이 `local_agent`/`local_workflow` task의 시작과 종료를 `_inflight_tasks` 집합에 기록합니다.
- `result`가 왔을 때 이 집합이 비어 있으면 `_first_result_event.set()`을 호출하고, 그 결과 stdin을 닫습니다.

**구멍(#1190), 타이밍 문제:**

```
t1  subagent 완료 → task_notification(terminal) → _inflight_tasks에서 제거 → 집합이 빔
t2  부모 턴의 result 도착 → 집합이 비어 있으므로 stdin 닫음 ❌
t3  subagent 완료 알림이 부모를 깨움 → follow-up 턴 시작
t4  이 턴에서 Write hook 요청 → stdin 닫혀 있음 → "Stream closed"
```

t2 시점의 SDK 상태는 다음 두 상황에서 똑같아 보입니다.
- (a) 할 일이 정말 없다.
- (b) task는 끝났지만 그 완료를 처리하는 턴이 아직 남아 있다.

task 기록만으로는 이 둘을 구분할 수 없습니다. 기존 docstring에도 *"needs a run-boundary signal from the CLI"*라고 적혀 있었습니다. 그 신호를 쓰도록 바꾼 것이 이 PR입니다.

## 3. 새 신호: `session_state_changed`

CLI는 이미 다음과 같이 동작합니다.
- background agent가 살아 있거나 그 완료를 아직 처리하지 않았으면 → `running`
- 더 이상 해야 할 턴이 없으면 → `idle`
- SDK의 응답을 기다리는 중이면 → `requires_action`

**요청 방법** (`subprocess_cli.py`):
- `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 서브프로세스 env에 넣습니다.
- 호출자가 같은 이름을 이미 지정했다면(대소문자 무관) 덮어쓰지 않습니다. `0`으로 지정하면 opt-out입니다.
- 이 변수로 요청하면 CLI는 프레임에 `sdk_host_only: true`를 붙여 보냅니다.

**호출자에게 숨기기** (`_read_messages`):
```python
if message.get("subtype") == "session_state_changed":
    self._on_session_state(message.get("state"))   # 상태는 항상 반영
    if message.get("sdk_host_only") is True:
        continue                                    # 호출자 스트림으로는 안 보냄
```
호출자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켰다면 표시 없는 프레임이 오고, 그대로 호출자에게 전달됩니다. 어느 쪽이든 run 종료 판단에는 똑같이 쓰입니다.

## 4. Query 내부 상태와 종료 판단

새로 추가된 필드:

| 필드 | 의미 |
|---|---|
| `_run_ended_event` | 기존 `_first_result_event`를 대체. stdin을 닫는 쪽이 이걸 기다림 |
| `_result_received` | 현재 run에서 result를 한 번이라도 받았는지 |
| `_session_state` | CLI가 마지막으로 보고한 상태. `None`이면 상태를 안 보내는 구버전 CLI |
| `_turn_in_progress` | 메인 스레드 턴이 진행 중인지 |
| `_run_final` | stdin이 이미 닫혔거나 reader가 종료됨 → 다시 열 수 없음 |
| `_run_end_ceiling_task` / `_generation` | 상한 타이머 (5절) |

**`result`를 받았을 때:**
```python
self._result_received = True
self._turn_in_progress = False
if self._session_state in (None, "idle") or not self._has_bidirectional_needs():
    self._maybe_end_run()          # 구버전 CLI, 또는 idle이 result보다 먼저 온 경우
elif self._session_state != "requires_action":
    self._arm_run_end_ceiling()    # running → idle을 기다리면서 상한 타이머 시작
```

**`session_state_changed`를 받았을 때** (`_on_session_state`):
- `idle`이고 이미 result를 받았으면 → `_maybe_end_run()`
- `idle`인데 result가 아직 없으면 → 무시합니다. 시작 직후의 idle 같은 경우에 run이 끝나버리지 않게 하려는 것입니다.
- `running`/`requires_action`이면 → `_reopen_run()`. 한 번 끝난 run이라도 CLI가 새 일을 시작하면 다시 엽니다.

**종료 조건 정리:**
- result 다음에 idle이 온 경우 → 종료
- idle 다음에 result가 온 경우(일부 호스트는 idle을 먼저 보냄) → 종료
- 상태 프레임이 전혀 없는 경우(구버전 CLI) → 기존처럼 result 시점에 종료
- result 전에 온 idle → 종료하지 않음

`_maybe_end_run()`은 여전히 `_inflight_tasks`를 확인합니다. 그래서 #1088 ledger는 fallback이자 추가 안전장치로 남습니다.

## 5. 상한 타이머(ceiling)가 필요한 이유

교착 상태를 막기 위해서입니다. CLI는 background 작업을 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`(기본 10분)까지만 기다리는데, **이 시계는 stdin이 닫힌 뒤에야 돌기 시작**합니다. 그런데 SDK는 idle이 와야 stdin을 닫습니다. 끝나지 않는 작업이 하나라도 있으면 CLI는 계속 `running`을 보고하고, 양쪽이 서로를 기다리며 영원히 멈춥니다.

그래서 SDK도 같은 값으로 자체 타이머를 둡니다(`run_end_ceiling_ms()`: `options.env` → `os.environ` → 기본 600000 순, `0`이면 무제한, 최대 2³¹−1).

**타이머를 켜는 경우:**
- `running` 상태에서 result를 받았을 때
- 턴 사이에 CLI가 다시 `running`을 보고했을 때

**타이머를 끄는 경우:**
- 메인 스레드의 `assistant`/`stream_event`가 오면(`parent_tool_use_id is None`) 턴이 진행 중이므로 끕니다. subagent 메시지로는 꺼지지 않습니다.
- `requires_action`이 오면 끕니다. SDK가 응답하는 동안 stdin을 닫으면 안 되기 때문입니다.

결국 이 타이머는 **턴과 턴 사이의 대기 시간만** 잽니다.

**추적 중인 agent는 보호합니다:**
- 타이머가 만료됐을 때 `_inflight_tasks`가 남아 있으면 run을 끝내지 않습니다.
- 마지막 task가 끝나는 순간(`had_tasks_in_flight and not self._inflight_tasks`) 타이머를 처음부터 다시 켭니다.

**generation 카운터:** `_clear_run_end_ceiling()`은 task를 cancel하고 generation을 1 올립니다. cancel 직전에 이미 깨어난 sleeper는 자기 generation이 현재 값과 다른 것을 보고 그냥 물러납니다. cancel과 만료가 동시에 일어나는 race를 막는 장치입니다.

## 6. AsyncIterable 프롬프트와 run 다시 열기

기존 이벤트는 한 번 set되면 끝이었습니다. 그래서 여러 메시지를 보내는 프롬프트는 첫 턴이 끝날 때 stdin이 닫혀 버렸습니다(기존 docstring에 known limitation으로 적혀 있었음).

**`_reopen_run()`의 동작:**
- set된 이벤트를 새 `anyio.Event()`로 갈아 끼웁니다.
- 이미 깨어난 waiter에는 영향을 주지 않고, 이후의 wait만 새 일을 기다리게 됩니다.
- `_run_final`이 참이면 아무것도 하지 않습니다. stdin이 닫힌 뒤에는 다시 열 수 없기 때문입니다.

**`stream_input`의 동작:** 메시지를 하나 쓸 때마다 `_reopen_run()`, `_result_received = False`, 타이머 해제를 합니다. 그래서 마지막 프롬프트는 앞선 프롬프트의 run이 아니라 **자기 run의 종료**를 기다립니다.

**`_run_final`이 설정되는 시점:**
- `wait_for_result_and_end_input()`이 대기를 마치고 `end_input()`을 부르기 직전
- 보낸 메시지가 하나도 없어서 바로 닫을 때
- reader의 `finally` 블록

---

## 실제 영향

- **run을 더 열어두는 경우:** background agent, bounded monitor, MCP task가 있을 때 (최대 ceiling까지)
- **영향 없는 경우:** background shell, persistent monitor 등. CLI가 이들을 `running` 보고에서 빼기 때문입니다.
- **번들 CLI 2.1.282는 이 env var를 모릅니다.** 그래서 지금 번들 CLI로는 기존 동작(첫 result 시점, ledger 기준)과 같습니다. 효과는 새 CLI부터 나타납니다. 단, 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 직접 켜면 2.1.282에서도 idle 기반으로 종료되는 것이 e2e 테스트로 확인됐습니다.

이 설명은 `materials/pr-1279`의 PR.md와 diff 중 `src/` 변경분을 읽고 정리한 것입니다. 테스트 코드는 PR 설명의 요약만 참고했습니다.