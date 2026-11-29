## 결론

이 SDK는 Anthropic API를 직접 호출하지 않습니다. `claude` CLI를 자식 프로세스로 띄우고, stdin/stdout으로 NDJSON(한 줄에 JSON 하나)을 주고받는 래퍼입니다. `query()`는 문서상 "단방향 one-shot"이라고 되어 있습니다. 하지만 내부에서는 항상 양방향 스트리밍 모드로 돌고, `control_request`/`control_response`라는 별도 메시지 계층(control protocol)으로 CLI와 대화합니다. 프롬프트는 argv로 넘기지 않습니다. initialize 핸드셰이크가 끝난 뒤 stdin에 씁니다.

## 계층 구조

| 계층 | 파일 | 역할 |
|---|---|---|
| 공개 API | `query.py`, `client.py`(`ClaudeSDKClient`), `types.py`, `__init__.py`(`tool`, `create_sdk_mcp_server`) | 진입점, 옵션과 메시지 타입, 프로세스 안에서 도는 MCP 서버 정의 |
| 조립 | `_internal/client.py` `InternalClient` | `query()` 전용 glue. Transport와 Query를 만들고 순서를 잡음 |
| 제어 프로토콜 | `_internal/query.py` `Query` | 메시지 라우팅, initialize, CLI가 거꾸로 보내는 요청(권한, hook, MCP) 처리, stdin을 닫을 시점 결정 |
| 전송 | `_internal/transport/__init__.py` `Transport`(ABC), `subprocess_cli.py` | CLI 탐색, argv와 env 구성, 프로세스 생명주기, 줄 단위 framing |
| 파싱 | `_internal/message_parser.py` | dict를 타입 있는 `Message`로 변환 |
| 부가 기능 | `sdk_mcp_bridge.py`, `session_*.py`, `transcript_mirror_batcher.py` | in-process MCP, 세션 저장소와 resume |

`ClaudeSDKClient._connect_inner`(`client.py:141-258`)는 `InternalClient._process_query_inner`와 거의 같은 조립 코드를 따로 갖고 있습니다. 두 진입점은 같은 `Query`와 `SubprocessCLITransport`를 공유하고, 차이는 stdin을 언제 닫느냐입니다.

## `query(prompt="...")` 한 번의 흐름

1. **진입.** `options`가 None이면 `ClaudeAgentOptions()`를 만들고 `InternalClient().process_query()`에 위임합니다 (`query.py:124-132`).
2. **사전 검증과 resume 준비.** `validate_session_store_options`로 잘못된 옵션 조합을 프로세스를 띄우기 전에 거릅니다 (`_internal/client.py:44`). `session_store` resume이면 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다 (`:51-53`). `finally`에서 inner generator를 먼저 `aclose()`해 프로세스를 끝내고, 그다음에 임시 디렉터리(`.credentials.json` 사본 포함)를 지웁니다 (`:58-71`). PEP 533 때문에 `async for`가 iterator를 자동으로 닫지 않아서 순서를 명시한 것입니다.
3. **권한 옵션 정리.** `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꾼 사본을 만듭니다 (`types.py:2397-2406`). CLI가 권한 질문을 stdout의 control request로 보내게 하려는 설정입니다.
4. **CLI 찾기.** `SubprocessCLITransport.connect()`가 `_find_cli()`를 스레드에서 실행합니다 (`subprocess_cli.py:752`). 순서는 다음과 같습니다.
   - 패키지에 번들된 `_bundled/claude` (`:337`)
   - `shutil.which("claude")`
   - 고정 후보 경로 목록 (`:294-301`)

   Windows에서는 `.bat`/`.cmd`를 거부합니다. cmd.exe 인자 인젝션(BatBadBut) 때문입니다 (`:394-426`).
5. **argv 만들기.** `_build_command()`는 `[cli, "--output-format", "stream-json", "--verbose"]`로 시작합니다 (`:523`). 옵션을 플래그로 펼치고, 마지막에 항상 `--input-format stream-json`을 붙입니다 (`:742`).
   - `--resume=`처럼 등호 형식을 쓰는 이유는 `-`로 시작하는 값이 별도 플래그로 해석되는 인젝션을 막기 위해서입니다 (`:591-604`).
   - agents는 argv로 보내지 않고 initialize로 보냅니다 (`:675-676`).
6. **env를 만들고 spawn.**
   - 부모의 `CLAUDECODE`를 제거하고, `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다 (`:764-770`).
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`로 세션 상태 프레임을 요청합니다 (`:813-816`).
   - `anyio.open_process(stdin=PIPE, stdout=PIPE)`로 프로세스를 띄웁니다. stderr는 콜백이 있을 때만 pipe로 받습니다 (`:826-836`).
   - 자식 프로세스는 `_ACTIVE_CHILDREN`에 등록됩니다. 부모가 죽으면 `atexit`이 SIGTERM을 보냅니다 (`:72-82`, `:837`).
7. **Query 생성과 읽기 루프 시작.** `Query(is_streaming_mode=True, ...)`를 만듭니다 (`_internal/client.py:140-156`). `query.start()`는 `_read_messages()`를 백그라운드 task로 띄웁니다 (`_internal/query.py:419-422`). 이 루프는 transport가 내보내는 dict를 종류별로 나눕니다 (`:442-560`).
   - `control_response`: 기다리던 요청의 `anyio.Event`를 깨웁니다.
   - `control_request`: `_handle_control_request`로 보냅니다. 처리하는 요청은 `can_use_tool`, `hook_callback`, `mcp_message`입니다 (`:631-759`).
   - `transcript_mirror`, 그리고 `sdk_host_only` 표시가 붙은 `session_state_changed`: 사용자 스트림에 넣지 않고 소비합니다.
   - 나머지: 크기 100짜리 메모리 스트림에 넣습니다 (`:259-261`).
8. **initialize 핸드셰이크.** hook 콜백마다 `hook_0`, `hook_1`… 같은 ID를 붙여 등록하고, agents와 skills 등을 담은 `{"subtype": "initialize"}`를 보냅니다 (`:339-395`). `_send_control_request`는 `req_{n}_{hex}` ID로 한 줄을 쓰고, 응답 Event를 timeout까지 기다립니다 (`:761-806`). timeout은 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`(기본 60000ms)에서 오고, 60초보다 짧게 잡을 수 없습니다 (`_internal/client.py:132-135`).
9. **프롬프트 쓰기.** `{"type":"user","session_id":"","message":{...}}` 한 줄을 stdin에 씁니다 (`_internal/client.py:184-197`). `write()`는 `_write_lock`을 잡고 씁니다. 그래서 control response와 동시에 써도 한 줄 안에서 섞이지 않습니다 (`subprocess_cli.py:1018-1042`).
10. **stdin을 닫을 시점.** `wait_for_result_and_end_input()`이 결정합니다 (`_internal/query.py:1108-1146`).
    - SDK MCP 서버, hooks, `can_use_tool`이 모두 없으면 바로 `end_input()`을 호출합니다 (`_has_bidirectional_needs`, `:1096-1106`).
    - 하나라도 있으면 run이 끝날 때까지 stdin을 열어 둡니다. CLI가 나중에 권한이나 hook 질문을 보낼 수 있기 때문입니다. 끝났다는 판단은 `result` 이후의 `idle` 상태, 또는 추적 중인 background agent가 없을 때입니다. 다음 턴 없이 기다리는 시간은 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`(기본 600000ms, `:62`)로 제한합니다.
11. **stdout 읽기.** `_read_messages_impl`에서 처리합니다 (`subprocess_cli.py:1056-1118`).
    - `_LineFramer`가 64KiB 단위 chunk를 줄로 다시 조립합니다 (`:177-210`).
    - `{`로 시작하지 않는 줄(`[SandboxDebug]` 등)은 건너뜁니다 (`:213-235`).
    - 한 메시지가 `max_buffer_size`(기본 1MB, `:42`)를 넘으면 에러를 냅니다.
    - 첫 `system/init` 메시지로 CLI 버전을 확인합니다 (`:1153`).
    - EOF 뒤 종료 코드가 0이 아니면 `ProcessError`를 냅니다 (`:1112-1118`). 직전 `result`가 `is_error`였다면 Query가 이를 내용 있는 `ResultError`로 바꿉니다 (`_internal/query.py:575-585`).
12. **사용자에게 yield.** `receive_messages()`는 `end`/`error` sentinel을 처리합니다 (`:1190-1202`). `parse_message()`가 dict를 `AssistantMessage`, `ResultMessage` 같은 타입으로 바꾸고, 모르는 type은 None으로 건너뜁니다 (`message_parser.py:397-401`). 새 CLI가 옛 SDK를 깨뜨리지 않게 하려는 처리입니다.
13. **정리.** `query.close()`는 shield된 scope에서 child task, MCP bridge, 읽기 task를 차례로 정리하고 `transport.close()`를 부릅니다 (`_internal/query.py:1204-1262`). transport는 이렇게 단계적으로 끕니다 (`subprocess_cli.py:949-1010`).
    - stdin을 닫고 5초 기다립니다. CLI가 세션 파일을 flush할 시간을 주려는 것으로, #625에서 마지막 메시지가 유실된 문제 때문입니다.
    - 그래도 살아 있으면 `terminate()` 후 5초를 기다립니다.
    - 그래도 살아 있으면 `kill()`합니다.

## 판단

- `query()` docstring에는 "No interrupts / Stateless"라고 되어 있지만 내부는 `ClaudeSDKClient`와 같은 양방향 프로토콜입니다. 차이는 API 표면과 stdin 수명뿐입니다. 그래서 hooks나 `can_use_tool`을 넣으면 `query()`도 프로세스를 오래 붙잡을 수 있습니다(최대 ceiling까지). (판단)
- 주석에 "matching TypeScript SDK"가 반복되고, `client.py`와 `_internal/client.py`에 조립 로직이 중복되어 있습니다. 한쪽만 고치면 동작이 갈라질 위험이 있습니다. 실제로 `session_id`가 한쪽은 `""`(`_internal/client.py:186`), 다른 쪽은 `"default"`(`client.py:252`)로 이미 다릅니다. (판단)
- custom `transport=`를 넘기면 `options`의 CLI 플래그(model, cwd, permission_mode 등)는 적용되지 않습니다. store 기반 resume도 건너뜁니다 (`query.py:63-70`, `_internal/client.py:51-53`).
- `_internal/client.py:132-133`은 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`를 `int()`로 바로 변환합니다. 그래서 값이 숫자가 아니면 `ValueError`가 납니다. `client.py:178-179`도 마찬가지입니다. (추정, 테스트로 확인하지는 않았습니다)

**읽은 범위:** `query.py`, `_internal/client.py`, `_internal/query.py`, `_internal/transport/__init__.py`, `_internal/transport/subprocess_cli.py`는 전체를 읽었습니다. `client.py`는 `connect`/`_connect_inner`(93-262행), `message_parser.py`는 앞부분과 fallback, `types.py`는 `_configure_can_use_tool` 부근, 그리고 저장소의 `CLAUDE.md`를 읽었습니다. `sessions.py`, `session_*.py`, `sdk_mcp_bridge.py` 내부, `types.py` 나머지, tests, examples는 읽지 않았습니다.