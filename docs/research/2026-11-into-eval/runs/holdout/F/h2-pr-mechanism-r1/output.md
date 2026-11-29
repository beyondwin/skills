PR #1279는 stdin을 "새로 열어두게" 만든 변경이 아닙니다. 원래도 열어두던 stdin을 **언제 닫을지** 판단하는 기준을 바꾼 PR입니다. 기존 기준은 "추적 중인 작업이 없는 첫 result"였고, 이 PR 이후에는 "CLI가 보내는 `idle` 신호"입니다.

## 1. stdin이 왜 열려 있어야 하나

SDK와 CLI 서브프로세스는 stdin/stdout으로 양방향 통신합니다.

- hooks, `can_use_tool`, SDK MCP 서버는 모두 **Python 프로세스 안에서** 실행됩니다.
- CLI가 이걸 쓰려면 stdout으로 `control_request`를 보내고, SDK가 **stdin으로** 응답을 써줘야 합니다.
- 한편 문자열 프롬프트를 쓰는 one-shot `query()`는 언젠가 stdin을 닫아(EOF) "입력 끝"을 알려야 CLI가 종료됩니다.

그래서 `_has_bidirectional_needs()`가 참이면 `wait_for_result_and_end_input()`에서 "실행이 끝났다"는 이벤트를 기다린 뒤에 `transport.end_input()`을 호출합니다. 문제는 **"실행이 끝났다"를 무엇으로 판단하느냐**입니다.

## 2. 기존 방식과 버그 (#1190)

기존 코드(`changes.diff:353-367`)는 이렇게 동작했습니다.

```
result 수신 → _inflight_tasks가 비어 있으면 → _first_result_event.set() → stdin 닫기
```

`_inflight_tasks`는 #1088 때 추가된 백그라운드 작업 장부입니다. `task_started`와 `task_notification`의 종료 상태를 보고 진행 중인 작업 ID를 관리합니다. 이 방식이 깨지는 순서는 다음과 같습니다.

```
1. 메인 턴이 백그라운드 서브에이전트를 띄움       → ledger = {A}
2. 서브에이전트 A가 턴의 result보다 먼저 끝남   → ledger = {}
3. 메인 턴의 result 도착                       → ledger가 비어 있음 → stdin 닫음 ❌
4. A의 완료가 부모 세션을 깨워 후속 턴 시작
5. 후속 턴의 Write hook / 권한 요청 / SDK MCP 호출 → "Stream closed"
   → 모델은 "도구가 거부됐다"고 보고함
```

핵심은 3번 시점에서 장부만으로는 두 상황을 **구분할 수 없다**는 점입니다.

- 작업이 끝났지만 그 완료 처리(후속 턴)가 아직 남아 있는 상황
- 정말로 할 일이 없는 상황

둘 다 "장부가 비어 있음"으로 똑같이 보입니다. 그래서 PR은 SDK 쪽 추론을 포기하고, 실행 경계를 **CLI가 직접 알려주는 신호**에 맡깁니다.

## 3. 새 신호: `session_state_changed`

CLI는 이미 세션 상태를 알고 있습니다.

- **`running`**: 백그라운드 에이전트가 살아 있거나, 그 완료가 아직 처리되지 않은 상태
- **`requires_action`**: 호스트(SDK)의 응답을 기다리는 중
- **`idle`**: 더 이상 해야 할 턴이 없는 상태

**요청 방법** (`subprocess_cli.py`, `changes.diff:682-685`)
- transport가 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 서브프로세스 env에 넣습니다.
- 호출자가 이미 같은 이름(대소문자 무관)을 지정했다면 건드리지 않습니다. `0`으로 지정하면 기능이 꺼집니다.
- 이 변수가 켜져 있으면 CLI는 상태 프레임에 `sdk_host_only: true`를 붙여 보냅니다.

**숨김 처리** (`query.py` `_read_messages`, `changes.diff:339-345`)
- `sdk_host_only`가 붙은 프레임은 상태만 갱신하고 `continue`합니다. 호출자의 메시지 스트림에는 나타나지 않습니다.
- 호출자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켰다면 표시 없는 프레임이 오고, 그대로 호출자에게 전달됩니다.
- 두 경우 모두 실행 종료 판단에는 똑같이 쓰입니다.

## 4. Query 내부 상태 머신

`_first_result_event` 하나만 있던 자리에 상태 필드가 여러 개 생겼습니다(`changes.diff:306-325`).

| 필드 | 의미 |
|---|---|
| `_run_ended_event` | stdin을 닫는 쪽이 기다리는 이벤트. 다시 열 때는 새 Event로 교체됨 |
| `_result_received` | result를 한 번이라도 받았는지 |
| `_session_state` | CLI가 마지막으로 보낸 상태. `None`이면 상태를 보내지 않는 구형 CLI |
| `_turn_in_progress` | 메인 스레드 턴이 진행 중인지 |
| `_run_final` | stdin이 이미 닫혔거나 reader가 종료됨. 다시 열 수 없음 |

### result를 받았을 때 (`changes.diff:368-386`)

```python
if self._session_state in (None, "idle") or not self._has_bidirectional_needs():
    self._maybe_end_run()          # 상태를 보내지 않는 구형 CLI이거나 이미 idle이면 종료 시도
elif self._session_state != "requires_action":
    self._arm_run_end_ceiling()    # 아직 running이면 idle을 기다리면서 상한 타이머 시작
```

- `_maybe_end_run()`은 #1088 장부를 한 번 더 확인합니다. 추적 중인 작업이 남아 있으면 종료하지 않습니다.
- 그래서 구형 CLI에서는 기존 동작과 완전히 같습니다.

### 상태 프레임을 받았을 때 (`_on_session_state`, `changes.diff:444-458`)

- **`idle`**: result를 이미 받았다면 실행을 끝냅니다. result 전에 온 `idle`은 무시합니다(아직 첫 턴도 끝나지 않았으므로).
- **그 밖의 상태**: `_reopen_run()`을 호출합니다. 이미 끝난 실행이라도 CLI가 새 일을 시작했으면 다시 엽니다.
  - `requires_action`이면 상한 타이머를 끕니다. SDK가 응답하는 동안에는 절대 닫으면 안 되기 때문입니다.
  - `running`이면 턴 사이 대기 타이머를 다시 시작합니다.

### 메인 턴 시작 감지 (`changes.diff:398-404`)

- `parent_tool_use_id`가 없는 `assistant`나 `stream_event`가 오면 메인 턴이 시작된 것으로 봅니다.
- 이때 `_turn_in_progress = True`로 두고, 실행을 다시 열고, 타이머를 끕니다.
- 서브에이전트 메시지(`parent_tool_use_id`가 있음)는 무시합니다.

이 로직으로 위 버그 시나리오를 다시 따라가 보면 다음과 같습니다.

```
result(1턴) 도착 → state=running → 종료하지 않고 상한 타이머만 시작
후속 턴 assistant 도착 → 타이머 해제, turn_in_progress
hook 요청 → stdin이 열려 있으므로 정상 응답 ✅
result(2턴) → state=idle → 종료 → stdin 닫기
```

## 5. 상한 타이머가 왜 필요한가 (`_arm_run_end_ceiling`)

여기에는 미묘한 교착이 하나 있습니다.

- CLI 자체에도 백그라운드 작업 대기 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 있습니다. 그런데 이 시계는 **stdin이 닫힌 뒤에야** 돌기 시작합니다.
- SDK는 `idle`을 받아야 stdin을 닫습니다.
- 백그라운드 작업이 끝나지 않으면 CLI는 계속 `running`을 보내고, SDK는 계속 기다립니다. 결과적으로 **영원히 대기**하게 됩니다.

그래서 SDK가 같은 환경변수 값으로 자체 타이머를 돌립니다.

- 값은 `options.env`를 먼저 보고, 없으면 `os.environ`을 봅니다. 기본값은 10분이고, `0`이면 무제한입니다.
- 이 타이머는 **턴과 턴 사이의 대기만** 셉니다. 다음 상황에서는 켜지지 않거나 꺼집니다.
  - 메인 턴이 진행 중일 때
  - `requires_action` 상태일 때
  - stdin이 이미 닫혔을 때
- 다음 시점마다 처음부터 다시 셉니다.
  - 새 result가 올 때
  - 턴 사이에 `running`이 다시 올 때
  - 장부의 마지막 작업이 끝날 때(`changes.diff:333-338`)
- 타이머가 만료돼도 장부에 진행 중인 작업이 있으면 끊지 않습니다. #1088의 보장을 그대로 유지하기 위해서입니다.
- **generation 카운터**: `_clear_run_end_ceiling()`은 generation을 올리고 task를 cancel합니다. 그런데 이미 sleep에서 깨어나던 이전 타이머가 있을 수 있습니다. 그런 타이머는 자기 generation이 현재 값과 다르면 아무것도 하지 않고 빠집니다. 취소와 깨어남이 겹치는 경합을 막는 장치입니다.

## 6. AsyncIterable 프롬프트 (`stream_input`)

- 프롬프트를 하나 쓸 때마다 다음 세 가지를 합니다.
  - `_reopen_run()`으로 실행을 다시 엽니다.
  - `_result_received = False`로 되돌립니다.
  - 타이머를 끕니다.
- 그래서 앞 프롬프트의 실행 종료가 마지막 프롬프트의 대기를 풀어버리는 일이 없습니다. 기존 docstring에 "Known limitation"으로 적혀 있던 문제입니다.
- stdin을 실제로 닫는 순간 `_run_final = True`가 됩니다. 그 이후로는 `_reopen_run()`이 아무 효과도 없습니다. 이미 닫힌 stdin을 다시 열 수는 없기 때문입니다.

## 7. 실제 영향과 다른 방식을 버린 이유

- **번들 CLI 2.1.282는 이 환경변수를 모릅니다.** 그래서 지금 번들 버전으로는 상태 프레임이 오지 않고, `_session_state is None` 경로를 타서 기존 동작과 같습니다. 효과는 이 변수를 지원하는 CLI가 나와야 나타납니다.
- 이 PR 안에서 시도했다가 버린 방식이 두 가지 있습니다.
  - **`end_user_input` 제어 요청 + `ResultMessage.turn_results`**: 아직 어떤 CLI도 지원하지 않는 변경이 필요했고, 공개 API도 늘어났습니다.
  - **`CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켜고 모든 상태 메시지 숨기기**: 그 변수는 호출자가 상태 메시지를 직접 보겠다고 켜는 스위치인데, SDK가 그 의미를 빼앗게 됩니다.
- #1212의 방식(작업이 끝난 뒤 result를 하나 더 기다리기)도 채택하지 않았습니다. 일반적인 포그라운드 서브에이전트 실행에서 `query()`가 멈출 수 있고, 후속 턴이 남은 경우와 실행이 정말 끝난 경우를 여전히 구분하지 못하기 때문입니다.

**한 줄 요약:** "작업 장부가 비면 끝"이라는 추론으로는 "서브에이전트는 끝났지만 그 완료로 생길 후속 턴이 남은" 상황을 알아챌 수 없어, 후속 턴의 hook·권한·MCP 요청이 닫힌 stdin에 막혔습니다. 그래서 CLI가 직접 보내는 `idle` 신호를 받을 때까지 stdin을 열어두도록 바꿨습니다. 그렇게 하면 끝없이 기다릴 수 있으므로 턴 사이 대기에만 상한 타이머를 걸었고, 상태를 보내지 않는 구형 CLI에서는 기존 장부 방식이 그대로 동작합니다.