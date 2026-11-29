PR #1279에서 stdin을 닫는 시점을 **뼈대** 깊이로 설명할게요. CLI가 stdout으로 보내는 프레임이 이동하는 순서를 따라가요.

# PR #1279의 stdin 닫는 시점 · 뼈대

## 한 줄

result는 한 턴이 끝났다는 신호일 뿐이에요. 후속 턴이 아직 남았는지는 CLI만 알기 때문에, SDK는 CLI가 알려 주는 `idle`(상한 시간 안전장치 포함)을 보고 stdin을 닫아요.

## 지도

1. **H1** — Transport가 CLI를 띄울 때 env에 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣어 상태 프레임을 요청해요. 호출자가 이 변수를 이미 정했다면(대소문자 무관) 건드리지 않아요.
2. **H2** — CLI가 `session_state_changed`(`running` / `requires_action` / `idle`)를 stdout으로 보내요. `Query._read_messages`가 그 값을 `_session_state`에 적어 두고, `sdk_host_only`가 붙은 프레임은 호출자 스트림에 넘기지 않아요.
3. **H3** — result가 도착해요. 상태가 없거나 `idle`이면 run을 끝내고(H3a), `running`이면 상한 타이머를 걸어요(H3b). `requires_action`이면 타이머를 미뤄요(H3c).
4. **H4** — 배경 에이전트의 완료가 부모를 깨워 후속 턴이 돌아요. 메인 스레드 프레임이 오면 타이머를 풀고 run을 다시 열어요. 이 턴의 hook·권한·SDK MCP 요청에는 stdin으로 답해요.
5. **H5** — result 뒤에 온 `idle`(H5a) 또는 상한 만료(H5b)가 `_run_ended_event`를 세워요. 그러면 `wait_for_result_and_end_input`이 `transport.end_input()`으로 stdin을 닫아요.

```mermaid
sequenceDiagram
    participant C as 호출자
    participant Q as Query (SDK)
    participant T as Transport
    participant L as CLI
    participant B as 배경 에이전트
    T->>L: H1: 프로세스 env에 SDK_READS_SESSION_STATE=1
    L-->>Q: H2: session_state_changed running (sdk_host_only)
    Q--xC: H2: marked 프레임은 호출자에게 안 넘김
    B-->>L: H3: 완료 알림이 result보다 먼저 도착
    L-->>Q: H3: result 1 (태스크 원장은 이미 비어 있음)
    alt H3a: 상태 없음(구 CLI) 또는 idle
        Q->>Q: H3a: 원장이 비면 run 종료
    else H3b: running
        Q->>Q: H3b: 상한 타이머 장전
    else H3c: requires_action
        Q->>Q: H3c: 장전 보류, 다음 running에서 장전
    end
    L-->>Q: H4: 후속 턴 assistant (parent_tool_use_id 없음)
    Q->>Q: H4: 턴 진행 중 표시, 타이머 해제, run 재개
    L-->>Q: H4: control_request (Write hook)
    Q->>L: H4: control_response (stdin으로)
    L-->>Q: H4: result 2
    alt H5a: result 뒤 idle
        L-->>Q: H5a: session_state_changed idle
    else H5b: 상한 만료, 추적 중인 태스크 없음
        Q->>Q: H5b: _end_run_at_ceiling
    end
    Q->>T: H5: end_input()으로 stdin 닫기
```

그림 설명: stdin을 닫을지는 result 하나가 아니라 CLI가 보고하는 상태로 정해요.

## 본문

### 어디서 막혔나

hook을 건 `query()`에서 모델이 배경 서브에이전트를 띄우고 턴을 마쳐요. 서브에이전트가 끝나면 부모가 다시 깨어나 `Write`를 호출하는데, 그 `Write`의 PreToolUse hook 요청은 "Stream closed"로 실패해요. 모델은 "도구가 거부됐다"고 보고해요. SDK가 첫 번째 result(H3)에서 이미 stdin을 닫아 버렸기 때문이에요.

### 왜 SDK 혼자서는 고칠 수 없었나

예전 규칙(#1088)은 "result가 왔고 `_inflight_tasks`가 비어 있으면 닫는다"였어요. 이 규칙은 태스크가 자기를 띄운 턴보다 오래 살아남는 흔한 경우에는 맞아요. 문제는 H3의 순서예요. 서브에이전트가 result 직전에 끝나면 `task_notification`이 먼저 와서 원장이 비고, 그다음 result가 와요. 이 시점의 원장은 두 상황을 구분하지 못해요.

- 태스크가 끝났고, 그 완료가 깨울 후속 턴이 아직 남아 있는 상황
- 정말 할 일이 없는 상황

후속 턴이 남았는지는 CLI 쪽 큐에만 있는 정보예요. SDK가 들어오는 프레임을 아무리 잘 세어도 알아낼 수 없어서, 경계 신호를 CLI에게 직접 받는 쪽으로 바꿨어요. CLI는 배경 에이전트가 살아 있거나 그 완료 처리가 남아 있는 동안 `running`을 보고하고, 더 줄 턴이 없을 때만 `idle`을 보고해요. 이 PR은 그 계약을 TypeScript SDK와 같은 방식으로 읽어요.

### 홉별 내부

**H1 — 요청은 하되 호출자 몫은 남겨 두기.** SDK는 `CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS`를 켜지 않고 별도 변수 `..._SDK_READS_SESSION_STATE`를 켜요. 그러면 CLI는 프레임에 `sdk_host_only: true`를 붙여 보내요. 이 PR의 이전 시도는 EMIT를 켜고 상태 프레임을 전부 숨겼어요. 그 방식으로는 원래 EMIT로 옵트인한 호출자도 자기 프레임을 잃어요. 표시를 나누면 "SDK가 요청한 것"과 "호출자가 요청한 것"이 섞이지 않아요. 호출자가 `CLAUDE_CODE_SDK_READS_SESSION_STATE=0`을 주면 옵트아웃돼요.

**H2 — 두 종류 프레임, 하나의 판단.** marked 프레임은 `continue`로 스트림에서 빠지고, unmarked 프레임은 호출자에게 가요. 두 종류 모두 `_on_session_state`를 거치기 때문에 run 종료 판단은 똑같이 움직여요.

**H3 — result 분기.** 코드의 숨은 판단을 그리면 이래요.

```mermaid
flowchart TD
    R["H3: result 도착"] --> S{"H3: 마지막 상태는?"}
    S -->|"없음 또는 idle"| L1{"H3a: 원장에 태스크 있음?"}
    L1 -->|"없음"| E["H5: run 종료"]
    L1 -->|"있음"| W["H4: 다음 result나 idle 대기"]
    S -->|"running"| A["H3b: 상한 장전"]
    S -->|"requires_action"| P["H3c: 장전 보류"]
    A --> X{"H5b: 만료 때 원장에 태스크 있음?"}
    X -->|"없음"| E
    X -->|"있음"| W
```

- `None`은 구형 CLI라는 뜻이에요(번들된 2.1.282 포함). 이때는 예전과 똑같이 첫 result에서 닫고, 원장이 대비책으로 남아요.
- `idle`이 result보다 **먼저** 오는 호스트도 있어요. 그래서 `idle` 직후에 온 result도 run을 끝내요.
- result보다 앞선 `idle`, 예를 들어 세션 시작 직후의 `idle`은 run을 끝내지 않아요. `_result_received`가 이 경우를 걸러요.

**H4 — 새 턴인지 판별하기.** `parent_tool_use_id`가 없는 `assistant`/`stream_event`만 메인 스레드 턴으로 봐요. 이런 프레임이 오면 `_turn_in_progress = True`로 두고, `_reopen_run()`으로 이미 세워진 Event를 새 Event로 갈아 끼우고, 타이머를 풀어요. 서브에이전트의 메시지는 새 턴으로 치지 않아요. 상한 타이머가 제한하려는 대상이 바로 그 작업이기 때문이에요.

**H5 — 상한 타이머가 필요한 이유.** 여기에 순환 대기가 숨어 있어요. CLI의 배경 작업 대기 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)은 **stdin이 닫힌 뒤에야** 시간을 재기 시작해요. SDK는 `idle`이 와야 stdin을 닫고, CLI는 stdin이 닫혀야 상한을 재요. 그래서 끝나지 않는 에이전트 하나가 `running`을 영원히 붙들 수 있어요. SDK가 같은 값(기본 10분, `0`이면 무제한)을 직접 읽어서 턴 사이의 대기에만 걸어 두는 이유가 이거예요.

- 턴이 진행 중일 때는 걸지 않아요. 걸어 두면 후속 턴 안에서 긴 도구가 돌다가 stdin이 끊겨요.
- `requires_action` 동안에는 풀어 둬요. SDK가 답을 쓰는 중에 stdin이 닫히면 안 되니까요.
- 만료됐는데 원장에 태스크가 남아 있으면 끊지 않아요. 마지막 태스크가 끝나는 순간 다시 걸어요(`_rearm_run_end_ceiling_between_turns`).
- `_run_end_ceiling_generation`은 이미 깨어나던 sleeper가 해제되거나 재장전된 뒤라면 아무것도 하지 않고 물러나게 하는 번호표예요.

**H5 이후 — 한 번 닫히면 끝.** `_run_final`이 서면 `_reopen_run()`은 더 이상 아무것도 하지 않아요. `AsyncIterable` 프롬프트는 메시지를 하나 쓸 때마다 `_reopen_run()`을 호출하고 `_result_received = False`로 되돌려요. 그래서 마지막 프롬프트는 앞선 프롬프트의 run이 아니라 자기 run이 끝나기를 기다려요.

### 한 부분을 바꾸면

| 바꾸는 것 | 결과 |
| --- | --- |
| H1의 env를 안 넣음 | `_session_state`가 계속 `None`이라 예전 버그가 그대로 돌아와요 |
| result 앞의 `idle`도 종료로 침 | 첫 턴이 돌기도 전에 stdin이 닫혀 hook이 처음부터 죽어요 |
| 턴 진행 중에도 상한을 검 | 메인 스레드 출력 없이 10분 넘게 도는 도구가 턴 도중에 끊겨요 |
| 상한을 아예 없앰 | 끝나지 않는 배경 에이전트 때문에 `query()`가 영원히 안 끝나요 |
| `_reopen_run`을 없앰 | `AsyncIterable`의 두 번째 프롬프트나 `idle` 뒤에 깨어난 작업이 닫힌 stdin을 만나요 |

### 흔한 오해

- **"result = 끝"이 아니에요.** result는 턴의 경계이고, run의 경계는 `idle`이에요.
- **모든 배경 작업이 run을 늘리지는 않아요.** 배경 shell, 지속형 monitor, 오래 도는 원격 에이전트는 CLI가 `running` 보고에서 빼요. 이런 작업만 남았다면 예전처럼 `idle`에서 닫혀요.
- **지금 번들된 CLI(2.1.282)로는 효과가 없어요.** 이 CLI는 변수가 생기기 전 버전이라 상태 프레임을 보내지 않아요. 수정이 실제로 동작하려면 변수를 아는 CLI가 필요해요.
- PR에서 버린 대안이 두 가지 있어요. `end_user_input` 제어 요청은 출시된 CLI에 없는 변경과 새 공개 API가 필요했어요. #1212는 "결과 하나 더 기다리기" 방식인데, 포그라운드 서브에이전트 run에서 멈출 수 있어요. 둘 다 "후속 턴이 남았는가"를 SDK가 추측해야 한다는 같은 벽에 막혀요.

## 지금 다루지 않은 것

- #1088의 태스크 원장 자체가 어떤 태스크 타입을 추적하는지(`DEFERRING_TASK_TYPES`)
- control_request / control_response 프로토콜이 stdin·stdout에 프레임을 싣는 방식
- stdin이 닫힌 뒤 CLI 쪽 배경 작업 대기 상한이 움직이는 방식
- `ClaudeSDKClient`의 연결 수명과 이 PR의 관계

다음: 다음 칸 — 허점에서 H5b의 상한 타이머가 어느 순서의 프레임에서 금 가는지 따져 볼게요.