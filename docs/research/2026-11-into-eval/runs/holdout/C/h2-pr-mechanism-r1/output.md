PR 본문과 diff의 핵심 부분(`query.py`, `subprocess_cli.py`, 테스트)을 다 읽었습니다. 설명은 아래와 같습니다.

---

# PR #1279: stdin을 언제 닫을지 판단하는 기준을 바꾼 PR

**한 줄 요약:** hooks, `can_use_tool`, SDK MCP를 쓰는 `query()`가 stdin을 닫는 기준이 바뀌었습니다. 전에는 "추적 중인 백그라운드 태스크가 없는 첫 `result`"에서 닫았고, 지금은 CLI가 `session_state_changed`로 `idle`이라고 알려줄 때 닫습니다.

## 왜 바꿨나 (물으신 것)

제목만 보면 "원래 닫던 stdin을 이제 열어둔다"로 읽히지만, 실제로는 **닫는 시점을 알려주는 신호를 바꾼 것**입니다. stdin을 열어두는 동작은 #1088 때부터 이미 있었습니다.

**stdin이 왜 필요한가:** CLI는 hook 실행, 권한 확인, SDK MCP 도구 호출을 할 때 control request를 SDK로 보냅니다. SDK는 그 답을 **stdin으로** 돌려보냅니다. 그래서 stdin이 닫히면 CLI가 물어볼 곳이 없어지고, 요청이 "Stream closed"로 실패합니다. 모델은 이것을 "도구가 거부됐다"로 받아들입니다 (PR.md:15-17).

**옛 기준의 빈틈:** 전에는 `result`가 올 때 `_inflight_tasks`(시작했지만 끝나지 않은 백그라운드 태스크 목록)가 비어 있으면 run이 끝났다고 판단했습니다 (changes.diff:353-367). 그런데 서브에이전트가 **턴의 `result` 바로 전에** 끝나면 이런 일이 생깁니다.

1. 태스크가 끝나서 목록에서 빠집니다.
2. `result`가 옵니다. 목록이 비어 있으니 SDK는 stdin을 닫습니다.
3. 그런데 끝난 태스크의 완료 알림이 부모를 깨워서 **후속 턴**이 하나 더 돕니다.
4. 그 턴의 hook이나 권한 요청은 닫힌 stdin 때문에 실패합니다.

SDK가 가진 장부만으로는 "끝났지만 후속 턴이 아직 남은 태스크"와 "할 일이 정말 없음"을 구별할 수 없습니다. 코드 주석도 이 점을 인정합니다: *"No ledger can close that gap; the CLI's session state does"* (changes.diff:433-436). 그래서 판단을 SDK의 추측에서 빼고, 사정을 실제로 아는 CLI에게 묻기로 한 것입니다.

## 전 → 후 (같은 장면)

장면: 서브에이전트가 `result` 직전에 끝나고, 그 뒤 후속 턴에서 `Write` hook이 필요합니다.

```
전: running … task 끝 → result#1 → [stdin 닫힘] → 후속 턴 hook → ✗ Stream closed
후: running … task 끝 → result#1 → (running이라 열어 둠) → 후속 턴 hook ✓ → result#2 → idle → [stdin 닫힘]
```

이 장면은 단위 테스트 `test_task_settled_before_result_keeps_stdin_open_until_idle`에 그대로 있습니다. 첫 번째와 두 번째 result 뒤에는 stdin이 열려 있고, `idle`에서 닫히는지 확인합니다 (changes.diff:862-885).

## 내부 동작 순서

1. **신호 요청 (transport):** `SubprocessCLITransport.connect()`가 CLI 환경변수에 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다. 호출자가 이미 그 이름을 정했다면(대소문자 무관) 넣지 않습니다 (changes.diff:682-685). 그러면 CLI는 `session_state_changed` 프레임에 `sdk_host_only: true` 표시를 붙여 보냅니다.
2. **신호 읽기와 숨기기 (`_read_messages`):** state 프레임이 오면 `_on_session_state()`로 `_session_state`를 갱신합니다. `sdk_host_only`가 붙은 프레임은 `continue`로 건너뛰어 호출자 스트림에 넣지 않습니다 (changes.diff:339-345). 호출자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 켠, 표시 없는 프레임은 호출자에게 그대로 갑니다.
3. **`result`에서의 판단:** `_result_received = True`로 둡니다. 그다음 다음 표대로 갈립니다 (changes.diff:378-386).
   - state가 `None`(옛 CLI)이거나 `idle`이거나, stdin이 필요 없는 경우 → `_maybe_end_run()`. 추적 태스크가 남아 있으면 이 단계에서도 닫지 않습니다.
   - `running` → 닫지 않고 **ceiling 타이머**를 겁니다.
   - `requires_action`(SDK가 요청에 답하는 중) → 타이머를 걸지 않습니다.
4. **`idle`에서의 판단:** 이미 result를 받았다면 run을 끝냅니다. result 전에 온 `idle`로는 끝내지 않습니다 (changes.diff:447-450).
5. **닫기:** `wait_for_result_and_end_input()`은 `_run_ended_event`를 기다립니다. 이벤트가 켜지면 `_run_final = True`로 두고 `transport.end_input()`으로 stdin을 닫습니다 (changes.diff:620-624).

### 함께 들어간 장치 두 가지

**① ceiling (무한 대기 방지)**
- **왜 필요한가:** CLI 자체의 백그라운드 대기 상한은 stdin이 닫힌 **다음부터** 셉니다. 그래서 끝나지 않는 작업이 `running`을 계속 붙잡으면 stdin도 영원히 열려 있게 됩니다 (changes.diff:498-500).
- **동작:** `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`(기본 10분, `0`은 무제한) 동안 새 턴이 없으면 run을 끝냅니다.
- **세는 구간:** 턴과 턴 사이의 대기만 셉니다. 메인 스레드의 `assistant`/`stream_event`가 오면 멈추고, `requires_action`이 와도 멈춥니다 (changes.diff:398-404, 454-456).
- **예외:** 시간이 다 됐는데 추적 태스크가 아직 있으면 끊지 않습니다. 마지막 태스크가 끝날 때 타이머를 다시 겁니다 (changes.diff:537-548, 335-338).
- **오래된 타이머 처리:** 타이머를 지우거나 다시 걸 때마다 `generation` 번호를 올립니다. 늦게 깨어난 옛 sleeper는 번호가 다르면 아무것도 하지 않습니다 (changes.diff:533-535, 556).

**② run 다시 열기 (`_reopen_run`)**
- 끝난 run 뒤에 CLI가 다시 일을 시작하면(`running`, `requires_action`, 메인 턴) `_run_ended_event`를 새 이벤트로 바꿉니다 (changes.diff:492-493).
- `AsyncIterable` 프롬프트는 메시지를 하나 쓸 때마다 run을 다시 열고 `_result_received`를 초기화합니다. 그래서 마지막 프롬프트는 앞 프롬프트의 run이 아니라 **자기 run**이 끝나기를 기다립니다 (changes.diff:644-646).
- stdin이 한 번 닫히면(`_run_final`) 다시 열리지 않습니다.

## 상황별 차이

| 상황 | 전 | 후 |
|---|---|---|
| result 직전에 서브에이전트가 끝남 | 첫 result에서 닫힘 → 후속 턴 실패 | `idle`까지 열려 있음 |
| 태스크가 result 뒤에도 실행 중 | 열려 있음 (#1088) | 같음 |
| 옛 CLI (state를 보내지 않음) | 첫 result에서 닫힘 | 같음 |
| callback 없음 | 바로 닫힘 | 같음 |
| `idle`이 끝내 안 옴 | 해당 없음 | ceiling이 지나면 닫힘 |
| result 전에 온 `idle` | 해당 없음 | 무시 |

## 바뀌지 않은 것

- **기본 CLI에서는 동작이 그대로입니다.** 함께 묶여 배포되는 CLI 2.1.282는 이 변수를 모르기 때문에 state 프레임을 보내지 않습니다. 따라서 지금은 예전처럼 첫 result에서 닫힙니다 (PR.md:53).
- 공개 API 변경도 없습니다 (PR.md:45).

## 주의할 점

- 새 CLI에서는 callback을 단 일회성 `query()`가 **최대 10분까지 더 열려 있을 수 있습니다.** 백그라운드 에이전트, bounded monitor, MCP 태스크가 run을 붙잡기 때문입니다.
- 백그라운드 셸과 persistent monitor는 CLI가 `running` 보고에서 빼기 때문에 run을 늘리지 않습니다 (PR.md:49-51).
- 짧게 줄이려면 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`를 조정하고, 이 기능을 끄려면 `CLAUDE_CODE_SDK_READS_SESSION_STATE=0`을 씁니다.

## 테스트 범위

- **확인한 것:**
  - 단위 테스트: `idle`까지 열려 있음, 표시된 프레임만 숨김, state가 없을 때, `idle`이 result 전후에 올 때, 여러 프롬프트를 다시 열 때, ceiling 동작 전반(asyncio와 trio 둘 다), 환경변수 파싱.
  - 가짜 CLI를 띄운 subprocess 테스트.
  - 실제 CLI 2.1.282 e2e (`caller` 변형, 그리고 shim을 씌운 두 변형). shim 위에서 ceiling을 5초로 두었을 때 첫 result 5.0초 뒤에 stdin이 닫히는 것도 확인했습니다 (PR.md:59-98).
- **확인하지 못한 것:** `sdk_host_only`를 실제로 보내는 정식 CLI에서는 돌리지 못했습니다. 그런 CLI가 아직 배포되지 않아서 `sdk` 변형은 건너뛰었습니다 (PR.md:94).

**버린 방법 (PR.md:55-57, 102):**
- 새 control request `end_user_input`: 어떤 배포된 CLI에도 없는 CLI 쪽 변경이 필요했고, 공개 API도 늘어났습니다.
- `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켜고 state 메시지를 전부 숨기는 방법: 버렸습니다. 이 변수는 호출자가 직접 켜서 메시지를 보는 용도로 남겨두었습니다.
- #1212의 "result 하나 더 기다리기": 일반 서브에이전트 실행에서 `query()`가 멈출 수 있고, 남은 후속 턴과 run의 끝을 구별하지 못합니다.

---
읽은 것: `materials/pr-1279/PR.md` 전체, `changes.diff`의 소스 변경 부분(196-710행)과 `TestStdinStaysOpenUntilIdle` 일부. 그 밖의 테스트 diff 본문과 e2e 파일은 자세히 읽지 않았습니다.