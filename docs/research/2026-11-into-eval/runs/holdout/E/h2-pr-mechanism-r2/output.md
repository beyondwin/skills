PR #1279에서 stdin을 닫는 시점을 **뼈대** 깊이로 설명할게요. CLI가 보내는 프레임이 이동하는 순서를 따라가요. CLI가 `running`을 어떻게 판정하는지는 이번 범위에서 빼요.

# PR #1279에서 stdin을 닫는 시점 · 뼈대

## 한 줄

`result`는 턴이 하나 끝났다는 뜻이지 실행 전체가 끝났다는 뜻이 아니에요. 그래서 후속 턴이 남았는지 아는 유일한 쪽인 CLI가 `idle`을 보고할 때를 stdin을 닫는 기준으로 바꿨어요. `idle`이 끝내 오지 않는 경우를 위해 턴 사이 대기 시간에 상한도 걸었어요.

## 지도

1. **H1** — SDK가 CLI 프로세스를 띄울 때 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 환경 변수로 넣어요. 그러면 CLI가 `sdk_host_only` 표시를 붙인 `session_state_changed` 프레임을 보내기 시작해요.
2. **H2** — 백그라운드 서브에이전트가 이번 턴의 `result`보다 먼저 끝나요. CLI는 그 완료를 아직 처리하지 않았기 때문에 상태를 계속 `running`으로 보고해요.
3. **H3** — 첫 `result`가 도착해요. 예전에는 여기서 stdin을 닫았어요. 이제는 상태가 `running`이면 열어 둔 채로 턴 사이 상한 타이머를 걸어요.
4. **H4** — 서브에이전트의 완료가 부모를 깨워 후속 턴이 돌아요. 이 턴에서 나오는 hook, 권한, SDK MCP 요청은 stdin으로 답을 받아요.
5. **H5** — `result` 뒤에 `idle`이 오면 stdin을 닫아요. `idle`이 오지 않으면 상한 시간이 지난 뒤에 닫아요.

```mermaid
sequenceDiagram
    participant U as 호출자 코드
    participant Q as SDK Query
    participant T as Transport
    participant C as CLI
    participant A as 백그라운드 서브에이전트
    T->>C: H1: env에 CLAUDE_CODE_SDK_READS_SESSION_STATE=1
    C-->>Q: H1: session_state_changed running (sdk_host_only, 호출자에게 안 넘김)
    C->>A: H2: 백그라운드로 실행
    A-->>C: H2: result 직전에 완료 (task_notification)
    C-->>Q: H3: 첫 result
    alt 상태 없음(옛 CLI) 또는 idle 또는 콜백 없음
        Q->>T: H3a: 추적 중인 task가 없으면 바로 end_input (예전 동작)
    else running
        Q->>Q: H3b: 열어 두고 ceiling 타이머 장전
    end
    C-->>U: H4: 후속 턴 assistant (메인 스레드) 도착, 타이머 해제
    C->>Q: H4: hook, 권한, SDK MCP control_request
    Q->>C: H4: stdin으로 응답
    C-->>Q: H4: 두 번째 result
    alt idle 도착
        C-->>Q: H5: session_state_changed idle
        Q->>T: H5: end_input, stdin 닫힘
    else 상한 시간 안에 새 턴도 idle도 없음
        Q->>T: H5a: 추적 중인 task가 없으면 end_input
    end
```

## 본문

**어디서 문제가 생겼나.** 모델에게 "서브에이전트를 백그라운드로 띄우고 바로 턴을 끝내. 끝났다는 알림이 오면 그 답을 파일에 써"라고 시킨 경우를 생각해 볼게요. 후속 턴의 `Write`가 `Stream closed`로 실패하고, 모델은 도구가 거부됐다고 보고해요. hook, `can_use_tool`, SDK MCP는 모두 같은 경로로 움직여요. CLI가 stdout으로 control_request를 보내면 SDK가 **stdin**으로 답을 써요. stdin이 닫힌 뒤에는 CLI가 물어도 답할 길이 없어요.

**H3: 예전 판정에 있던 구멍.** 예전 코드는 `result`가 올 때 `_inflight_tasks`가 비어 있으면 `_first_result_event`를 세워서 stdin을 닫았어요. `_inflight_tasks`는 #1088에서 생긴 task 장부로, `local_agent`와 `local_workflow` 타입만 기록해요. H2처럼 서브에이전트가 `result`보다 먼저 끝나면 장부는 이미 비어 있어요. 그런데 그 완료 알림은 아직 부모를 깨우기 전이에요. "끝났지만 후속 턴이 남은 상태"와 "할 일이 아무것도 없는 상태"가 장부 안에서는 똑같이 빈 집합으로 보여요. task 기록만으로 실행이 끝났는지 추론하는 방식으로는 이 둘을 가를 수 없어요. 실행의 경계는 CLI만 알고 있어요.

**H1: CLI에게 경계를 직접 물어요.** CLI는 이미 `session_state_changed` 프레임으로 상태를 보고할 수 있었어요. 백그라운드 에이전트가 살아 있거나 그 완료를 아직 처리하지 않았으면 `running`이고, 더 돌 턴이 없을 때만 `idle`이에요.
- `SubprocessCLITransport.connect()`는 `options.env`나 프로세스 환경에 `CLAUDE_CODE_SDK_READS_SESSION_STATE`가 대소문자 상관없이 이미 있으면 손대지 않아요. 없을 때만 `1`을 넣어요. 호출자가 `0`을 넣으면 이 동작을 끌 수 있어요.
- 이렇게 받은 프레임에는 `sdk_host_only: true`가 붙어 와요. `Query._read_messages`는 이 프레임으로 상태를 갱신(`_on_session_state`)한 다음 `continue`로 버려요. 그래서 호출자 스트림에는 나타나지 않아요.
- 호출자가 직접 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켰다면 표시 없는 프레임이 와요. 이건 그대로 호출자에게 넘기고, 실행 종료 판정에도 똑같이 써요.

**H3: `result`를 받았을 때의 갈림길.** `_result_received = True`, `_turn_in_progress = False`로 바꾼 다음 이 표대로 처리해요.

| `result` 시점의 `_session_state` | 콜백(hook, 권한, MCP) 있음 | 동작 |
| --- | --- | --- |
| `None` (상태를 안 보내는 옛 CLI) | 예 | `_maybe_end_run`: 추적 중인 task가 없으면 종료 (예전 동작, H3a) |
| `idle` (일부 호스트는 result 직전에 보내요) | 예 | 같은 처리로 종료 (H3a) |
| `running` | 예 | 열어 두고 `_arm_run_end_ceiling` (H3b) |
| `requires_action` | 예 | 열어 두되 타이머는 걸지 않아요. SDK가 지금 답하는 중이라서예요 |
| 무엇이든 | 아니오 | 바로 종료 (stdin이 필요 없어요) |

**H4: 후속 턴이 타이머를 멈춰요.** `parent_tool_use_id`가 `None`인 `assistant`나 `stream_event`가 오면 메인 스레드 턴이 시작된 거예요. 이때 `_turn_in_progress = True`로 바꾸고, `_reopen_run()`을 부르고, `_clear_run_end_ceiling()`으로 타이머를 해제해요. 서브에이전트가 낸 메시지(`parent_tool_use_id`가 있음)로는 타이머가 멈추지 않아요. 그 메시지들이 바로 상한으로 묶으려는 작업이라서예요. `requires_action`이 오면 타이머를 끄고, 다시 `running`이 오면 턴 사이에 한해서 타이머를 새로 걸어요(`_rearm_run_end_ceiling_between_turns`).

**H5: 실제로 닫는 경로.** `_on_session_state("idle")`은 `_result_received`가 참일 때만 `_maybe_end_run`을 불러요. 그래서 첫 `result`보다 먼저 온 `idle`은 무시해요. 턴이 시작되기 전에 `idle`이 먼저 오는 경우가 있기 때문이에요. 여기서도 #1088 장부를 한 번 더 확인해요. 추적 중인 task가 있으면 닫지 않아요. `_end_run`이 `_run_ended_event`를 세우면 `wait_for_result_and_end_input`이 깨어나요. 그다음 `_run_final = True`로 바꾸고 `transport.end_input()`을 불러요.

**H5a: 상한 타이머가 왜 따로 필요한가.** CLI에도 백그라운드 작업을 기다리는 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 있어요. 그런데 이 시계는 **stdin이 닫힌 뒤에야** 돌기 시작해요. 끝나지 않는 에이전트가 하나 있으면 이런 맞물림이 생겨요. SDK는 `idle`을 기다리며 stdin을 열어 두고, CLI는 stdin이 닫히기를 기다리며 `running`을 계속 보고해요. 그래서 SDK가 같은 변수를 `options.env`에서 먼저 찾고, 없으면 상속받은 환경에서 읽어 자기 쪽 타이머를 걸어요.
- 기본값은 600000ms(10분)이에요. `0`은 상한이 없다는 뜻이에요. 아주 큰 값은 `2**31 - 1`에서 잘라요.
- `_run_end_ceiling_generation` 카운터가 있어서, 타이머가 해제되거나 다시 걸렸는데 이미 깨어나던 sleeper는 아무것도 하지 않고 물러나요.
- 시간이 다 됐는데 추적 중인 에이전트가 아직 있으면 끊지 않아요. 그 에이전트가 끝나는 순간 타이머를 처음부터 다시 걸어요.

**`AsyncIterable` 프롬프트.** `stream_input`은 프롬프트를 하나 쓸 때마다 `_reopen_run()`을 부르고 `_result_received = False`로 되돌려요. 그래서 마지막 프롬프트는 앞 프롬프트의 실행이 아니라 자기 실행이 끝나기를 기다려요. `_reopen_run`은 `_run_final`이 서 있으면 아무것도 하지 않아요. stdin이 한 번 닫히면 다시 열리지 않아요.

**한 부분을 바꾸면 생기는 일**
- `idle`만 보고 `result`를 확인하지 않으면, 턴이 시작되기 전에 온 `idle`에 stdin이 닫혀요.
- 상한 타이머를 빼면, 끝나지 않는 백그라운드 에이전트 하나 때문에 `query()`가 영원히 끝나지 않아요.
- SDK가 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켜고 상태 프레임을 전부 숨기면, 호출자가 직접 켰을 때 받아야 할 프레임까지 사라져요. 이 PR의 초기 버전이 이 방식이었고, 그래서 바뀌었어요.
- #1212처럼 "task가 끝난 뒤 result를 하나 더 기다린다"는 SDK 쪽 추론은 평범한 포그라운드 서브에이전트 실행에서 멈출 수 있어요. 후속 턴이 남은 상태와 실행 끝을 여전히 구분하지 못해요.

**흔한 오해**
- "번들 CLI로 바로 고쳐진다": 번들된 2.1.282는 이 변수가 생기기 전 버전이에요. 상태를 보내지 않으니 예전처럼 첫 `result`에서 닫아요(H3a).
- "백그라운드 셸도 실행을 늘린다": 백그라운드 셸, 계속 도는 모니터, 오래 도는 원격 에이전트는 CLI가 `running` 보고에서 빼요. 그래서 예전처럼 `idle`에 닫혀요.
- "공개 API가 바뀌었다": 바뀐 건 내부 `Query`와 transport 환경 변수뿐이에요. TypeScript SDK와 같은 규약을 따라요.

## 지금 다루지 않은 것

- CLI가 어떤 작업을 `running`으로 셀지 정하는 내부 기준
- #1088 task 장부(`DEFERRING_TASK_TYPES`)가 처음 생긴 경위
- control_request와 control_response의 와이어 형식
- `ClaudeSDKClient`가 같은 `Query`를 쓰면서 stdin 수명을 다루는 방식
- 이 PR에서 버린 `end_user_input` 제어 요청 방식

다음: 허점, 그러니까 H5a의 상한 타이머가 아직 진행 중인 작업을 끊을 수 있는 경우와 옛 CLI의 `AsyncIterable` 한계를 표로 따져봐요.