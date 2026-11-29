PR #1279는 stdin을 "새로 열어두게" 만든 PR이 아닙니다. 콜백이 있는 `query()`는 원래도 stdin을 열어뒀고, 이 PR은 stdin을 닫는 시점을 "첫 result"에서 "CLI가 `idle`을 보고한 뒤"로 늦춘 것입니다.

## 1. stdin을 열어둬야 하는 이유

hooks, `can_use_tool`, SDK MCP 서버가 있으면 `_has_bidirectional_needs()`가 참이 됩니다. 이때는 양방향으로 통신합니다.

- CLI → SDK (stdout): `control_request`를 보냅니다. hook 콜백, 권한 질의, MCP 호출이 여기에 해당합니다.
- SDK → CLI (stdin): 그 요청에 대한 `control_response`를 돌려줍니다.

`wait_for_result_and_end_input()`이 `transport.end_input()`을 호출하면 stdin이 닫힙니다. 그 뒤에 CLI가 보내는 요청은 응답을 받을 길이 없어서 "Stream closed"로 실패합니다. 모델 쪽에는 "도구가 거부됐다"로 보입니다. 그래서 문제는 언제 닫느냐입니다.

## 2. 기존 방식(#1088/#1103)과 그 한계

기존에는 `_first_result_event` 하나로 판단했습니다.

```python
if self._inflight_tasks:   # task_started 후 아직 terminal 안 된 local_agent/local_workflow
    keep open
else:
    self._first_result_event.set()   # → end_input()
```

이 방식은 백그라운드 태스크가 turn보다 오래 살아 있는 경우만 막아줍니다. #1190의 경우는 순서가 다릅니다.

```
1. 메인 turn이 백그라운드 subagent 시작   → task_started      → inflight = {A}
2. subagent가 turn의 result보다 먼저 끝남 → task_notification → inflight = {}
3. turn 1의 result 도착                   → inflight가 비어 있음 → stdin 닫힘 ❌
4. CLI 내부: A의 완료 알림이 부모를 깨움 → follow-up turn 2 시작
5. turn 2에서 Write → PreToolUse hook → control_request → 응답할 stdin이 없음 → "Stream closed"
```

3번 시점에 SDK가 가진 정보는 `inflight = {}`와 result 수신, 이 두 가지뿐입니다. 이 상태는 정말 모든 일이 끝났을 때와 완전히 똑같습니다. "완료 알림이 아직 처리되지 않았다"는 사실은 CLI 내부 큐에만 있습니다. 그래서 SDK가 태스크 장부를 아무리 정교하게 관리해도 이 둘을 구분할 수 없습니다. 기존 코드의 docstring도 이 한계를 이미 적어두고 있었습니다.

## 3. 새 방식: CLI가 보내는 상태 신호를 기준으로 삼기

### (a) CLI에 상태를 요청 (`subprocess_cli.py`)

```python
if not any(key.upper() == "CLAUDE_CODE_SDK_READS_SESSION_STATE" for key in process_env):
    process_env["CLAUDE_CODE_SDK_READS_SESSION_STATE"] = "1"
```

이 변수가 있으면 CLI는 `system/session_state_changed` 프레임에 `sdk_host_only: true`를 붙여 보냅니다. CLI는 이렇게 보고합니다.

- `running`: 백그라운드 agent가 살아 있거나, 그 완료 처리가 아직 남았을 때
- `idle`: 더 이상 해줄 follow-up turn이 없을 때

위 시나리오의 3번 시점에도 CLI는 `running`을 보고합니다. SDK가 몰랐던 정보를 CLI가 직접 알려주는 셈입니다.

### (b) 프레임 처리 (`_read_messages`)

- `_on_session_state()`가 `self._session_state`를 갱신합니다.
- `sdk_host_only is True`인 프레임은 `continue`로 버려서 호출자 스트림에 보이지 않게 합니다.
- 호출자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켰다면 표시가 없는 프레임이 오고, 이건 호출자에게 그대로 전달됩니다. 두 종류 모두 run 종료 판단에는 똑같이 쓰입니다.

### (c) run 종료 판정

`_first_result_event`는 `_run_ended_event`로 바뀌었습니다. 판정은 result와 idle이 둘 다 갖춰져야 끝나는 구조입니다.

| 상황 | 처리 |
|---|---|
| result 도착, state가 `None`(구형 CLI) 또는 이미 `idle` | `_maybe_end_run()` |
| result 도착, state가 `running` | 종료하지 않고 ceiling 타이머만 무장 |
| result 도착, state가 `requires_action` | 무장도 하지 않음. SDK가 요청에 답하는 중이기 때문 |
| `idle` 도착, 이미 result를 받음 | `_maybe_end_run()` |
| result 전에 `idle` 도착 | 무시 (`_result_received`가 False) |

`_maybe_end_run()`은 `_inflight_tasks`가 남아 있으면 여전히 종료하지 않습니다. 기존 장부는 구형 CLI용 안전장치로 남아 있습니다.

## 4. 같이 들어간 장치들

### 상한(ceiling) 타이머가 필요한 이유

CLI 자체에도 백그라운드 작업을 기다리는 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 있습니다. 그런데 이 시계는 stdin이 닫힌 뒤에야 돌기 시작합니다. SDK가 `idle`을 기다리느라 stdin을 안 닫으면, 끝나지 않는 작업 하나가 `running`을 계속 붙잡고, 그동안 CLI의 시계도 돌지 않습니다. 결국 서로를 기다리며 영원히 멈출 수 있습니다.

그래서 SDK가 같은 값으로 자기 타이머를 겁니다 (`_arm_run_end_ceiling`).

- 값은 `options.env`를 먼저 보고, 없으면 `os.environ`을 봅니다. 기본값은 10분이고 `0`이면 무제한입니다.
- 재는 대상은 turn과 turn 사이의 대기 시간뿐입니다.
  - 메인 스레드의 `assistant`/`stream_event`(`parent_tool_use_id is None`)가 오면 `_turn_in_progress = True`가 되고 타이머가 해제됩니다.
  - `requires_action`이 와도 해제됩니다.
  - result가 올 때와, turn 사이에 다시 `running`이 올 때 재무장됩니다.
- 타이머가 만료돼도 추적 중인 agent가 남아 있으면 끊지 않습니다. 그 agent가 끝나는 순간 타이머를 다시 시작합니다 (`had_tasks_in_flight and not self._inflight_tasks`).
- 늦게 깨어난 sleeper가 엉뚱하게 run을 끝내지 않도록 generation 카운터로 무효화합니다.

### run을 다시 여는 `_reopen_run`

이벤트를 한 번만 쓰는(one-shot) 구조에서, 이미 set된 이벤트를 새 `anyio.Event()`로 교체할 수 있게 했습니다.

- `AsyncIterable` 프롬프트는 메시지를 하나 쓸 때마다 run을 다시 열고 `_result_received`를 False로 되돌립니다. 그래서 마지막 프롬프트는 앞선 프롬프트의 run이 아니라 자기 run이 끝나기를 기다립니다. 기존 docstring에 적혀 있던 "known limitation"이 state를 보고하는 CLI에서는 이걸로 해소됩니다.
- run이 끝난 뒤에 `running`, `requires_action`, 메인 스레드 turn이 오면 다시 엽니다.
- `end_input()` 직전이나 reader가 끝날 때 `_run_final = True`로 고정합니다. 한 번 닫힌 stdin은 다시 열리지 않습니다.

## 5. 호환성

- 구형 CLI는 이 변수를 모르기 때문에 state 프레임을 보내지 않습니다. 그러면 `_session_state`가 `None`으로 남고, 첫 result에서 inflight가 비어 있으면 닫는 기존 동작 그대로 갑니다. PR 기준으로 번들된 CLI 2.1.282가 여기에 해당해서, 수정은 더 새로운 CLI에서만 효과가 있습니다.
- 동작 변화도 있습니다. 백그라운드 agent, bounded monitor, MCP task가 있으면 one-shot 실행이 더 오래 열려 있습니다. background shell이나 persistent monitor는 CLI가 `running` 보고에서 빼기 때문에 실행 시간을 늘리지 않습니다.

## 요약

result 프레임은 "turn이 끝났다"는 뜻이지 "run이 끝났다"는 뜻이 아닙니다. 그리고 follow-up turn이 남았는지는 CLI만 알고 있습니다. 그래서 SDK가 태스크 장부로 추측하던 방식을 버리고, CLI가 보내는 `session_state_changed`의 `idle`을 run의 끝으로 삼았습니다. 그 대가로 생길 수 있는 무한 대기는 turn 사이에만 도는 상한 타이머로 막았습니다.