## 결론

먼저 질문의 전제를 하나 바로잡겠습니다. 이 PR 이전에도 hooks, `can_use_tool`, SDK MCP 서버가 있는 `query()`는 stdin을 열어 두었습니다. 이 PR이 바꾼 것은 **stdin을 언제 닫느냐**입니다.

- **이전:** "추적 중인 background task가 하나도 없는 상태에서 받은 첫 `result`"에 닫았습니다.
- **이후:** CLI가 `session_state_changed`로 `idle`을 보고한 뒤에 닫습니다.

바꾼 이유는 SDK가 task 장부만으로는 "턴 하나가 끝났다"와 "세션 전체가 끝났다"를 구분할 수 없기 때문입니다. 그래서 세션 상태를 아는 CLI에게 직접 물어보도록 바꿨습니다.

## 동작 / 구조

### 왜 stdin이 필요한가 (확인함)
CLI는 hook 실행, 권한 질의, SDK MCP 호출이 필요할 때 stdout으로 control request를 보냅니다. SDK는 그 응답을 stdin에 씁니다. 그래서 stdin이 닫히면 CLI 쪽 요청이 "Stream closed"로 실패합니다. 이 판정은 `_has_bidirectional_needs()`가 합니다. `sdk_mcp_servers`, `hooks`, `can_use_tool` 중 하나라도 있으면 true입니다 (`changes.diff:565`).

### 이전 방식이 깨지는 순서 (#1190)
1. 부모 에이전트가 background subagent를 띄웁니다. `system` 프레임 `task_started`가 오고, `_inflight_tasks`에 task가 추가됩니다.
2. subagent가 턴이 끝나기 **직전에** 완료됩니다. `task_notification`(종료 상태)이 오고, task가 `_inflight_tasks`에서 빠집니다.
3. 부모 턴의 `result`가 옵니다. 이때 `_inflight_tasks`가 비어 있어서 `_first_result_event.set()`이 호출되고 `end_input()`으로 stdin이 닫힙니다 (`changes.diff:353-367`, 삭제된 코드).
4. 그런데 CLI는 subagent 완료를 처리하려고 부모를 다시 깨워 follow-up 턴을 시작합니다.
5. 그 턴의 hook과 권한 요청은 닫힌 stdin 때문에 실패합니다. 모델은 "도구가 거부됐다"고 보고합니다.

삭제된 docstring에도 같은 한계가 이미 적혀 있었습니다. 장부만으로는 "완료됐지만 continuation이 남은 task"와 "할 일 없음"을 구분할 수 없다는 내용입니다 (`changes.diff:426-432`).

### 새 방식의 흐름

```mermaid
sequenceDiagram
    participant T as SubprocessCLITransport
    participant CLI
    participant Q as Query._read_messages
    participant W as wait_for_result_and_end_input
    T->>CLI: env CLAUDE_CODE_SDK_READS_SESSION_STATE=1
    CLI->>Q: session_state_changed running (sdk_host_only)
    CLI->>Q: task_started / task_notification
    CLI->>Q: result r1
    Note over Q: state가 running이므로 run을 끝내지 않음<br/>_arm_run_end_ceiling() 실행
    CLI->>Q: assistant (parent_tool_use_id 없음)
    Note over Q: _turn_in_progress=True, ceiling 해제
    CLI->>Q: control_request (hook)
    Q->>CLI: control_response (stdin에 씀)
    CLI->>Q: result r2
    CLI->>Q: session_state_changed idle
    Q->>W: _run_ended_event.set()
    W->>CLI: end_input() (stdin 닫음)
```

단계별로 보면 다음과 같습니다 (모두 diff에서 확인함).

1. **상태 프레임 요청.** `connect()`에서 `process_env`에 `CLAUDE_CODE_SDK_READS_SESSION_STATE`가 대소문자 무관하게 없을 때만 `"1"`로 넣습니다 (`changes.diff:682-685`). 그러면 CLI가 `sdk_host_only: true`가 붙은 상태 프레임을 보냅니다.
2. **상태 기록과 숨김.** `_read_messages`는 `subtype == "session_state_changed"`를 만나면 `_on_session_state()`로 `_session_state`를 갱신합니다. `sdk_host_only is True`인 프레임은 `continue`로 버려서 호출자 스트림에 나가지 않게 합니다 (`changes.diff:339-345`). 표시가 없는 프레임은 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 요청한 것이므로 그대로 전달합니다. 두 종류 모두 run 종료 판정에는 똑같이 쓰입니다.
3. **`result`를 받았을 때.** `_result_received = True`, `_turn_in_progress = False`로 바꾼 뒤 상태에 따라 갈립니다 (`changes.diff:368-386`).
   - 상태가 `None`(구형 CLI)이거나 `idle`이면, 또는 양방향 통신이 필요 없으면 `_maybe_end_run()`을 부릅니다.
   - `requires_action`이 아니면(즉 `running`이면) `_arm_run_end_ceiling()`으로 타이머만 겁니다.
4. **`idle`을 받았을 때.** 이미 result를 받은 상태여야만 `_maybe_end_run()`을 부릅니다. 첫 result보다 먼저 온 `idle`은 무시합니다 (`changes.diff:447-450`).
5. **`_maybe_end_run()`.** `_inflight_tasks`가 남아 있으면 끝내지 않습니다. 이전(#1088)의 장부 방어가 그대로 살아 있는 지점입니다 (`changes.diff:471-477`). 장부가 비어 있으면 `_end_run()`이 `_run_ended_event`를 set합니다.
6. **waiter가 stdin을 닫음.** `wait_for_result_and_end_input()`은 `_run_ended_event.wait()`에서 깨어납니다. 그다음 `_run_final = True`로 표시하고 `end_input()`을 호출합니다 (`changes.diff:620-624`).

### 다시 열기 (`_reopen_run`)
`anyio.Event`는 한 번 set되면 되돌릴 수 없습니다. 그래서 run이 끝난 뒤 새 작업이 시작되면 **새 Event 객체로 교체**합니다 (`changes.diff:492-493`). 교체가 일어나는 경우는 다음과 같습니다.

- `running`이나 `requires_action` 상태 보고 (`changes.diff:453`)
- `parent_tool_use_id`가 없는 main-thread의 `assistant`/`stream_event` (`changes.diff:398-404`)
- `stream_input`이 프롬프트를 하나 쓸 때마다 (`changes.diff:644-646`). 이때 `_result_received`도 False로 되돌려서, 마지막 프롬프트가 앞 프롬프트의 run이 아니라 자기 run을 기다리게 합니다.

`_run_final`이 True가 된 뒤, 즉 stdin을 이미 닫았거나 reader가 종료된 뒤에는 다시 열지 않습니다.

### 상한 타이머가 필요한 이유
- **원문 주장 (코드 주석):** CLI 자체의 background 대기 상한은 stdin이 닫힌 **뒤에야** 계산을 시작합니다 (`changes.diff:498-500`, PR.md:37).
- **판단:** 이 주장이 맞다면, 끝나지 않는 background 작업이 하나만 있어도 서로를 기다리는 교착이 생깁니다. SDK는 `idle`을 기다리고, CLI는 stdin이 닫히길 기다립니다. 타이머는 이 교착을 풉니다.

동작은 이렇습니다.
- 값은 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`에서 읽습니다. `options.env`를 먼저 보고, 없으면 `os.environ`을 봅니다. 기본값은 600,000ms(10분)이고, `0`은 무제한입니다 (`changes.diff:236-262`).
- `_end_run_at_ceiling`이 sleep에서 깨어났을 때 `_inflight_tasks`가 남아 있으면 끊지 않고 물러납니다. 마지막 task가 끝나면 타이머를 다시 겁니다 (`changes.diff:333-338`, `537-548`).
- 타이머는 턴 사이의 대기만 셉니다. main-thread 턴이 진행 중이거나 `requires_action` 중에는 해제됩니다.
- 취소된 sleeper가 늦게 깨어나 run을 끝내는 일을 막기 위해 generation 카운터를 씁니다. 해제하거나 다시 걸 때마다 카운터를 올리고, 깨어난 sleeper는 자기 값이 다르면 그냥 리턴합니다 (`changes.diff:533-535`, `556`).

## 근거
- 핵심 시나리오 테스트 `test_task_settled_before_result_keeps_stdin_open_until_idle` (`changes.diff:862-889`). 프레임 순서는 `running` → task 시작 → task 완료 → `result r1` → `result r2` → `idle`입니다. 검증 내용은 다음과 같습니다.
  - r1 뒤에도, r2 뒤에도 stdin이 열려 있다.
  - `idle`에서 닫힌다.
  - `ResultMessage`는 2개 나온다.
  - 상태 프레임은 호출자에게 0개 나간다.
- 구형 CLI 경로 `test_no_state_frames_closes_stdin_at_the_first_result` (`changes.diff:912-925`)는 상태 프레임이 없으면 이전처럼 첫 result에서 닫히는지 확인합니다.
- 상태가 `idle`이어도 장부에 task가 남아 있으면 열어 두는지는 `changes.diff:960-984`에서 검증합니다.
- **원문 주장:**
  - TypeScript SDK와 같은 계약을 따른다 (PR.md:45).
  - 백그라운드 shell, persistent monitor, 장기 remote agent는 CLI가 `running` 보고에서 제외하므로 run을 늘리지 않는다 (PR.md:51).
  - 실제 CLI에 shim을 씌워 상한 5000ms로 설정했을 때 첫 result 5.0초 뒤에 stdin이 닫혔다 (PR.md:98).

  `running`/`idle`의 정확한 의미를 포함해 CLI 쪽 동작은 diff에 없어서 확인하지 못했습니다.

## 판단
- **기본 설치에서는 아직 효과가 없습니다 (원문 주장, PR.md:53).** 번들된 CLI 2.1.282는 이 변수를 모르는 버전입니다. 그래서 새 CLI를 쓰기 전까지는 기존 동작(첫 result에서 닫음)과 같습니다. e2e의 `sdk` 변형도 이 CLI에서는 skip됐습니다.
- **동작이 바뀝니다.** callback이 있는 one-shot run이 턴 사이에 최대 10분까지 더 열려 있을 수 있습니다. 한 `query()`에서 `ResultMessage`가 여러 개 나오는 경우도 정상 경로가 됩니다.
  - **추정:** 첫 `ResultMessage`에서 루프를 빠져나오는 호출자 코드는 follow-up 턴을 받지 못합니다.
- **무한 대기 가능성은 남아 있습니다.** 추적 중인 agent가 끝나지 않으면 상한이 양보하므로 무기한 열려 있을 수 있습니다. 다만 #1088 이후의 기존 동작과 같은 성질입니다.
- **환경변수 해석이 CLI와 다를 수 있습니다.** SDK는 순수 정수만 받고, `1e6` 같은 값은 기본값 10분으로 처리합니다. docstring에 따르면 CLI는 `1e6`도 읽습니다 (`changes.diff:248-250`). 그런 표기를 쓰면 SDK와 CLI의 상한이 달라집니다.
- **구형 CLI에서는 `AsyncIterable` 한계가 그대로입니다.** 여러 프롬프트를 보낼 때 앞 result에서 닫히는 문제는 docstring에 known limitation으로 남아 있습니다 (`changes.diff:605-609`).
- **설계 선택 (원문 주장, PR.md:55-57, 102).** 다른 안들은 이런 이유로 밀렸습니다.
  - `end_user_input` control request 안: 아직 어떤 CLI도 지원하지 않고 공개 API도 늘어납니다.
  - `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켜고 상태 메시지를 전부 숨기는 안: 그 변수는 호출자가 직접 쓰는 opt-in으로 남겨야 합니다.
  - #1212의 "result 하나 더 기다리기" 안: foreground subagent만 쓰는 run에서 hang될 수 있습니다.

  **판단:** "CLI가 이미 아는 사실을 받아 쓴다"는 방향은 근본 원인(장부로는 run 경계를 알 수 없음)에 맞습니다. 대신 정확성이 CLI의 상태 보고 품질에 기대게 됩니다.

## 읽은 범위
`PR.md` 전체와 `changes.diff` 중 `query.py`, `subprocess_cli.py`, 두 `client.py`를 읽었습니다. 테스트는 `TestStdinStaysOpenUntilIdle`의 앞쪽 7개만 봤고, `TestRunEndCeiling`, subprocess 테스트, e2e 본문은 읽지 않았습니다. diff 바깥의 원본 소스(`process_env`가 어떻게 만들어지는지 등)는 이 자료에 없어서 확인하지 못했습니다. 자료 안에 AI 에이전트를 겨냥한 지시문은 없었습니다.