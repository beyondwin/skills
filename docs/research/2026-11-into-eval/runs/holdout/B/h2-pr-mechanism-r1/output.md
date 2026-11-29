PR #1279는 `query()`가 CLI의 stdin을 닫는 시점을 바꿉니다. 전에는 "추적 중인 백그라운드 작업이 없는 result가 처음 올 때" 닫았고, 이제는 "CLI가 `idle`이라고 알려줄 때" 닫습니다.

**왜 바꿨나:** 그 전에도 stdin은 열어 뒀습니다. 문제는 닫는 시점이 너무 빨랐다는 것입니다. hook, `can_use_tool`, SDK MCP를 쓰는 실행에서 CLI는 stdin으로 SDK에 질문하고 답을 받습니다. 그런데 서브에이전트가 턴의 result 직전에 끝나면 문제가 생깁니다. result가 왔을 때 작업 목록은 이미 비어 있어서 SDK가 실행이 끝났다고 보고 stdin을 닫습니다. 그 서브에이전트의 완료는 그 뒤에도 부모를 깨워 후속 턴을 시작시킵니다. 그 턴의 hook·권한·MCP 요청은 "Stream closed"로 실패하고, 모델은 도구가 거부됐다고 보고합니다. PR 본문은 작업 목록만으로는 이 result와 정말 마지막 result를 구별할 수 없다고 말합니다. 그래서 실행이 끝났는지는 SDK가 추측하지 않고 CLI에게 직접 듣는 방식으로 바꿨습니다.

## 전 → 후 (같은 장면 하나)

장면: 백그라운드 서브에이전트가 첫 result 직전에 끝나고, 그 완료 때문에 후속 턴이 생김 (테스트 `test_task_settled_before_result_keeps_stdin_open_until_idle`, changes.diff:862)

```
전: task_started → task 완료 → result#1 [목록 비었음 → stdin 닫음] → 후속 턴의 hook 요청 → ✗ Stream closed
후: running → task_started → task 완료 → result#1 [state=running → 열어 둠] → result#2 [열어 둠] → idle [→ stdin 닫음]
```

## 내부 동작 순서

1. **CLI에 상태 메시지를 요청합니다.** `SubprocessCLITransport.connect()`가 환경변수 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다. 호출자가 대소문자 상관없이 같은 이름을 이미 넣었다면 넣지 않습니다(diff:682-685). 그러면 CLI는 `session_state_changed` 메시지를 `sdk_host_only: true` 표시와 함께 보냅니다. CLI는 백그라운드 에이전트가 살아 있거나 그 완료를 아직 처리하지 않았으면 `running`, 더 해야 할 턴이 없으면 `idle`을 보냅니다.
2. **상태를 기록하고 표시된 메시지는 숨깁니다.** `_read_messages`가 상태를 `_on_session_state()`로 넘기고 `self._session_state`에 저장합니다. `sdk_host_only`가 붙은 메시지는 `continue`로 건너뛰므로 호출자에게 가지 않습니다(diff:339-345).
3. **result가 와도 바로 끝내지 않습니다.** result가 오면 `_result_received = True`로 표시합니다. 그 뒤의 처리는 상태에 따라 갈립니다(diff:378-386).
   - 상태가 `None`(옛 CLI)이거나 `idle`이면, 또는 양방향 통신이 필요 없으면 `_maybe_end_run()`을 부릅니다. 추적 중인 작업이 없을 때만 실행을 끝냅니다.
   - 상태가 `running`이면 실행을 끝내지 않고 상한 타이머만 겁니다.
4. **`idle`이 오면 실행을 끝냅니다.** result를 이미 받았을 때 `idle`이 오면 `_maybe_end_run()` → `_end_run()`이 `_run_ended_event`를 set합니다. 이 이벤트를 기다리던 `wait_for_result_and_end_input()`이 깨어나 `transport.end_input()`으로 stdin을 닫습니다(diff:444-482, 611-624). result가 오기 전에 온 `idle`은 무시합니다.
5. **상한 타이머로 무한 대기를 막습니다.** CLI 자신의 백그라운드 대기 상한은 stdin이 닫힌 뒤에야 셉니다. 그래서 SDK가 `idle`만 기다리면 끝나지 않는 작업이 stdin을 영원히 붙잡을 수 있습니다. 이를 막으려고 `_arm_run_end_ceiling()`이 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`만큼 잠든 뒤 실행을 끝냅니다. 기본값은 10분이고 `0`은 상한 없음입니다(diff:495-553).
   - 주 스레드의 `assistant`/`stream_event`가 오거나 상태가 `requires_action`(SDK가 요청에 답하는 중)이면 타이머를 끕니다.
   - 추적 중인 에이전트가 남아 있으면 상한이 지나도 끊지 않고, 그 에이전트가 끝난 뒤 타이머를 다시 겁니다.
   - 늦게 깨어난 옛 타이머는 `_run_end_ceiling_generation` 번호가 맞지 않으면 아무것도 하지 않습니다.

덧붙여, 한 번 set된 `_run_ended_event`는 `_reopen_run()`이 새 이벤트로 바꿔 끼워 실행을 다시 엽니다(diff:484-493). `AsyncIterable` 프롬프트를 하나 쓸 때마다, 또는 `idle` 뒤에 CLI가 다시 일을 잡으면 이렇게 됩니다. 실행을 다시 열 수 있는 것은 `_run_final`이 False일 때뿐이고, stdin이 닫히면 `_run_final`이 True가 되어 그 뒤로는 계속 닫혀 있습니다.

## 상황별 차이

| 상황 | 전 | 후 |
|---|---|---|
| 작업이 result 직전에 끝나고 후속 턴이 생김 | 첫 result에서 닫혀서 후속 턴이 실패 | `idle`까지 열려 있음 |
| CLI가 상태를 안 보냄(옛 CLI) | 작업 없는 첫 result에서 닫음 | 같음 (#1088 작업 목록이 그대로 보호) |
| `idle`이 끝내 안 옴 | 해당 없음 | 마지막 result 후 상한(기본 10분)이 지나면 닫음 |
| hook·`can_use_tool`·MCP 없음 | 기다리지 않고 닫음 | 같음 |

## 바뀌지 않은 것 / 주의할 점

- **안 바뀐 것:** 공개 API는 바뀌지 않았습니다. 또 함께 번들된 CLI 2.1.282는 이 환경변수를 모르기 때문에, 그 CLI로는 동작이 예전과 같습니다(첫 result에서 닫힘). 고친 동작은 새 CLI에서만 나타납니다.
- **주의:** 콜백을 쓰는 한 번짜리 실행이 이제 CLI가 `running`을 보고하는 동안 계속 열려 있습니다. 백그라운드 에이전트, 끝이 정해진 모니터, MCP 작업이 여기에 해당하고, 사이 대기는 최대 상한까지입니다. 그래서 `query()`가 예전보다 늦게 끝날 수 있습니다. 백그라운드 셸, 계속 도는 모니터, 오래 도는 원격 에이전트는 CLI가 `running`에서 빼므로 실행을 늘리지 않습니다.

---
읽은 것: `materials/pr-1279/PR.md` 전체, 그리고 `changes.diff` 중 소스 변경 부분 전체(196–710줄)와 `TestStdinStaysOpenUntilIdle` 첫 테스트. 나머지 테스트 코드와 e2e 파일은 테스트 이름만 확인했습니다. 줄 번호는 모두 `changes.diff` 기준입니다.