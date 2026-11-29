PR 설명과 diff의 `query.py`, `subprocess_cli.py`, 테스트 부분을 다 읽었습니다. 아래에 정리합니다.

## 결론

예전에는 SDK가 stdin을 닫을 시점을 "result가 왔고, SDK가 추적 중인 백그라운드 task가 하나도 없음"으로 **추측**했습니다. 그런데 subagent가 result 직전에 끝나면 이 추측이 틀립니다. 장부는 비어 있지만 CLI는 그 subagent의 완료를 처리하려고 follow-up turn을 하나 더 돕니다. 그 turn의 hook·권한·SDK MCP 요청은 이미 닫힌 stdin 때문에 "Stream closed"로 실패합니다.

이 PR은 추측을 버립니다. 대신 CLI가 직접 보내는 `session_state_changed`의 `idle`을 run 종료 신호로 씁니다. 그 신호가 올 때까지 stdin을 열어 둡니다.

## 내부 동작

먼저 왜 stdin이 중요한지부터 봅니다. hooks, `can_use_tool`, SDK MCP 서버가 있으면 CLI가 stdout으로 control request를 보냅니다. SDK는 그 답을 **stdin으로** 씁니다. 그래서 stdin이 닫히면 CLI가 질문해도 답할 길이 없습니다. 이 조건은 `_has_bidirectional_needs()`로 판단합니다(`changes.diff:561-565`).

**구체적인 시나리오** (`test_task_settled_before_result_keeps_stdin_open_until_idle`, `changes.diff:862-885`). CLI 출력 순서는 이렇습니다.
`running` → `task_started` → `task_notification`(subagent 완료) → result r1 → result r2(follow-up turn) → `idle`

1. **예전 판정 (제거된 코드, `changes.diff:353-367`)**
   - result가 오면 `_inflight_tasks`가 비었는지만 봤습니다.
   - 위 순서에서는 r1 시점에 `task_notification`이 이미 task를 장부에서 지웠습니다. 그래서 `_first_result_event.set()`이 호출되고 stdin이 닫힙니다.
   - 결과적으로 r2 turn의 요청은 실패합니다.
   - 같은 PR의 docstring도 이렇게 인정합니다(`changes.diff:433-436`): 장부만으로는 "완료됐지만 continuation이 남은 task"와 "할 일이 없음"을 구분할 수 없다.

2. **CLI에 상태 신호를 요청 (`subprocess_cli.py`, `changes.diff:682-685`)**
   - `connect()`가 CLI 프로세스 env에 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다.
   - 단, 호출자 env나 프로세스 env에 이 이름이 대소문자 무관하게 이미 있으면 넣지 않습니다.
   - PR 작성자 설명에 따르면 이 변수를 아는 CLI는 `session_state_changed`를 `sdk_host_only: true` 표시와 함께 보냅니다. 상태 의미는 두 가지입니다.
     - `running`: 백그라운드 agent가 살아 있거나, 그 완료 처리가 남아 있음
     - `idle`: 더 줄 turn이 없음

3. **상태 수신과 숨김 (`_read_messages`, `changes.diff:339-345`)**
   - `system` 메시지 중 subtype이 `session_state_changed`이면 `_on_session_state()`로 상태를 기록합니다.
   - `sdk_host_only is True`이면 `continue`로 호출자 스트림에서 뺍니다.
   - 표시가 없는 메시지는 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 켠 경우입니다. 이때는 그대로 전달하고, run 종료 판정에는 똑같이 씁니다.

4. **result 시점의 분기 (`changes.diff:368-386`)**
   - result가 오면 `_result_received = True`, `_turn_in_progress = False`로 바꿉니다. 이어서:
     - `_session_state`가 `None`(상태를 안 보내는 구버전 CLI)이거나 `idle`이면 → `_maybe_end_run()`
     - 양방향 통신이 필요 없으면 → 역시 `_maybe_end_run()`
     - `running`이면 → 끝내지 않고 ceiling 타이머(6단계)를 겁니다.
     - `requires_action`(SDK가 요청에 답하는 중)이면 → 아무것도 하지 않습니다.

5. **`idle` 시점의 종료 (`_on_session_state`, `changes.diff:444-459`)**
   - `idle`은 result를 받은 뒤에만 `_maybe_end_run()`을 부릅니다. result 전에 온 `idle`은 무시합니다(`changes.diff:943-958` 테스트).
   - `_maybe_end_run()`은 장부를 한 번 더 확인합니다(`changes.diff:471-477`). 추적 중인 task가 남아 있으면 끝내지 않습니다. 매 turn마다 `idle`을 보내는 CLI에 대한 방어입니다.
   - 끝낼 때는 `_end_run()` → `_run_ended_event.set()`이 호출됩니다.
   - 이 event를 기다리던 `wait_for_result_and_end_input()`이 깨어나 `transport.end_input()`으로 stdin을 닫습니다(`changes.diff:620-624`).
   - `running`이나 `requires_action`이 오면 `_reopen_run()`이 호출됩니다. 이미 set된 event를 새 `anyio.Event()`로 교체해서 run을 다시 엽니다(`changes.diff:492-493`).

6. **왜 ceiling이 필요한가 (`_arm_run_end_ceiling`, `changes.diff:495-519`)**
   - docstring(`changes.diff:498-500`)에 따르면 CLI 자체의 백그라운드 대기 상한은 **stdin이 닫힌 뒤에야** 카운트를 시작합니다.
   - 따라서 SDK는 `idle`을 기다리고, CLI는 stdin이 닫히길 기다리는 상황이 생길 수 있습니다. 끝나지 않는 작업이 있으면 `running`이 영원히 유지되고 stdin도 영원히 열려 있게 됩니다.
   - 그래서 SDK가 같은 값 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`로 타이머를 돌립니다. 기본 600000ms, `0`이면 무제한입니다(`changes.diff:236-262`).
   - 타이머가 동작하는 규칙:
     - turn 사이의 대기만 셉니다.
     - 메인 스레드의 `assistant`/`stream_event`(`parent_tool_use_id is None`)가 오면 멈추고 run을 다시 엽니다(`changes.diff:398-404`).
     - `requires_action`에서도 멈춥니다.
     - 시간이 다 됐을 때 추적 중인 task가 남아 있으면 끊지 않고 넘어갑니다(`changes.diff:537-548`). 그 task가 끝나면 타이머를 다시 겁니다(`changes.diff:333-338`).
   - 타이머가 이미 취소·재설정됐는데 늦게 깨어나는 경우는 `_run_end_ceiling_generation` 카운터로 걸러 냅니다(`changes.diff:532-535`).

7. **`AsyncIterable` 프롬프트 (`stream_input`, `changes.diff:642-646`)**
   - 프롬프트를 하나 쓸 때마다 `_reopen_run()`을 부르고 `_result_received = False`로 되돌립니다.
   - 그래서 마지막 프롬프트는 앞선 프롬프트의 run이 아니라 자기 run이 끝나길 기다립니다.
   - stdin을 닫은 뒤에는 `_run_final = True`로 바꿔서 run이 다시 열리지 않게 합니다(`changes.diff:622`).

## 주의할 점

PR 본문(53행)에 따르면 번들된 CLI 2.1.282는 `CLAUDE_CODE_SDK_READS_SESSION_STATE`를 모릅니다. 그 CLI에서는 상태 메시지가 오지 않아 `_session_state`가 `None`으로 남습니다. 그러면 첫 result에서 stdin을 닫는 예전 동작이 그대로입니다. 즉 이 수정은 새 CLI에서만 효과가 있습니다. e2e의 `sdk` 변형도 2.1.282에서는 skip됐습니다(95-96행 표).

참고로 본문의 "SDK가 더 이상 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 설정하지 않는다"는 이 PR 안의 이전 시도(57행)와 비교한 말입니다. diff에서 main 대비 그 설정을 지우는 코드는 보이지 않습니다.

**읽은 범위:** `materials/pr-1279/PR.md` 전체, `changes.diff` 중 `query.py`, `subprocess_cli.py`, 두 `client.py`, `test_transport.py` 전체와 `test_query.py`의 `TestStdinStaysOpenUntilIdle` 앞부분(~989행). ceiling 테스트 본문, `test_run_end_subprocess.py`의 stand-in CLI, e2e 테스트 본문은 이름만 보고 내용은 읽지 않았습니다.