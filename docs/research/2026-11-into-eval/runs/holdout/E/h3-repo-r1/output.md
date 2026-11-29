query() 한 번 호출이 CLI 프로세스까지 가는 흐름을 **뼈대** 깊이로 설명할게요. 메시지가 이동하는 순서를 따라가요. 저장소 구조는 이 흐름과 따로 놀아서 맨 끝에 짧은 목록으로 붙였어요.

# query() → CLI 프로세스 흐름 · 뼈대

## 한 줄

기본 transport를 쓰면 `query()`는 `claude` CLI를 자식 프로세스로 띄워요. 그다음 stdin/stdout으로 한 줄에 JSON 하나씩(NDJSON) 주고받고, CLI가 낸 줄을 `Message` 객체로 바꿔 넘겨주는 비동기 제너레이터예요.

## 지도

1. **H1** — `query()`가 옵션을 정리해서 `InternalClient.process_query()`로 넘겨요
2. **H2** — `SubprocessCLITransport`가 CLI 바이너리를 찾아 명령줄을 만들고, stdin/stdout을 파이프로 연결해 프로세스를 띄워요
3. **H3** — `Query`가 stdout 읽기 태스크를 먼저 띄운 뒤 `initialize` 제어 요청을 stdin에 쓰고 응답을 기다려요
4. **H4** — 프롬프트를 `{"type":"user",...}` JSON 한 줄로 만들어 stdin에 써요
5. **H5** — CLI가 stdout에 쓴 줄을 하나씩 읽어요. 제어 메시지는 `Query` 안에서 처리하고, 나머지는 `Message`로 바꿔 호출한 쪽에 yield해요
6. **H6** — 실행이 끝나면 stdin을 닫고, 반복이 끝나면 프로세스와 임시 자원을 정리해요

```mermaid
sequenceDiagram
    participant U as 사용자 코드
    participant IC as query + InternalClient
    participant Q as Query
    participant T as SubprocessCLITransport
    participant C as claude CLI 프로세스
    U->>IC: H1: query(prompt, options)
    IC->>T: H2: connect()
    alt CLI를 못 찾거나 실행 실패
        T-->>U: H2a: CLINotFoundError / CLIConnectionError
    end
    T->>C: H2: open_process(claude --output-format stream-json --input-format stream-json ...)
    IC->>Q: H3: start() 후 initialize()
    Q->>T: H3: write(control_request initialize)
    T->>C: H3: stdin 한 줄
    C-->>Q: H3: stdout control_response
    IC->>T: H4: write(user 메시지 JSON + 개행)
    T->>C: H4: stdin 한 줄
    loop CLI가 줄을 낼 때마다
        C-->>T: H5: stdout NDJSON 한 줄
        T-->>Q: H5: dict로 파싱
        alt control_request (권한, 훅, SDK MCP)
            Q->>T: H5a: 콜백 실행 후 control_response 쓰기
        else 일반 메시지
            Q-->>U: H5: parse_message 후 Message yield
        end
    end
    opt 훅 / can_use_tool / SDK MCP 서버가 있음
        Q->>Q: H6a: result 뒤 idle이 올 때까지 stdin 유지
    end
    Q->>T: H6: end_input()으로 stdin 닫기
    U->>Q: H6: 반복 종료 시 close()
    Q->>T: H6: transport.close()로 프로세스 정리
```

## 본문

보통 이런 데서 막혀요. `async for` 중간에 `break`하면 `claude` 프로세스가 남는 건 아닌지 걱정되고, 훅을 하나 붙였더니 `ResultMessage`가 왔는데도 반복이 바로 안 끝나요. 둘 다 원인은 한 가지예요. `query()`는 "단발 호출"이라고 소개되지만, 안에서는 항상 양방향 스트리밍 세션을 열어요.

경로는 `materials/claude-agent-sdk-python/src/claude_agent_sdk/` 기준이에요.

**H1 — 조립**
- `query.py:124`: `options`가 없으면 `ClaudeAgentOptions()`를 쓰고, 매번 `InternalClient`를 새로 만들어요. 그래서 호출 사이에 상태가 남지 않아요.
- `_internal/client.py:44`: 프로세스를 띄우기 전에 `session_store` 옵션 조합을 먼저 검증해요.
- `resume`과 `session_store`를 같이 쓰면 저장소에서 세션을 읽어 임시 `CLAUDE_CONFIG_DIR`에 풀어 둬요(`materialize_resume_session`).
- `can_use_tool`이 있으면 `permission_prompt_tool_name="stdio"`로 바꾼 사본을 만들어요(`types.py:2383`). 그래야 CLI가 권한 질문을 제어 프로토콜로 보내요. 둘을 같이 지정하면 `ValueError`가 나요.

**H2 — 프로세스 띄우기** (`_internal/transport/subprocess_cli.py`)
- `_find_cli()`(272)는 이 순서로 찾아요: 휠에 들어 있는 CLI → `which claude` → `~/.npm-global/bin`, `~/.claude/local` 같은 알려진 경로. 모두 실패하면 H2a로 빠져요.
- `_build_command()`는 `--output-format stream-json --verbose`로 시작해(523) 항상 `--input-format stream-json`으로 끝나요(742). 옵션 대부분(model, cwd, 권한 모드, 도구 목록)은 여기서 CLI 플래그가 돼요.
- 환경 변수(764~823):
  - `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣어요.
  - 부모의 `CLAUDECODE`는 지워요. 그래서 Claude Code 안에서 SDK를 돌려도 자식이 자기를 중첩 세션으로 착각하지 않아요.
  - OTEL `traceparent`가 있으면 전달해요.
- `anyio.open_process(stdin=PIPE, stdout=PIPE)`(828)로 띄워요. stderr는 `stderr` 콜백을 등록했을 때만 파이프로 받아요.

**H3 — 핸드셰이크** (`_internal/query.py`)
- `Query`는 문자열 프롬프트여도 `is_streaming_mode=True`로 만들어져요(`_internal/client.py:142`).
- `start()`가 `_read_messages`를 먼저 띄워요. 그다음 `initialize()`가 요청을 써요. 순서가 반대면 응답을 읽을 주체가 없어서 기다리다 끝나요.
- 훅 콜백은 Python 함수라 CLI로 보낼 수 없어요. 그래서 `hook_0`, `hook_1` 같은 ID만 보내고 함수는 `hook_callbacks`에 남겨 둬요(358).
- `agents`, `skills`, `excludeDynamicSections`도 이 요청에 같이 실려요.
- 응답은 `request_id`별 `anyio.Event`로 짝을 맞춰요. 타임아웃은 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`이고, 아무리 작게 잡아도 60초 밑으로는 안 내려가요.

**H4 — 프롬프트**
- 문자열이면 user 메시지 한 줄을 쓰고 바로 `wait_for_result_and_end_input()`를 백그라운드 태스크로 걸어요.
- `AsyncIterable`이면 `stream_input()` 태스크가 하나씩 꺼내 써요.
- 모든 쓰기는 `_write_lock` 안에서 해요. 사용자 메시지와 control_response가 한 줄에 섞이지 않게 하려는 거예요.

**H5 — 읽기와 분기**
- `_LineFramer`가 64KiB 단위 청크를 줄로 잘라요. 한 줄이 `max_buffer_size`를 넘으면 `SDKJSONDecodeError`가 나요.
- `_read_messages`(442)는 `type`으로 갈라요.
  - `control_response`: 기다리던 쪽을 깨워요(H3 응답이 여기서 와요).
  - `control_request`: `can_use_tool`, `hook_callback`, `mcp_message`를 별도 태스크로 처리하고 답을 stdin에 써요(H5a).
  - `control_cancel_request`: 처리 중인 그 태스크를 취소해요.
  - `transcript_mirror`: SessionStore 배처로만 보내고 호출한 쪽에는 안 보여요.
  - 그 밖의 메시지: 메모리 스트림을 거쳐 `parse_message()`가 `AssistantMessage`, `ResultMessage` 같은 타입으로 바꿔요. 모르는 type이면 `None`이 돼서 조용히 건너뛰어요.

**H6 — 닫기** (아래 순서도)
- `_has_bidirectional_needs()`(1096)가 거짓이면 프롬프트를 쓴 직후 stdin을 닫아요. CLI는 입력이 끝난 걸 알아도 그 턴은 끝까지 처리해요.
- 참이면 CLI가 나중에 권한이나 훅 질문을 보낼 수 있어서 stdin을 열어 둬요. 이게 첫 문단에서 말한, 훅을 붙이면 반복이 바로 안 끝나는 이유예요.
- stdout이 EOF가 되면 `process.wait()`로 종료 코드를 봐요. 0이 아니면 `ProcessError`가 나요. 직전 `result`가 `is_error`였으면 대신 그 내용을 담은 `ResultError`로 바꿔 올려요(575).
- `break`해도 안전해요. `process_query`의 `finally`(`_internal/client.py:58`)가 순서대로 정리해요.
  1. 안쪽 제너레이터를 `aclose()`해서 `Query.close()`를 실행해요. 이 단계는 취소에서 보호(shield)돼요.
  2. 자식 태스크, MCP 브리지, 읽기 태스크를 정리하고 `transport.close()`로 프로세스를 끝내요.
  3. 마지막으로 `.credentials.json`이 든 임시 디렉터리를 지워요. 프로세스가 아직 그 디렉터리를 읽는 중에 지워지는 일이 없도록 이 순서를 지켜요.

```mermaid
flowchart TD
    A["H6: 프롬프트 쓰기 끝"] --> B{"H6: 훅 / can_use_tool / SDK MCP 있음?"}
    B -- "아니오" --> E["H6: 즉시 stdin 닫기"]
    B -- "예" --> C["H6a: result 프레임 대기"]
    C --> D{"H6a: 세션 상태가 idle, 또는 상태 보고 없음?"}
    D -- "예" --> E
    D -- "아니오, running" --> F["H6a: 턴 사이 상한 시계 (기본 10분)"]
    F -- "새 턴 시작" --> C
    F -- "상한 도달" --> E
```

**한 군데를 바꾸면**
- `transport=`를 직접 넘기면 H2가 통째로 바뀌어요. 그러면 CLI 플래그로 가던 옵션은 적용되지 않고, store 기반 resume도 건너뛰어요. H3 이후는 그대로예요.
- `ClaudeSDKClient`도 같은 `Query`와 `SubprocessCLITransport`를 써요. 차이는 H4와 H6을 사용자가 직접 쥔다는 점이에요(언제 보내고 언제 닫을지).

**자주 하는 착각**
- "`query()`는 비스트리밍이다": 프로토콜은 항상 stream-json 양방향이에요. 단방향인 건 공개 API의 사용 모양뿐이에요.
- "`ResultMessage`가 오면 프로세스도 끝났다": result는 한 턴의 끝이에요. 백그라운드 에이전트가 있으면 다음 턴이 이어질 수 있어요(H6a).
- "stderr를 안 받으면 오류를 못 본다": 실패 내용은 대부분 `result`의 `is_error`로 와서 `ResultError`에 실려요. stderr 파이프는 콜백을 줬을 때만 열려요.

## 지금 다루지 않은 것

CLI 프로세스 안에서 일어나는 모델 호출과 도구 실행은 이 저장소 밖의 일이라 다루지 않았어요. 그 밖에 따로 볼 만한 조각은 이래요:
- `create_sdk_mcp_server`로 만든 프로세스 내 MCP 서버가 `mcp_message`를 처리하는 방식(`sdk_mcp_bridge.py`)
- SessionStore 미러링과 resume을 위한 재료화(`session_resume.py`, `transcript_mirror_batcher.py`)
- 세션 목록과 수정 API(`sessions.py`, `session_mutations.py`)

다음: 흐린 홉 하나. H5a에서 `can_use_tool` 요청 하나가 들어와 답이 나갈 때까지를 따라가 볼 수 있어요.

---

**저장소 구조 (짧은 목록)**
- `query.py`: 단발 공개 진입점
- `client.py`: `ClaudeSDKClient`. 양방향 세션 진입점이고 같은 내부 부품을 써요
- `types.py`: `ClaudeAgentOptions`, Message 타입, 훅과 권한 타입
- `_internal/client.py`: `InternalClient`. `query()`용 조립과 정리를 맡아요
- `_internal/query.py`: `Query`. 제어 프로토콜 라우터이자 실행 종료 판정
- `_internal/transport/`: `Transport` 추상과 `subprocess_cli.py` 구현
- `_internal/message_parser.py`: dict를 타입이 있는 메시지로 바꿔요
- `__init__.py`: 공개 export. 여기에 `tool`과 `create_sdk_mcp_server`도 들어 있어요
- `_errors.py`: `CLINotFoundError`, `CLIConnectionError`, `ProcessError`, `ResultError` 같은 예외
- 저장소 루트: `tests/`(단위 테스트), `e2e-tests/`(실제 CLI 대상), `examples/`