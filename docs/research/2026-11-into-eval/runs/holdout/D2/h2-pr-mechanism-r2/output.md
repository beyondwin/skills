먼저 짧게 말씀드리면, PR 본문과 diff를 다 읽었고 지금 답을 정리하는 중입니다.

---

## 결론

이 PR은 stdin을 "오래" 열어두는 방향으로 바뀐 게 아닙니다. stdin을 **닫는 시점의 판단 근거**가 바뀌었습니다. 예전에는 SDK가 task 장부를 보고 "실행이 끝났다"고 추론했습니다. 이 추론으로는 결과 직전에 끝난 subagent가 깨우는 후속 턴을 구별할 수 없었습니다. 그래서 CLI가 직접 보내는 `session_state_changed`의 `idle`을 실행 종료 신호로 씁니다. 그 대신 `idle`이 영영 오지 않는 경우에 대비해 대기 상한(ceiling)을 함께 둡니다.

## 배경: 왜 stdin이 필요한가

hooks, `can_use_tool`, SDK MCP 서버를 쓰는 `query()`에서는 CLI가 SDK에 control request를 보냅니다. SDK는 그 답을 CLI 프로세스의 stdin으로 씁니다. 그래서 stdin이 닫히면 이후 요청은 "Stream closed"로 실패합니다. 모델은 이를 도구 사용이 거부된 것으로 받아들입니다(PR.md:15-17, `_has_bidirectional_needs` diff:565).

## 예전 동작과 실패 시나리오

- 예전 코드는 `result`가 왔을 때 `_inflight_tasks`가 비어 있으면 `_first_result_event.set()`을 호출했습니다(diff:353-367). `wait_for_result_and_end_input`은 이 이벤트를 기다렸다가 `end_input()`을 호출했습니다(diff:619).
- 실패하는 순서는 다음과 같습니다. 테스트 `test_task_settled_before_result_keeps_stdin_open_until_idle`가 재현합니다(diff:862-885).
  `task_started` → `task_notification`(subagent 종료) → `result` r1 → 후속 턴 → `result` r2.
  r1 시점에는 장부가 이미 비어 있습니다. 그래서 예전 코드는 r1에서 stdin을 닫았고, 후속 턴의 hook은 응답을 받지 못했습니다.
- 예전 docstring도 이 한계를 인정하고 있었습니다. "No ledger can close that gap… needs a run-boundary signal from the CLI"(diff:426-432).

## 새 동작

1. **신호 요청**: `SubprocessCLITransport.connect()`는 `process_env`에 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다. 호출자가 대소문자와 상관없이 이 변수를 이미 지정했다면 넣지 않습니다(diff:682-685). 그러면 CLI가 `sdk_host_only: true`가 붙은 `session_state_changed` 프레임을 보냅니다. ambient 환경에서 `0`으로 지정한 경우도 존중된다는 것은 테스트로 확인됩니다(diff:1626-1629). `process_env`가 어떻게 만들어지는지는 diff에 나오지 않습니다.
2. **상태 기록과 숨김**: `_read_messages`는 이 프레임을 `_on_session_state()`로 넘깁니다. `sdk_host_only`가 붙은 프레임은 `continue`로 버려서 호출자에게 보이지 않습니다(diff:339-345). 붙지 않은 프레임은 호출자가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 켠 것이므로 그대로 전달합니다.
3. **`result` 도착 시**: `_result_received = True`, `_turn_in_progress = False`로 바꾼 뒤 다음처럼 분기합니다(diff:368-386).
   - 상태가 `None`(구버전 CLI)이거나 `idle`이면, 또는 양방향 통신이 필요 없으면 `_maybe_end_run()`을 호출합니다. 구버전 CLI에서는 예전 동작과 같습니다.
   - 상태가 `running`이면 종료하지 않고 `_arm_run_end_ceiling()`을 호출합니다.
   - 상태가 `requires_action`이면 SDK가 아직 요청에 답하는 중입니다. 이때는 ceiling도 걸지 않습니다.
4. **`idle` 도착 시**: 이미 `result`를 받았다면 `_maybe_end_run()`을 호출합니다. `result`보다 먼저 온 `idle`은 무시합니다(diff:447-450). `_maybe_end_run()`은 그 시점에도 `_inflight_tasks`가 남아 있으면 종료하지 않습니다(diff:471-476). 즉 #1088에서 만든 장부는 이제 보조 안전장치 역할입니다.
5. **다시 열기**: `idle`이 아닌 상태가 오거나, 메인 스레드 턴이 시작되면 `_reopen_run()`이 이미 set된 이벤트를 새 `anyio.Event()`로 교체합니다(diff:453, 398-404, 492-493). 메인 스레드 턴은 `parent_tool_use_id is None`인 `assistant`/`stream_event`로 판단합니다. `AsyncIterable` 프롬프트도 메시지를 하나 쓸 때마다 `_reopen_run()`과 `_result_received = False`를 실행합니다(diff:644-646). 그래서 마지막 프롬프트는 앞 프롬프트의 run이 아니라 자기 run이 끝나기를 기다립니다. stdin을 닫은 뒤에는 `_run_final = True`가 되어 다시 열리지 않습니다(diff:622).
6. **Ceiling**: 이게 필요한 이유는 코드 주석에 있습니다. "The CLI's own background-wait ceiling only starts once stdin is closed"(diff:498-500). SDK는 `idle`을 기다리며 stdin을 열어두고, CLI의 자체 타이머는 stdin이 닫혀야 시작됩니다. 그래서 끝나지 않는 작업이 있으면 양쪽이 서로를 기다리며 영원히 열려 있게 됩니다. 이를 끊으려고 SDK는 `result` 이후 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` 동안 sleep하는 태스크를 띄웁니다. 기본값은 600_000ms이고, `0`이면 상한이 없습니다(diff:236-262, 531-553). 동작 세부는 다음과 같습니다.
   - `_clear_run_end_ceiling()`은 generation 값을 올립니다. 늦게 깨어난 sleeper는 자기 generation이 현재 값과 다르면 아무것도 하지 않습니다(diff:534, 556).
   - 상한이 지났어도 추적 중인 agent가 남아 있으면 끊지 않습니다. 마지막 agent가 끝나는 순간 ceiling을 다시 겁니다(diff:335-338, 537-548).
   - 턴이 진행 중일 때(`_turn_in_progress`)나 `requires_action` 중에는 ceiling을 걸지 않습니다. 즉 턴과 턴 사이의 대기 시간만 셉니다(diff:506-516).

## 판단

- PR 본문에 따르면 번들된 CLI 2.1.282는 이 변수를 모릅니다. 그래서 번들 CLI로는 상태 프레임이 오지 않고, 예전처럼 첫 `result`에서 stdin을 닫습니다(PR.md:53). 실제 효과는 이 변수를 아는 새 CLI가 나와야 생깁니다. e2e의 `sdk` 변형도 2.1.282에서는 skip되었습니다(PR.md:94). 이 주장은 PR 작성자의 것입니다. diff만으로는 CLI 쪽 동작을 확인할 수 없습니다.
- 동작이 하나 바뀝니다. 콜백을 쓰는 one-shot 실행이 background agent 때문에 턴 사이에서 최대 10분(기본값)까지 열려 있을 수 있습니다(PR.md:49-51). `query()`가 늦게 끝나는 것처럼 보일 수 있습니다. (판단)
- 구버전 CLI에서 `AsyncIterable` 프롬프트를 여러 개 쓰는 경우의 한계는 그대로 남아 있습니다(diff:605-609).

**읽은 범위**: `materials/pr-1279/PR.md` 전체, `changes.diff`의 소스 변경 전체(`query.py`, `subprocess_cli.py`, 두 `client.py`), `test_transport.py` 변경, `test_query.py`의 `TestStdinStaysOpenUntilIdle` 앞부분을 읽었습니다. `TestRunEndCeiling` 본문, e2e 테스트, `test_run_end_subprocess.py`는 테스트 이름만 확인했습니다. diff 밖의 코드(`process_env` 구성, `spawn_task`)는 읽지 않았습니다.