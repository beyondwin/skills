PR 본문과 diff의 핵심 부분을 다 읽었습니다. 답변을 정리하겠습니다.

## 결론

이 PR은 stdin을 새로 열어두기 시작한 것이 아닙니다. 원래도 hooks, `can_use_tool`, SDK MCP 서버가 있으면 stdin을 열어뒀고, 바뀐 것은 **언제 닫느냐**입니다.

- **이전:** "추적 중인 background task가 없는 상태에서 받은 첫 `result`"에서 닫았습니다.
- **이후:** CLI가 보내는 `session_state_changed`의 `idle`에서 닫습니다. `idle`이 "더 이상 follow-up turn을 빚지지 않았다"는 뜻이기 때문입니다.

이유는 이전 기준이 구조적으로 틀릴 수 있었기 때문입니다. subagent가 turn의 `result` 직전에 끝나면 task ledger는 그 `result` 시점에 이미 비어 있습니다. 그런데 그 완료가 부모를 다시 깨워 follow-up turn이 생깁니다. SDK 쪽 bookkeeping만으로는 이 상황과 "정말 끝남"을 구분할 수 없습니다. 그래서 run이 끝났는지를 CLI에게 직접 물어보는 방식으로 바꿨습니다.

## 동작 / 구조

### 왜 stdin이 필요한가 (전제)
callback이 있는 `query()`에서는 CLI가 stdout으로 control request(hook 실행, 권한 질의, SDK MCP tool 호출)를 보냅니다. SDK는 그 답을 stdin으로 돌려줍니다. stdin이 닫히면 이후 요청은 "Stream closed"로 실패하고, 모델은 tool이 거부된 것으로 받아들입니다(PR 본문 "The bug" 절, 원문 주장).

### 버그 시나리오 (이전 코드)

```mermaid
sequenceDiagram
    participant CLI
    participant Q as Query._read_messages
    participant W as wait_for_result_and_end_input
    CLI->>Q: task_started (bg subagent)
    CLI->>Q: task_notification (subagent 완료)
    Note over Q: _inflight_tasks = {} (비어 있음)
    CLI->>Q: result #1
    Q->>W: _first_result_event.set()
    W->>CLI: transport.end_input() (stdin 닫힘)
    Note over CLI: subagent 완료가 부모를 깨움 → follow-up turn
    CLI-->>Q: control_request (PreToolUse hook)
    Note over CLI: 응답 불가 → "Stream closed"
```

삭제된 코드를 보면 `result`에서 `if self._inflight_tasks:`면 유지하고, 아니면 바로 `_first_result_event.set()`을 호출합니다(`changes.diff:353-367`). 바뀐 docstring도 이 한계를 직접 적어 둡니다. "No ledger can close that gap"(`changes.diff:423-436`).

### 새 동작 순서

1. **상태 메시지 요청:** `SubprocessCLITransport.connect()`가 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 subprocess env에 넣습니다. 단, 호출자가 같은 이름을 대소문자 무관하게 이미 지정했다면 넣지 않습니다(`changes.diff:682-685`). 그러면 CLI는 `sdk_host_only: true`가 붙은 `session_state_changed` frame을 보냅니다.
2. **수신과 숨김:** `_read_messages`의 `system` 분기는 먼저 `_track_task_lifecycle`(#1088 ledger)를 돌립니다. 그다음 `_on_session_state(state)`를 호출하고, `sdk_host_only is True`이면 `continue`로 호출자 stream에서 뺍니다(`changes.diff:332-345`). 표시가 없는 frame은 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 opt-in한 경우라서 그대로 전달됩니다. 두 종류 모두 run 종료 판정에는 똑같이 쓰입니다.
3. **`result` 도착:** `_result_received = True`, `_turn_in_progress = False`로 바꾼 뒤 분기합니다(`changes.diff:368-386`).
   - `_session_state`가 `None`(state를 안 보내는 구형 CLI)이거나 `"idle"`(result 직전에 idle이 온 경우)이면 `_maybe_end_run()`을 호출합니다. bidirectional 필요가 없을 때도 마찬가지입니다.
   - `"running"`이면 바로 닫지 않고 `_arm_run_end_ceiling()`으로 상한 타이머만 겁니다.
   - `"requires_action"`(SDK가 요청에 답하는 중)이면 타이머도 걸지 않습니다.
4. **`idle` 도착:** `_on_session_state`는 `_result_received`가 참일 때만 `_maybe_end_run()`을 호출합니다(`changes.diff:447-450`). 그래서 첫 result보다 먼저 온 `idle`로는 run이 끝나지 않습니다.
5. **ledger는 여전히 최종 방어선:** `_maybe_end_run()`은 `_inflight_tasks`가 비어 있을 때만 `_end_run()`을 호출합니다(`changes.diff:460-477`). turn이 끝날 때마다 `idle`을 보내는 CLI가 있어도, 살아 있는 agent의 stdin을 끊지 않기 위해서입니다.
6. **실제로 닫기:** `_end_run()`이 `_run_ended_event.set()`을 호출합니다. 그러면 `wait_for_result_and_end_input()`이 깨어나 `_run_final = True`로 바꾸고 `transport.end_input()`을 호출합니다(`changes.diff:479-482`, `611-624`).
7. **reopen:** run이 끝난 뒤 CLI가 새 일을 시작할 수 있습니다. `running`/`requires_action` 상태 메시지나, `parent_tool_use_id is None`인 `assistant`/`stream_event`가 오는 경우입니다. 이때 `_reopen_run()`이 set된 event를 새 `anyio.Event()`로 바꿉니다(`changes.diff:398-404`, `484-493`). `_run_final`이 참이면(stdin이 이미 닫혔으면) 다시 열지 않습니다. `stream_input`은 prompt를 하나 쓸 때마다 `_reopen_run()`과 `_result_received = False`를 실행합니다. 그래서 마지막 prompt는 앞선 prompt의 run이 아니라 자기 run이 끝나기를 기다립니다(`changes.diff:642-646`).

### 상한(ceiling)이 따로 필요한 이유
`idle`만 기다리면 교착이 생길 수 있습니다. CLI는 background 작업이 살아 있는 동안 `running`을 보냅니다. 그런데 CLI 자신의 background-wait ceiling은 **stdin이 닫힌 뒤에야** 시작됩니다(코드 주석 `changes.diff:498-500`, 원문 주장). 즉 SDK는 `idle`을 기다리고, CLI는 stdin이 닫히기를 기다리면서 시계를 시작하지 않습니다. 끝나지 않는 작업이 하나 있으면 stdin이 영원히 열려 있게 됩니다.

그래서 SDK가 직접 시계를 둡니다.

- **값:** `run_end_ceiling_ms()`가 `options.env`를 먼저 보고, 없으면 `os.environ`에서 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`를 읽습니다. 기본값은 600,000ms(10분)이고, `0`이면 무제한입니다. 정수가 아니거나 음수면 기본값으로 돌아갑니다(`changes.diff:236-262`).
- **무장(arm) 조건:** 타이머는 turn 사이에서만 겁니다. `_turn_in_progress`, `_closed`, `_run_final`이거나 이미 끝난 run이면 걸지 않습니다(`changes.diff:505-516`).
- **재시작:** `result`마다, 그리고 result 이후에 `running`이 다시 오면 재시작합니다(`_rearm_run_end_ceiling_between_turns`, `changes.diff:521-529`). 추적 중이던 마지막 task가 끝날 때도 재시작합니다(`changes.diff:335-338`).
- **해제:** 메인 스레드 turn이 시작되거나 `requires_action`이 오면 해제합니다(`changes.diff:404`, `454-456`).
- **취소 처리:** `_clear_run_end_ceiling()`은 generation 카운터를 올리고 task를 cancel합니다. 그래서 이미 깨어나던 sleeper도 `generation != ...`을 보고 물러납니다(`changes.diff:531-535`, `555-559`).
- **시간이 다 되어도:** `_inflight_tasks`가 남아 있으면 끊지 않고 넘어갑니다(`changes.diff:537-548`).

```mermaid
stateDiagram-v2
    [*] --> Open: 연결 (stdin 열림)
    Open --> WaitIdle: result, state=running → ceiling 무장
    WaitIdle --> Open: 메인 turn 시작 / requires_action → ceiling 해제
    WaitIdle --> WaitIdle: running 재보고 → ceiling 재시작
    WaitIdle --> Ended: idle (inflight 없음)
    WaitIdle --> Ended: ceiling 만료 (inflight 없음)
    Open --> Ended: result, state=None/idle (inflight 없음)
    Ended --> Open: running/requires_action/메인 turn (stdin 닫히기 전)
    Ended --> Closed: wait_for_result_and_end_input → end_input()
    Closed --> [*]: _run_final=True, 다시 열지 않음
```

## 근거

- **확인함**
  - 버그 시나리오에 해당하는 테스트가 있습니다. `test_task_settled_before_result_keeps_stdin_open_until_idle`는 frame을 `running` → `task_started` → `task_notification` → result #1 순서로 보냅니다. result #1 이후에도 stdin이 열려 있고, result #2 이후에도 열려 있다가, `idle`에서 닫히는지 확인합니다. 숨김 frame이 호출자에게 보이지 않는지도 확인합니다(`changes.diff:862-889`).
  - 구형 CLI 경로는 state frame이 없으면 첫 result에서 닫는 이전 동작 그대로입니다(`test_no_state_frames_closes_stdin_at_the_first_result`, `changes.diff:912-925`).
  - `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`는 SDK가 절대 설정하지 않습니다(`tests/test_transport.py` 테스트, `changes.diff:1620` 부근).
- **원문 주장 (PR 작성자, 직접 검증 못 함)**
  - CLI는 background agent가 살아 있거나 그 완료를 아직 처리하지 않았으면 `running`을, 세션이 끝났을 때만 `idle`을 보낸다고 합니다. 이 계약은 CLI 쪽이라 diff에는 없습니다.
  - TypeScript SDK와 같은 계약이라고 합니다.
  - 번들된 CLI 2.1.282는 이 변수를 모르기 때문에, **번들 CLI로는 이전과 같이 첫 result에서 닫힌다**고 합니다.
  - 실제 CLI + shim 환경에서 ceiling을 5000ms로 두었더니 첫 result 5.0초 뒤 stdin이 닫혔다고 합니다.
  - 폐기한 대안은 두 가지입니다. 하나는 `end_user_input` control request에 `ResultMessage.turn_results`를 더한 방식으로, CLI 변경과 공개 API 추가가 필요했습니다. 다른 하나는 `EMIT` 변수를 켜고 state frame을 모두 숨기는 방식입니다. #1212(result를 한 번 더 미루는 방식)는 foreground-subagent 실행에서 hang될 수 있다고 합니다.

## 판단

- **(추정) 효과가 CLI 버전에 달려 있습니다.** SDK만 올려서는 번들 CLI에서 아무것도 바뀌지 않습니다. #1190이 실제로 고쳐지는지는 `CLAUDE_CODE_SDK_READS_SESSION_STATE`를 아는 CLI를 쓰는지에 달려 있습니다.
- **(추정) one-shot `query()`가 더 오래 걸릴 수 있습니다.** callback이 있고 bounded monitor나 MCP task처럼 `running`을 유지하는 작업이 있으면, 마지막 result 이후 최대 ceiling(기본 10분)까지 stdin이 열려 있습니다. 그 뒤 stdin이 닫히면 CLI 자신의 ceiling이 그때부터 돈다고 하니, 최악의 경우 프로세스 종료까지 약 2배를 기다릴 수도 있어 보입니다. 다만 CLI 쪽 동작은 diff에 없어서 확인하지 못했습니다.
- **(추정) 소문자 키 테스트 케이스가 미묘합니다.** `options.env`에 `claude_code_sdk_reads_session_state`처럼 소문자 키가 있으면 SDK는 대문자 변수를 넣지 않습니다(테스트 기대값 `None`). POSIX에서는 환경 변수가 대소문자를 구분하므로, CLI가 소문자 키를 읽지 않는다면 그 사용자는 조용히 구형 동작으로 돌아갑니다. 의도된 "호출자 선택 존중"이지만 눈에 띄지 않는 opt-out입니다.
- **(확인함) 남은 한계가 있습니다.** state를 보내지 않는 CLI에서는 `AsyncIterable`의 앞선 prompt result가 run을 끝낼 수 있다는 known limitation이 docstring에 그대로 남아 있습니다(`changes.diff:605-609`).
- **(판단) 설계 방향은 타당해 보입니다.** "turn이 끝났다"와 "run이 끝났다"는 CLI만 아는 정보입니다. SDK가 추론하던 것을 CLI가 알려주는 신호로 바꾸고, 신호가 없을 때를 위해 ledger를 남기고, 신호가 오지 않을 때를 위해 ceiling을 둔 3단 구조입니다. 대신 상태가 `_session_state`, `_result_received`, `_turn_in_progress`, `_run_final`에 generation까지 늘어나 상태 공간이 꽤 커졌습니다. PR이 테스트를 많이 추가한 것도 이 때문으로 보입니다.

## 읽은 범위

`PR.md` 전체와 `changes.diff`의 소스 변경 전부(`query.py`, `subprocess_cli.py`, 두 `client.py`)를 읽었습니다. 테스트는 `test_query.py`의 helper와 `TestStdinStaysOpenUntilIdle` 앞부분, `test_transport.py`의 env 테스트만 읽었습니다. `TestRunEndCeiling` 본문, `test_run_end_subprocess.py`, e2e 테스트는 이름만 봤습니다. diff 바깥의 원본 코드(`process_env` 구성, `_track_task_lifecycle` 본문)와 CLI 쪽 구현은 볼 수 없었습니다.