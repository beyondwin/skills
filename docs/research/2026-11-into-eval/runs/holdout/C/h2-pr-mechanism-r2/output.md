이 PR은 hooks·`can_use_tool`·SDK MCP 서버를 쓰는 `query()`에서 SDK가 CLI의 stdin을 닫는 시점을 바꿉니다. 전에는 "첫 `result`"에 닫았고, 이제는 "CLI가 `idle`이라고 알린 뒤"에 닫습니다.

**물은 것에 대한 답:** stdin을 열어두는 것 자체는 원래 하던 일입니다. CLI가 SDK에 "이 훅 실행해줘", "이 도구 허락해?"처럼 묻는 control request는 stdin으로 답을 받기 때문입니다. 이 PR에서 바뀐 것은 **언제 닫느냐**입니다. 예전 기준인 "추적 중인 백그라운드 작업이 없는 `result`"로는 아직 후속 턴이 남았는지 알 수 없었습니다. 그래서 그 답을 이미 알고 있는 CLI에게 직접 듣는 방식으로 바꿨습니다.

---

### 왜 바꿨나

- 서브에이전트가 턴의 `result` 직전에 끝나면, `result` 시점의 작업 장부(`_inflight_tasks`, #1088)는 이미 비어 있습니다. 그래서 SDK는 "다 끝났다"고 보고 stdin을 닫았습니다.
- 그런데 그 서브에이전트가 끝났다는 사실이 부모를 다시 깨워 **후속 턴**이 하나 더 돕니다. 그 턴에서 나오는 훅·권한·SDK MCP 요청은 "Stream closed"로 실패하고, 모델은 "도구가 거부됐다"고 보고합니다. (PR.md:15-17)
- 이 차이는 장부만 봐서는 구분할 수 없습니다. "끝난 작업의 후속 턴이 남음"과 "할 일 없음"이 장부에서는 똑같이 빈 집합으로 보입니다. diff의 docstring도 "No ledger can close that gap; the CLI's session state does"라고 적고 있습니다. (changes.diff:433-436)

### 예 하나: 테스트가 재현하는 장면

`test_task_settled_before_result_keeps_stdin_open_until_idle` (changes.diff:862-889)에서 CLI는 이 순서로 메시지를 보냅니다.

```
running → task_started → task_notification(끝남) → result r1 → result r2 → idle
```

| 시점 | 전 | 후 |
|---|---|---|
| `result r1` (장부 비어 있음) | **stdin 닫음** → r2 턴의 훅 실패 | state가 `running`이라 열어둠, 상한 타이머 시작 |
| `result r2` | (이미 닫힘) | 아직 `running`이라 계속 열어둠 |
| `idle` | — | **여기서 닫음** |

```
전:  CLI ──result r1──▶ Query ──(장부 비었음)──▶ stdin 닫음 ✗ (r2 턴 훅 실패)
후:  CLI ──session_state: running/idle──▶ Query ──idle 뒤에만──▶ stdin 닫음
```

### 내부 동작 순서

1. **CLI에게 상태를 보내 달라고 요청합니다.** `SubprocessCLITransport.connect()`는 caller가 대소문자 상관없이 `CLAUDE_CODE_SDK_READS_SESSION_STATE`를 직접 지정하지 않았으면 이 값을 `1`로 넣습니다. 그러면 CLI는 `session_state_changed` 메시지에 `sdk_host_only: true` 표시를 붙여 보냅니다. (changes.diff:682-685)
2. **메시지를 받으면 상태를 기록하고, SDK가 요청한 것은 숨깁니다.** `_read_messages`는 `_on_session_state(state)`를 부른 뒤, `sdk_host_only`가 붙은 메시지는 caller의 스트림으로 보내지 않고 `continue`합니다. caller가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`로 직접 켠 경우에는 표시 없이 오므로 그대로 전달됩니다. (changes.diff:339-345)
3. **`result`를 받으면 바로 끝내지 않고 상태를 봅니다.** (changes.diff:368-386)
   - state가 `None`(오래된 CLI)이거나 `idle`이면, 또는 callback이 없으면 → `_maybe_end_run()`. 장부에 작업이 남아 있으면 이때도 닫지 않습니다.
   - state가 `running`이면 → `_arm_run_end_ceiling()`, 즉 상한 타이머를 켭니다.
   - state가 `requires_action`이면(SDK가 요청에 답하는 중) → 타이머를 켜지 않고 다음 `running`을 기다립니다.
4. **`idle`을 받으면 끝냅니다.** 단, `result`를 이미 하나라도 받은 뒤여야 합니다. 첫 `result` 전에 오는 `idle`로는 끝내지 않습니다. (changes.diff:446-450) 끝낼 때는 `_run_ended_event`를 set하고, `wait_for_result_and_end_input()`이 깨어나 `transport.end_input()`으로 stdin을 닫습니다. (changes.diff:611-624)
5. **끝난 뒤 다시 일이 생기면 run을 다시 엽니다.** `idle` 뒤에 `running`/`requires_action`이 오거나 메인 스레드의 `assistant`/`stream_event`가 오면, `_reopen_run()`이 이벤트를 새것으로 바꿉니다. stdin이 이미 닫혔다면(`_run_final`) 다시 열지 않습니다. (changes.diff:398-404, 484-493)

### 상한 타이머가 왜 따로 필요한가

CLI 자체에도 백그라운드 작업을 기다리는 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 있습니다. 그런데 이 상한은 **stdin이 닫힌 뒤에야** 시간을 재기 시작합니다. SDK가 `idle`만 기다리면 서로 상대를 기다리면서 영원히 열려 있을 수 있습니다. 그래서 SDK도 같은 값으로 따로 시간을 잽니다. (changes.diff:495-503)

- **어떤 값을 쓰나:** `options.env`가 먼저이고, 없으면 상속받은 환경변수를 봅니다. 기본은 10분이고 `0`은 무제한입니다. 잘못된 값이면 기본값으로 돌아갑니다. (changes.diff:243-262)
- **언제 재나:** 턴과 턴 사이만 잽니다. 메인 턴이 진행 중일 때(`_turn_in_progress`)와 `requires_action`일 때는 타이머를 끕니다.
- **추적 중인 작업은 끊지 않습니다.** 시간이 다 돼도 장부에 작업이 남아 있으면 run을 끝내지 않습니다. 마지막 작업이 끝나면 타이머를 처음부터 다시 켭니다. (changes.diff:537-548, 333-338)
- **늦게 깨어난 타이머 처리:** 타이머를 끄거나 다시 켤 때마다 `generation` 값이 올라갑니다. 이미 깨어나던 이전 타이머는 자기 값이 현재 값과 다르면 아무것도 하지 않고 물러납니다. (changes.diff:531-535, 555-559)

### 상황별 차이

| 상황 | 전 | 후 |
|---|---|---|
| 서브에이전트가 `result` 직전에 끝남 | 첫 `result`에서 닫힘 → 후속 턴 실패 | `idle`까지 열려 있음 |
| state를 안 보내는 오래된 CLI | 첫 `result`(장부 비었을 때)에서 닫힘 | 같음 |
| hooks·callback 없음 | 바로 닫힘 | 같음 |
| `idle`이 `result` 직전에 옴 | — | 그 `result`에서 끝남 |
| `idle`이 오지 않고 계속 `running` | — | 상한 시간(기본 10분) 뒤 닫힘 |
| `AsyncIterable`로 프롬프트 여러 개 | 첫 턴 경계에서 닫힐 수 있음(알려진 한계) | 프롬프트마다 run을 다시 열고, 마지막 프롬프트의 run을 기다림 (changes.diff:642-646) |

### 바뀌지 않은 것

- **#1088 작업 장부는 그대로 남아 있습니다.** state를 보내지 않는 CLI를 위한 대비책이고, 상한 타이머가 추적 중인 작업을 끊지 못하게 막는 데도 쓰입니다.
- **공개 API는 바뀌지 않았습니다.** (PR.md:45)

### 주의할 점

- **지금 번들된 CLI에서는 효과가 없습니다.** 번들된 CLI 2.1.282는 이 변수를 모르기 때문에 예전처럼 첫 `result`에서 닫힙니다. 수정이 실제로 동작하려면 이 변수를 아는 새 CLI가 필요합니다. (PR.md:53)
- **one-shot 실행이 최대 상한 시간만큼 길어질 수 있습니다.** callback이 있는 실행은 이제 백그라운드 에이전트·제한된 모니터·MCP 작업이 남아 있는 동안 열려 있습니다. 백그라운드 셸이나 계속 도는 모니터는 CLI가 `running`에 넣지 않으므로 실행을 늘리지 않습니다. (PR.md:49-51)

### 테스트 범위

- **확인한 것:**
  - 단위 테스트 `TestStdinStaysOpenUntilIdle`, `TestRunEndCeiling`, `TestRunEndCeilingFromEnv`가 위 표의 경우를 각각 다룹니다. 상한 타이머 테스트는 asyncio와 trio 양쪽에서 돌립니다.
  - 가짜 CLI를 띄우는 subprocess 테스트(`test_run_end_subprocess.py`)도 있습니다.
  - E2E: 실제 CLI 2.1.282에서 `caller` 변형은 통과했습니다. 새 CLI처럼 메시지에 표시를 붙여 주는 shim을 끼우면 두 변형 모두 통과했습니다. 같은 shim으로 상한을 5000ms로 두었을 때 5.0초 뒤 stdin이 닫혔습니다.
- **확인하지 못한 것:** 변수를 실제로 아는 새 CLI로 돌린 `sdk` 변형은 skip됐습니다. 새 CLI와의 실제 동작은 shim으로만 확인한 셈입니다. (PR.md:91-98)

---

읽은 것: `materials/pr-1279/PR.md` 전체, `changes.diff`의 `src/` 쪽 변경 전부, `tests/test_query.py`의 테스트 이름과 대표 테스트 몇 개. E2E와 subprocess 테스트는 본문은 읽지 않고 이름만 봤습니다.