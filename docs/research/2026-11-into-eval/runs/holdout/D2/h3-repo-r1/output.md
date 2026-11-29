Repo 읽기는 끝났습니다. 진입점에서 CLI subprocess까지 호출 경로를 따라가 봤고, 아래에 정리했습니다.

## 결론

이 SDK는 Claude Code CLI(`claude` 바이너리)를 subprocess로 띄웁니다. 그리고 stdin/stdout 위에서 NDJSON(한 줄에 JSON 하나)을 주고받는 얇은 래퍼입니다. 층은 세 개입니다.

- **공개 API**: `query()`, `ClaudeSDKClient`
- **제어 프로토콜 층**: `Query`
- **바이트 운반 층**: `Transport`, 그리고 그 구현체 `SubprocessCLITransport`

`query()`는 사용자에게 "단방향"으로 보입니다. 하지만 내부에서는 항상 양방향 streaming 모드로 CLI와 핸드셰이크합니다. 그래서 hooks, 권한 콜백, in-process MCP 서버가 동작할 수 있습니다.

## 아키텍처: 누가 무엇을 맡는가

경로는 `materials/claude-agent-sdk-python/src/claude_agent_sdk/` 기준입니다.

| 모듈 | 책임 |
|---|---|
| `query.py`, `client.py` | 공개 진입점입니다. `query()`는 일회성 호출이고, `ClaudeSDKClient`는 연결을 유지하는 대화형입니다. |
| `_internal/client.py` `InternalClient` | `query()` 전용 오케스트레이터입니다. transport와 `Query`를 조립하고 정리 순서를 보장합니다. |
| `_internal/query.py` `Query` | 제어 프로토콜을 맡습니다. 요청/응답 매칭, 콜백 디스패치, 메시지 라우팅, 종료 시점 판단을 합니다. |
| `_internal/transport/__init__.py` `Transport` | `connect/write/read_messages/close/end_input/is_ready`를 정의하는 ABC입니다. 원격 연결 같은 custom transport용으로 공개돼 있습니다. 다만 docstring에 "언제든 바뀔 수 있다"는 경고가 있습니다(`:11-14`). |
| `_internal/transport/subprocess_cli.py` | CLI 탐색, argv/env 구성, 프로세스 spawn, 줄 단위 framing, 종료 escalation을 합니다. |
| `_internal/message_parser.py` | raw dict를 `AssistantMessage`, `ResultMessage` 같은 타입 객체로 바꿉니다. |
| `_internal/sdk_mcp_bridge.py` | CLI가 보낸 JSON-RPC를 Python 프로세스 안의 MCP 서버로 넘깁니다. |
| `_internal/session_*.py` | `session_store` 기반 resume과 transcript mirroring을 처리합니다. 이번에 읽지 않았습니다. |
| `types.py` | `ClaudeAgentOptions`와 메시지 타입을 정의합니다. |

`ClaudeSDKClient._connect_inner`(`client.py:141-258`)도 같은 `SubprocessCLITransport`와 `Query`를 똑같이 조립합니다. 즉 두 진입점의 차이는 하위 층이 아닙니다. 차이는 **stdin을 언제 닫느냐**입니다.

## `query(prompt="...")` 한 번의 흐름

### 준비 단계

1. **진입.** `options`가 없으면 `ClaudeAgentOptions()`를 만듭니다. 그다음 `InternalClient().process_query()`를 그대로 yield합니다(`query.py:124-132`).

2. **사전 검증과 resume 준비.**
   - `validate_session_store_options`가 잘못된 옵션 조합을 프로세스를 띄우기 전에 거릅니다.
   - `materialize_resume_session`은 custom transport가 없을 때만 호출됩니다(`_internal/client.py:44-53`). 주석에 따르면 `resume`/`continue`를 `session_store`와 함께 쓸 때 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 두는 단계입니다.
   - `finally`의 순서가 의도적입니다. 먼저 `inner.aclose()`로 subprocess를 끝냅니다. 그다음에 `.credentials.json` 사본이 든 임시 디렉터리를 지웁니다(`:56-71`).

3. **권한 콜백을 stdio로 연결.** `can_use_tool`이 있으면 `_configure_can_use_tool`이 옵션 사본에 `permission_prompt_tool_name="stdio"`를 넣습니다(`types.py:2397-2406`). 이 값은 나중에 `--permission-prompt-tool stdio` 플래그가 됩니다(`subprocess_cli.py:580-583`). CLI가 권한을 물을 때 터미널 대신 제어 프로토콜을 쓰게 하는 장치입니다.

### CLI 프로세스 띄우기 (`SubprocessCLITransport.connect`, `subprocess_cli.py:746-870`)

4. **CLI 찾기.** `_find_cli`는 세 곳을 차례로 봅니다(`:272-305`).
   - 패키지 안의 `_bundled/claude`
   - `shutil.which("claude")`
   - `~/.npm-global/bin/claude` 같은 고정 경로 목록

   Windows에서는 `.bat`/`.cmd`를 실행하지 않습니다. 인자가 cmd.exe를 거치면 명령이 주입될 수 있기 때문입니다(`:394-426`, BatBadBut 대응).

5. **argv 만들기.** `_build_command`(`:519-744`)는 `[cli, "--output-format", "stream-json", "--verbose"]`로 시작하고, 끝에는 항상 `--input-format stream-json`을 붙입니다. 눈여겨볼 규칙은 다음과 같습니다.
   - `system_prompt`가 `None`이면 `--system-prompt ""`를 넘깁니다(`:525-526`). 즉 기본값이 "Claude Code 기본 프롬프트"가 아닙니다.
   - `agents`는 CLI 플래그로 넘기지 않습니다. initialize 요청으로 보냅니다(`:675-676`).
   - `type: "sdk"` MCP 서버는 Python 객체 `instance` 필드를 빼고 `--mcp-config` JSON에 넣습니다(`:616-638`).
   - `--resume=값`처럼 `=` 형태를 씁니다. `-`로 시작하는 값이 다른 플래그로 해석되는 injection을 막기 위해서입니다(`:591-598`).

6. **env 만들고 spawn.**
   - 부모 env에서 `CLAUDECODE`를 뺍니다. 그다음 `CLAUDE_CODE_ENTRYPOINT=sdk-py`를 넣고, 그 위에 `options.env`를 덮고, 마지막에 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다(`:764-770`).
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`도 기본으로 넣습니다(`:813-816`). 이 값은 10단계의 종료 판단에 쓰입니다.
   - `anyio.open_process`로 stdin과 stdout을 PIPE로 엽니다. stderr는 `options.stderr` 콜백이 있을 때만 PIPE로 엽니다(`:826-836`).
   - 띄운 프로세스는 `_ACTIVE_CHILDREN`에 등록합니다. 그러면 파이썬이 죽어도 `atexit`이 SIGTERM을 보냅니다(`:72-82`, `:837`).

### 핸드셰이크와 대화

7. **`Query` 생성과 읽기 루프 시작.**
   - `is_streaming_mode=True`가 고정값입니다(`_internal/client.py:140-156`).
   - initialize timeout은 `max(CLAUDE_CODE_STREAM_CLOSE_TIMEOUT/1000, 60)`초입니다(`:132-135`).
   - `query.start()`가 `_read_messages`를 백그라운드 task로 띄웁니다(`_internal/query.py:419-422`).
   - 이 루프 아래에서 transport가 stdout chunk를 `_LineFramer`로 줄 단위로 다시 조립합니다(`subprocess_cli.py:1056-1083`). 한 메시지가 `max_buffer_size`(기본 1MB, `:42`)를 넘으면 에러를 냅니다. `{`로 시작하지 않는 줄은 버립니다(`:213-235`).

8. **메시지 라우팅.** `_read_messages`(`_internal/query.py:442-560`)는 `type`을 보고 메시지를 나눕니다.
   - `control_response`: 기다리던 요청의 `anyio.Event`를 깨웁니다.
   - `control_request`: 핸들러 task를 띄웁니다.
   - `control_cancel_request`: 해당 핸들러를 취소합니다.
   - `transcript_mirror`: batcher로 보냅니다.
   - 나머지: 버퍼 100짜리 memory stream으로 보냅니다(`:259-261`).

   제어 메시지는 사용자에게 보이지 않습니다.

9. **initialize 요청.** `initialize()`(`:339-417`)는 hook 콜백마다 `hook_0`, `hook_1` 같은 ID를 매겨 `hook_callbacks`에 저장합니다. 그리고 `{"subtype": "initialize", "hooks": ..., "agents": ..., "skills": ...}`를 보냅니다. 전송은 `_send_control_request`(`:761-806`)가 맡습니다.
   - `req_{n}_{random hex}` ID를 붙여 stdin에 한 줄로 씁니다.
   - `fail_after(timeout)` 안에 응답 Event를 기다립니다.

10. **프롬프트 전송과 콜백 처리.**
    - initialize가 끝난 뒤에야 문자열 프롬프트를 `{"type": "user", "message": {"role": "user", "content": prompt}, ...}` 한 줄로 stdin에 씁니다(`_internal/client.py:181-197`).
    - 이어서 `wait_for_result_and_end_input` task를 띄웁니다.
    - 모델이 도구를 쓰는 동안 CLI는 `can_use_tool`, `hook_callback`, `mcp_message` 제어 요청을 stdout으로 보냅니다. `_handle_control_request`(`_internal/query.py:631-759`)가 사용자 콜백이나 `SdkMcpBridge`를 호출하고, 결과를 `control_response`로 stdin에 돌려줍니다.

### 종료

11. **stdin을 언제 닫는가.**
    - `_has_bidirectional_needs()`가 False면 바로 닫습니다. 이 값은 SDK MCP 서버, hooks, `can_use_tool` 중 하나라도 있으면 True입니다.
    - True면 run이 끝날 때까지 기다립니다(`:1096-1146`). "run이 끝났다"는 기준은 이렇습니다.
      - `result`가 왔고, CLI가 `session_state_changed: idle`을 보냈을 때
      - 상태를 보고하지 않는 구버전 CLI라면, 진행 중인 background task가 없는 상태에서 `result`가 왔을 때
    - 이유는 주석에 있습니다(#1088, #1190). `result`는 턴 하나의 끝일 뿐입니다. background agent의 다음 턴도 stdin으로 콜백 응답을 받아야 합니다.
    - 대기에는 상한이 있습니다. `result` 이후 새 턴 없이 CLI가 계속 `running`이면 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`(기본 600000ms, `:62`)가 지난 뒤 끝냅니다.

12. **CLI 종료와 에러 변환.**
    - stdout EOF가 오면 transport가 `process.wait()`로 종료 코드를 봅니다. 0이 아니면 `ProcessError`를 냅니다(`subprocess_cli.py:1105-1118`).
    - 마지막 `result`가 `is_error`였다면, `Query`가 이 에러를 결과 내용을 담은 `ResultError`로 바꿉니다(`_internal/query.py:566-585`).
    - 끝으로 `{"type": "end"}` sentinel을 넣습니다(`:627-629`).

13. **사용자에게 전달하고 정리.**
    - `receive_messages`에서 나온 dict는 `parse_message`를 거칩니다. 모르는 type은 `None`이 되어 조용히 건너뜁니다(`_internal/client.py:204-207`, `message_parser.py:400-401`).
    - `finally`에서 shield된 `query.close()`가 `transport.close()`를 부릅니다(`subprocess_cli.py:917-1016`). 순서는 stdin 닫기 → 5초 대기 → `terminate()` → 5초 대기 → `kill()`입니다.
    - 바로 kill하지 않는 이유는 CLI가 세션 파일을 다 쓸 시간을 주기 위해서입니다. 마지막 assistant 메시지가 유실된 이슈가 있었습니다(#625).

## 판단

- **설계 의도.** 문자열 한 줄을 보낼 때도 streaming 모드와 initialize를 강제합니다. 주석은 이유를 "TypeScript SDK와 맞추고, agents 같은 큰 설정을 argv 대신 stdin으로 보내기 위해서"라고 밝힙니다(`subprocess_cli.py:247-248`, `_internal/client.py:137-139`).
- **대가.** `query()`도 내부적으로 양방향 세션입니다. 그래서 종료 판단(11단계)이 이 코드에서 가장 복잡한 부분입니다. hooks나 `can_use_tool`을 붙이면 CLI가 `running`을 유지하는 동안 `query()`가 최대 ceiling(기본 10분)까지 열려 있을 수 있습니다.
- **custom transport의 한계.** `transport=`를 넘기면 `_build_command`가 실행되지 않습니다. 그래서 `model`, `cwd`, `permission_mode` 같은 CLI 플래그 계열 옵션이 적용되지 않습니다. initialize로 가는 설정(hooks, agents 등)만 전달됩니다(`query.py:63-70`).

**읽은 범위:** `query.py`, `client.py`(connect~query 부분), `_internal/client.py`, `_internal/query.py`(초기화·라우팅·제어 요청·종료 부분), `_internal/transport/__init__.py`, `_internal/transport/subprocess_cli.py` 전체, `message_parser.py`(앞부분과 분기 목록), `types.py`의 `_configure_can_use_tool`, `_hooks_to_internal_format`, `sdk_mcp_bridge.py`(클래스 시그니처만), 저장소 `CLAUDE.md`. `session_*.py`, `_task_compat.py`, `_query.py`의 MCP 핸들러 본문, `tests/`, `examples/`는 읽지 않았습니다.