## 결론

`query()`는 Anthropic API를 직접 부르지 않습니다. 매 호출마다 Claude Code CLI(`claude`) 자식 프로세스를 새로 띄우고, 그 프로세스의 stdin/stdout으로 줄 단위 JSON(NDJSON)을 주고받는 얇은 래퍼입니다. 같은 파이프 위에는 두 종류의 메시지가 섞여 흐릅니다. 하나는 대화 메시지(`user`/`assistant`/`result`)이고, 다른 하나는 제어 프로토콜(`control_request`/`control_response`)입니다. 이 둘을 구분해 처리하는 것이 `_internal/query.py`의 `Query`가 하는 일입니다.

---

## 1. 저장소 구조 (책임별)

버전은 SDK `0.2.189`, 번들 CLI `2.1.332`입니다(`_version.py`, `_cli_version.py`). 런타임 의존성은 `anyio`, `sniffio`, `mcp`, `jsonschema`뿐이고 HTTP 클라이언트는 없습니다(`pyproject.toml:27-33`). 모델 호출은 전부 CLI가 맡는다는 뜻입니다.

| 계층 | 파일 | 책임 |
| --- | --- | --- |
| 공개 API | `query.py` | 일회성 `query()`. 내부적으로 `InternalClient`에 위임만 합니다 |
| | `client.py` | `ClaudeSDKClient`. 연결을 유지하는 양방향 세션(interrupt, 후속 메시지) |
| | `types.py` (3024줄) | `ClaudeAgentOptions`, 메시지 타입, 권한/훅 타입 |
| | `__init__.py` | `tool` 데코레이터, `create_sdk_mcp_server`, export |
| 조립 | `_internal/client.py` | `InternalClient.process_query`: 옵션 정리 → transport 생성 → `Query` 구성 → 프롬프트 전송 → 결과 파싱 |
| 프로토콜 | `_internal/query.py` | `Query`: 읽기 루프, 메시지 라우팅, 제어 요청 송수신, 훅/권한/MCP 콜백 처리, stdin을 닫을 시점 결정 |
| I/O | `_internal/transport/__init__.py` | `Transport` ABC: `connect/write/read_messages/close/end_input/is_ready` |
| | `_internal/transport/subprocess_cli.py` | `SubprocessCLITransport`: CLI 탐색, argv 조립, 프로세스 생성, NDJSON 줄 분리, 종료 처리 |
| 파싱 | `_internal/message_parser.py` | dict를 `AssistantMessage`/`ResultMessage` 같은 타입 객체로 바꿈 |
| 인프로세스 MCP | `_internal/sdk_mcp_bridge.py` | CLI가 보낸 `mcp_message`를 같은 Python 프로세스 안의 `mcp.server.Server`로 전달 |
| 세션 | `sessions.py`, `session_resume.py`, `session_store*.py`, `transcript_mirror_batcher.py` 등 | 세션 목록/수정, 외부 SessionStore로의 미러링과 resume(이번에는 경로상 호출 지점만 봤습니다) |
| 런타임 호환 | `_internal/_task_compat.py` | `spawn_detached`: asyncio와 trio 양쪽에서 백그라운드 태스크 생성 |
| 빌드 | `scripts/build_wheel.py`, `download_cli.py` | wheel 안에 CLI 바이너리를 `_bundled/`로 넣음 (파일명과 `subprocess_cli.py:52-53` 주석으로 추정) |

```mermaid
flowchart LR
    U[사용자 코드] -->|prompt, options| Q["query()<br/>query.py"]
    Q -->|process_query| IC["InternalClient<br/>_internal/client.py"]
    IC -->|"configured options"| T["SubprocessCLITransport<br/>subprocess_cli.py"]
    IC -->|"transport, hooks, can_use_tool, sdk_mcp_servers"| QY["Query<br/>_internal/query.py"]
    QY -->|"write(JSON+\n)"| T
    T -->|"read_messages(): dict"| QY
    T <-->|"stdin/stdout NDJSON"| CLI[["claude CLI 프로세스"]]
    QY -->|"mcp_message"| B["SdkMcpBridge<br/>sdk_mcp_bridge.py"]
    QY -->|"can_use_tool / hook_callback"| CB[사용자 콜백]
    QY -->|"대화 메시지 dict"| MP["parse_message<br/>message_parser.py"]
    MP -->|"Message 객체"| U
```

---

## 2. `query()` 한 번의 흐름

아래는 모두 **확인함**입니다. 위치는 `src/claude_agent_sdk/` 기준입니다.

### A. 준비 (프로세스 생성 전)

1. **`query()`** (`query.py:124-132`): `options`가 없으면 `ClaudeAgentOptions()`를 만듭니다. 그다음 `InternalClient().process_query(...)`를 그대로 yield합니다. 이 함수 안에는 로직이 없습니다.
2. **검증과 resume 준비** (`_internal/client.py:44-53`):
   - `validate_session_store_options`로 잘못된 옵션 조합을 프로세스를 띄우기 전에 걸러냅니다.
   - resume과 `session_store`를 같이 쓰면 `materialize_resume_session`이 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다. custom transport를 넘기면 이 단계는 건너뜁니다.
3. **권한 콜백 배선** (`_internal/client.py:81` → `types.py:2383-2406`): `can_use_tool` 콜백이 있으면 options 복사본에 `permission_prompt_tool_name="stdio"`를 넣습니다. 그러면 argv에 `--permission-prompt-tool stdio`가 붙고(`subprocess_cli.py:580-583`), CLI는 권한을 물을 때 stdout으로 `control_request`를 보냅니다. `permission_prompt_tool_name`을 이미 지정한 경우 `can_use_tool`과 같이 쓰면 `ValueError`가 납니다.

### B. CLI 프로세스 생성: `SubprocessCLITransport.connect()` (`subprocess_cli.py:746-870`)

4. **CLI 찾기** (`_find_cli`, `:272-328`). `anyio.to_thread`에서 실행됩니다(`:752`).
   - 1순위: 패키지에 들어 있는 `_bundled/claude` (`:337`)
   - 2순위: `shutil.which("claude")` (`:291`)
   - 3순위: `~/.npm-global/bin`, `/usr/local/bin`, `~/.local/bin`, `~/.claude/local/claude` 등 (`:294-301`)

   Windows에서는 `.bat`/`.cmd`를 경로 컴포넌트 단위까지 검사해 거부합니다(`:387-391`, `:755`). cmd.exe를 거치면 인자에 섞인 명령이 주입될 수 있기 때문입니다(BatBadBut, CVE-2024-27980).
5. **argv 조립** (`_build_command`, `:519-744`).
   - 고정 부분: `claude --output-format stream-json --verbose ... --input-format stream-json` (`:523`, `:742`)
   - **string 프롬프트도 argv에 넣지 않습니다.** 프롬프트는 나중에 stdin으로 갑니다.
   - `system_prompt=None`이면 `--system-prompt ""`를 넘깁니다(`:525-526`). 기본값이 Claude Code 기본 프롬프트가 아니라 빈 프롬프트라는 점에 주의하세요.
   - `--resume=`, `--session-id=`는 `--flag=value` 형식으로 붙입니다(`:591-604`). `-`로 시작하는 값이 별도 플래그로 해석되는 주입을 막기 위해서입니다. `extra_args`도 같은 방식으로 방어합니다(`:694-701`).
   - SDK MCP 서버는 Python 객체(`instance`)를 뺀 설정만 `--mcp-config` JSON으로 전달합니다(`:616-638`). 실제 서버 객체는 Python 쪽에 남습니다.
   - `agents`는 argv로 보내지 않고 initialize 요청으로 보냅니다(`:675-676`).
6. **환경변수와 spawn** (`:764-836`).
   - 상속한 환경에서 `CLAUDECODE`를 제거합니다(`:764`). 자식 CLI가 자신이 Claude Code 내부에서 실행 중이라고 착각하지 않게 하기 위해서입니다.
   - `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`을 넣습니다.
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다(`:813-816`). CLI에게 `session_state_changed` 프레임을 보내 달라는 신호이고, 이 프레임은 뒤의 종료 판단에 씁니다.
   - OTEL trace context가 있으면 함께 전달합니다.
   - `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, ...)`로 프로세스를 띄웁니다. stderr는 `options.stderr` 콜백이 있을 때만 PIPE로 받습니다(`:826`).
   - 생성된 프로세스를 `_ACTIVE_CHILDREN`에 등록합니다(`:837`). 부모가 비정상 종료하면 `atexit`에서 SIGTERM을 보냅니다(`:72-82`).

### C. 프로토콜 계층 기동: `Query` (`_internal/client.py:101-178`)

7. `mcp_servers` 중 `type == "sdk"`인 항목의 `instance`를 골라냅니다(`:101-107`). 그리고 `Query(..., is_streaming_mode=True)`를 만듭니다(`:140-156`). 주석대로 일회성 `query()`도 내부에서는 항상 streaming 모드입니다.
8. **`query.start()`** (`_internal/query.py:419-422`): `_read_messages()`를 백그라운드 태스크로 띄웁니다. initialize 응답도 이 루프가 받아야 하므로, initialize보다 먼저 시작해야 합니다.
9. **`query.initialize()`** (`:339-417`):
   - 훅 콜백마다 `hook_0`, `hook_1` 같은 ID를 매기고, 함수는 `self.hook_callbacks`에 보관합니다. CLI에는 ID와 matcher만 보냅니다(`:352-372`). 함수 자체는 프로세스 경계를 넘을 수 없기 때문입니다.
   - `{"subtype":"initialize", hooks, agents, skills, ...}`를 `_send_control_request`로 보냅니다(`:375-395`).
   - `_send_control_request` (`:761-806`)는 `req_{n}_{random}` ID로 `anyio.Event`를 등록하고 stdin에 쓴 뒤, `fail_after(timeout)`로 기다립니다. timeout 기본값은 60초입니다. `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`으로 늘릴 수는 있지만 60초 밑으로는 내려가지 않습니다(`_internal/client.py:132-135`).

### D. 프롬프트 전송 (`_internal/client.py:181-201`)

10. **string 프롬프트**: `{"type":"user","message":{"role":"user","content":prompt},...}` 한 줄을 `transport.write()`로 stdin에 씁니다. 이어서 `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다.
    **AsyncIterable 프롬프트**: `stream_input()`이 하나씩 써 나갑니다(`_internal/query.py:1148-1188`).
11. `transport.write()`는 `_write_lock` 안에서 프로세스 상태를 확인한 뒤 씁니다(`subprocess_cli.py:1018-1042`). 사용자 메시지 전송과 제어 응답 전송이 같은 stdin을 동시에 쓰기 때문에 락이 필요합니다.

### E. 수신 루프: stdout → 라우팅 → 사용자

12. **줄 분리** (`subprocess_cli.py:1056-1118`). `TextReceiveStream`은 줄이 아니라 최대 64KiB의 청크 단위로 데이터를 줍니다. 그래서 `_LineFramer`가 청크를 이어 붙여 완전한 줄로 만듭니다(`:177-210`).
    - 한 줄이 `max_buffer_size`(기본 1MB, `:42`)를 넘으면 `CLIJSONDecodeError`가 납니다(`:1065-1083`).
    - `{`로 시작하지 않는 줄은 버립니다(`:227-229`). 예를 들어 `[SandboxDebug]` 같은 출력입니다.
    - 첫 `system/init` 메시지에서 CLI 버전을 확인합니다(`:1153-1189`).
13. **라우팅** (`_internal/query.py:442-629`). `_read_messages`가 `type`별로 처리합니다.
    - `control_response`: 대기 중인 Event를 깨우고 결과를 넣습니다. 사용자에게는 보내지 않습니다(`:452-464`).
    - `control_request`: `_handle_control_request`를 태스크로 띄웁니다(`:466-472`). subtype에 따라 `can_use_tool`은 사용자 콜백을 호출하고 allow/deny를 변환합니다(`:640-693`). `hook_callback`은 ID로 함수를 찾아 실행합니다(`:695-709`). `mcp_message`는 `SdkMcpBridge`로 전달합니다(`:711-729`). 처리 결과는 `control_response`로 stdin에 씁니다(`:743`).
    - `control_cancel_request`: 진행 중인 핸들러를 취소합니다(`:474-480`).
    - `transcript_mirror`: SessionStore 배처에 넘기고 사용자에게는 보내지 않습니다(`:482-489`).
    - 나머지(`assistant`, `user`, `system`, `result` 등): 버퍼 100짜리 메모리 스트림(`:259-261`)에 넣습니다(`:560`).
14. `receive_messages()`가 스트림을 꺼냅니다(`:1190-1202`). `{"type":"end"}`를 만나면 종료하고, `{"type":"error"}`를 만나면 함께 실린 예외를 그대로 raise합니다. 꺼낸 dict는 `parse_message`(`message_parser.py:50`)가 타입 객체로 바꾸고, 사용자의 `async for`가 이를 받습니다.

### F. 종료

15. **stdin을 언제 닫는가** (`wait_for_result_and_end_input`, `_internal/query.py:1108-1146`). 이 경로에서 가장 복잡한 부분입니다.
    - 훅, `can_use_tool`, SDK MCP 서버가 하나도 없으면(`_has_bidirectional_needs()`가 False, `:1096-1106`) 프롬프트를 쓴 직후 바로 stdin을 닫습니다. CLI는 stream-json 모드에서 stdin EOF를 받으면 작업을 마치고 종료합니다(`:945-946` 주석).
    - 하나라도 있으면 CLI가 보낼 제어 요청에 답해야 하므로 "run 종료"까지 기다립니다. 판단 기준은 `result` 프레임만으로는 부족합니다. 백그라운드 agent가 후속 턴을 만들 수 있기 때문입니다. 그래서 `session_state_changed`의 `idle` 상태와 `task_started`/`task_notification` 추적(`:925-977`)을 함께 봅니다. 상한은 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`(기본 600,000ms)입니다(`:59-87`, `:1030-1088`). 관련 이슈는 #1088, #1190으로 주석에 남아 있습니다.
16. **에러 변환** (`:566-608`). CLI는 `is_error: true`인 `result`를 내보낸 뒤 exit code 1로 종료합니다. transport는 이를 `ProcessError`로 올리는데(`subprocess_cli.py:1112-1118`), `Query`가 직전 error result의 내용을 담은 `ResultError`로 바꿔서 사용자에게 전달합니다.
17. **정리 순서**.
    - `_process_query_inner`의 `finally`에서 `query.close()`를 부릅니다(`_internal/client.py:209-211`). 이 함수는 shielded cancel scope 안에서 자식 태스크 취소, MCP bridge 종료, 읽기 태스크 취소, `transport.close()` 순으로 실행합니다(`_internal/query.py:1204-1262`).
    - `transport.close()`는 stdin을 닫고 최대 5초 기다립니다. 그래도 안 끝나면 `terminate()` 후 5초, 그다음 `kill()` 순으로 올라갑니다(`subprocess_cli.py:949-1001`). 첫 5초 유예는 CLI가 세션 파일을 다 쓰기 전에 죽는 것을 막기 위해서입니다(#625).
    - 바깥 `process_query`는 inner 제너레이터를 직접 `aclose()`한 다음에 임시 config 디렉터리를 지웁니다(`_internal/client.py:56-71`). 주석에 따르면 `async for` 본문에서 예외가 나도 iterator가 자동으로 닫히지 않기 때문입니다(PEP 533 보류).

```mermaid
sequenceDiagram
    participant U as 사용자 코드
    participant IC as InternalClient
    participant Q as Query
    participant T as SubprocessCLITransport
    participant C as claude CLI

    U->>IC: query(prompt, options)
    IC->>T: connect()
    T->>C: open_process(argv: --output-format/--input-format stream-json, ...)
    IC->>Q: start() — _read_messages 태스크
    Q->>T: write(control_request: initialize{hooks IDs, agents, skills})
    T->>C: stdin 한 줄
    C-->>T: stdout: control_response(request_id)
    T-->>Q: read_messages() dict
    Q-->>IC: initialize 응답 (Event 해제)
    IC->>T: write({"type":"user", content: prompt})
    T->>C: stdin 한 줄
    loop 턴 진행
        C-->>Q: system/init, assistant, ...
        Q-->>U: parse_message → Message
        C-->>Q: control_request(can_use_tool / hook_callback / mcp_message)
        Q->>U: 콜백 호출
        Q->>C: control_response(success/error)
    end
    C-->>Q: result
    Q-->>U: ResultMessage
    Q->>T: end_input() — stdin EOF (run 종료 판단 후)
    C-->>T: 프로세스 종료 (exit code)
    IC->>Q: close() → transport.close() (wait→terminate→kill)
```

### 예시: 파이프 위에 실제로 오가는 줄

필드 구조는 위 코드에서 확인했습니다. 값은 예시입니다.

```text
stdin  → {"type":"control_request","request_id":"req_1_ab12cd34","request":{"subtype":"initialize","hooks":null}}
stdout ← {"type":"control_response","response":{"subtype":"success","request_id":"req_1_ab12cd34","response":{...}}}
stdin  → {"type":"user","session_id":"","message":{"role":"user","content":"2+2?"},"parent_tool_use_id":null}
stdout ← {"type":"system","subtype":"init","claude_code_version":"2.1.332",...}
stdout ← {"type":"assistant",...}
stdout ← {"type":"result",...}
stdin  ✕ (EOF)
```

---

## 3. 판단: 설계 의도와 트레이드오프

- **CLI 래핑 구조의 장점** (판단): 도구 실행, 권한, 세션 저장, 서브에이전트는 모두 CLI에 있습니다. Python SDK는 프로토콜 클라이언트 역할만 하므로 기능이 CLI와 바로 맞춰집니다. 코드 곳곳의 "matching TypeScript SDK" 주석을 보면 TS SDK와 같은 프로토콜을 따르는 것이 명시적인 목표입니다(**확인함**, 예: `_internal/client.py:80`, `:138`).
- **비용** (판단):
  - `query()` 한 번마다 프로세스를 하나 생성하고 initialize 왕복을 한 번 합니다. 배치 처리에서는 이 오버헤드가 호출 수만큼 쌓입니다.
  - CLI 바이너리가 있어야 동작합니다. 번들되지 않은 플랫폼에서는 별도 설치가 필요합니다.
- **항상 streaming 모드로 통일한 이유**: 코드 주석이 밝힌 이유는 agents처럼 큰 설정을 initialize로 보내기 위해서입니다(**원문 주장**, `subprocess_cli.py:247-248`, `:740-741`). argv 길이 제한을 피하는 효과도 있을 것으로 봅니다(추정). 대가로 일회성 호출도 "stdin을 언제 닫느냐" 문제를 떠안게 되었고, `_internal/query.py`의 run 종료 로직(약 300줄)이 그 결과입니다.
- **알려진 한계** (원문 주장, `_internal/query.py:1129-1133`): 세션 상태를 보고하지 않는 구버전 CLI에서 AsyncIterable 프롬프트를 쓰면, 앞 프롬프트의 result가 run을 끝내 버려 뒤 턴의 제어 요청이 닫힌 stdin을 만날 수 있습니다.
- **실무에서 걸리기 쉬운 기본값** (확인함):
  - stdout 한 줄 상한이 1MB입니다. 큰 tool 결과가 한 메시지로 오면 `CLIJSONDecodeError`가 납니다. `max_buffer_size`로 조정할 수 있습니다.
  - `system_prompt`를 지정하지 않으면 빈 system prompt가 됩니다(`:525-526`).
  - custom `transport`를 넘기면 model, cwd, permission_mode 같은 CLI 플래그용 옵션은 적용되지 않습니다(`query.py:63-70`).
- **흔적 코드** (확인함, 사소함): `SubprocessCLITransport.__init__`은 `prompt`를 `self._prompt`에 저장하지만(`subprocess_cli.py:246`) 파일 어디에서도 읽지 않습니다. 실제 프롬프트는 `InternalClient`가 `write()`로 보냅니다.
- **보안 쪽 방어** (확인함): `--flag=value` 형식으로 플래그 주입을 막고, Windows `.cmd`/`.bat` 실행을 거부하고, cmd 메타문자를 막습니다. resume 값처럼 외부 입력이 CLI argv로 들어가는 경로를 의식한 설계입니다.

---

## 읽은 범위

자세히 읽은 파일은 `query.py`, `_internal/client.py`, `_internal/query.py`, `transport/__init__.py`, `transport/subprocess_cli.py` 전체입니다. 부분만 확인한 곳은 `types.py:2383-2406`, `message_parser.py:50-119`, `client.py:90-239`, `_task_compat.py`의 `spawn_detached`, `sdk_mcp_bridge.py` 모듈 docstring, `pyproject.toml` 의존성입니다. `sessions.py`·`session_*`·`transcript_mirror_batcher.py`의 내부 로직, `types.py` 나머지, 테스트, `scripts/`, `e2e-tests/`는 읽지 않았습니다. `materials/.../CLAUDE.md`에는 AI 에이전트용 작업 지침(GitHub Actions 보안 규칙)이 들어 있는데, 이번 질문과 관계없어서 따르지 않았습니다.