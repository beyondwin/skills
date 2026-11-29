이 PR은 hooks·`can_use_tool`·SDK MCP 서버를 쓰는 `query()`가 stdin을 닫는 시점을 바꿉니다. 전에는 "추적 중인 백그라운드 작업이 없는 첫 result"에서 닫았고, 지금은 "CLI가 `idle`이라고 알려 줄 때" 닫습니다.

**stdin을 열어 두는 것 자체는 원래 하던 일입니다(#1088).** 바뀐 것은 닫을 때를 누가 정하느냐입니다. 전에는 SDK가 자기 작업 기록을 보고 짐작했고, 지금은 CLI가 보내는 상태 신호를 따릅니다.

## 왜 바꿨나: 짐작으로는 구분할 수 없는 순간이 있었음

전에는 SDK가 `_inflight_tasks`만 보고 닫을지 정했습니다. 시작했고 아직 안 끝난 백그라운드 작업의 ID 집합입니다. 이 PR의 가짜 CLI 테스트(`wake` 시나리오)가 따라가는 순서는 이렇습니다.

1. 메인 턴이 백그라운드 서브에이전트를 띄웁니다. `task_started`가 오고 집합에 ID가 들어갑니다.
2. 서브에이전트가 메인 턴의 result **바로 전에** 끝납니다. `task_notification`이 오고 집합에서 빠집니다.
3. result가 옵니다. 집합이 비어 있으니 `_first_result_event.set()`이 불리고, `transport.end_input()`이 stdin을 닫습니다(`changes.diff:353-367`).
4. 그런데 2의 완료가 부모를 다시 깨워 후속 턴이 열립니다. 그 턴은 `Write`를 쓰기 전에 PreToolUse hook을 `control_request`로 묻습니다. 답이 돌아올 stdin이 없으니 "Stream closed"가 나고, 모델은 도구가 거부됐다고 보고합니다.

3번 순간에 두 경우가 SDK 기록에서는 똑같이 "빈 집합"으로 보입니다.
- 작업이 끝났고 더 할 일이 없다.
- 작업이 끝났지만 그 완료를 처리할 턴이 아직 남았다.

둘을 가를 수 있는 것은 CLI뿐입니다. 그래서 CLI가 이미 갖고 있던 `session_state_changed` 메시지를 신호로 씁니다. CLI는 백그라운드 에이전트가 살아 있거나 그 완료를 아직 처리하지 않았으면 `running`을, 더 올 턴이 없을 때만 `idle`을 보냅니다.

## 전 → 후 (같은 상황: 서브에이전트가 result 바로 전에 끝남)

```
전:  CLI ──result (작업 0개)──▶ SDK ──stdin 닫음──▶ CLI ──hook 요청──▶ ✗ Stream closed
후:  CLI ──result (상태 running)──▶ SDK [열어 둠]   CLI ──hook 요청──▶ SDK ──응답──▶ CLI ──result, idle──▶ SDK ──stdin 닫음
```

## 내부 동작 순서 (새 코드)

1. **신호를 요청합니다.** `SubprocessCLITransport.connect()`가 환경 변수 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다. 호출자가 대소문자와 상관없이 이 변수를 이미 정했으면 건드리지 않습니다(`changes.diff:682-685`). 그러면 CLI는 상태 메시지에 `sdk_host_only: true` 표시를 붙여 보냅니다.
2. **상태를 기록하고 숨깁니다.** `_read_messages`가 `session_state_changed`를 받으면 `_on_session_state()`가 `_session_state`에 저장합니다. 표시(`sdk_host_only`)가 붙은 메시지는 호출자 스트림에 넘기지 않고 버립니다(`:339-345`). 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 받겠다고 한 경우에는 표시가 없으니 그대로 전달됩니다.
3. **result가 오면** 상태에 따라 갈립니다(`:378-386`).
   - `_session_state`가 `None`(상태를 안 보내는 옛 CLI)이거나 `idle`이면 `_maybe_end_run()`으로 바로 끝내려 합니다.
   - `running`이면 상한 타이머를 겁니다.
   - `_maybe_end_run()`은 지금도 `_inflight_tasks`가 비어 있을 때만 끝냅니다(`:471-477`). #1088의 기록 방식은 그대로 함께 쓰입니다.
4. **result 다음에 `idle`이 오면** 닫습니다. `_maybe_end_run()`이 `_run_ended_event.set()`을 부르고, 기다리던 `wait_for_result_and_end_input()`이 깨어나 `end_input()`을 부릅니다(`:447-449`, `:620-624`). result보다 먼저 온 `idle`은 run을 끝내지 않습니다.
5. **상한 타이머(ceiling)가 서로 기다리다 멈추는 것을 막습니다.**
   - CLI 자신의 백그라운드 대기 상한 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`는 stdin이 닫힌 **뒤에야** 셉니다.
   - 그래서 SDK가 `idle`만 기다리면, 끝나지 않는 작업이 있을 때 CLI는 stdin이 닫히기를, SDK는 `idle`을 기다리며 영원히 열려 있게 됩니다.
   - 이를 막으려고 SDK가 같은 값으로 result 뒤 타이머를 돌리고, 시간이 넘으면 run을 끝냅니다(`:495-553`). 기본은 10분이고 `0`은 무제한입니다.
   - 타이머는 메인 턴이 도는 동안과 `requires_action`(SDK가 요청에 답하는 중) 동안은 서 있습니다.
   - 추적 중인 에이전트가 있으면 끊지 않고, 그 에이전트가 끝난 뒤 처음부터 다시 셉니다.
   - 낡은 타이머가 뒤늦게 깨어나 run을 끝내지 않도록 `_run_end_ceiling_generation` 번호로 거릅니다.

그 밖에, 전에는 한 번 쓰고 마는 이벤트였는데 이제 다시 열 수 있습니다. run이 끝난 뒤 새 프롬프트나 `running`이 오면 `_reopen_run()`이 `_run_ended_event`를 새 Event로 바꿉니다(`:484-493`, `:642-646`). 그래서 `AsyncIterable` 프롬프트의 마지막 프롬프트가 앞 프롬프트의 run이 아니라 자기 run을 기다립니다. stdin이 실제로 닫힌 뒤(`_run_final`)에는 다시 열지 않습니다.

## 바뀌지 않은 것

- hooks·`can_use_tool`·SDK MCP가 없는 `query()`는 전처럼 바로 닫습니다(`_has_bidirectional_needs()`가 False).
- 상태를 안 보내는 옛 CLI에서는 #1088의 "작업 없는 첫 result에서 닫기"가 그대로입니다.
- 공개 API는 바뀌지 않았습니다.

## 주의할 점

PR 본문에 따르면 SDK에 함께 들어 있는 CLI 2.1.282는 이 변수가 생기기 전 버전입니다. 그 CLI로는 이 수정이 효과가 없고, 전처럼 첫 result에서 닫힙니다. 변수를 아는 새 CLI를 쓰면, callback이 있는 한 번짜리 실행이 백그라운드 작업 때문에 턴 사이에서 최대 10분까지 더 열려 있을 수 있습니다.

---
읽은 것: `PR.md` 전체와 `changes.diff` 중 `query.py`·`subprocess_cli.py`·`client.py` 변경, 그리고 테스트 일부(`TestStdinStaysOpenUntilIdle`, 가짜 CLI 스크립트). `test_query.py`의 나머지 테스트와 e2e 테스트 본문은 자세히 읽지 않았습니다. 줄 번호는 `changes.diff` 안의 줄입니다.