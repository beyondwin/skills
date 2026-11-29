## 1. 전체 구조

이 SDK는 Claude를 직접 호출하지 않습니다. **Claude Code CLI(`claude` 바이너리)를 자식 프로세스로 띄우고, stdin/stdout으로 NDJSON(줄 단위 JSON)을 주고받는 래퍼**입니다. 코드는 네 개의 층으로 나뉩니다.

```
┌──────────────────────────────────────────────────────────────┐
│ 공개 API                                                       │
│  query.py        query()  — 한 번 보내고 끝나는 단방향 호출       │
│  client.py       ClaudeSDKClient — 대화형, 양방향, interrupt 가능 │
│  __init__.py     @tool, create_sdk_mcp_server, 세션 API 내보내기  │
│  types.py        ClaudeAgentOptions, Message 타입들 (3000줄)      │
├──────────────────────────────────────────────────────────────┤
│ 오케스트레이션  _internal/client.py  InternalClient               │
│  옵션 정리 → Transport 생성 → Query 생성 → 메시지 파싱/yield       │
├──────────────────────────────────────────────────────────────┤
│ 제어 프로토콜   _internal/query.py  Query (핵심, 1300줄)           │
│  control_request/response 라우팅, hook·권한·SDK MCP 콜백 처리,    │
│  initialize 핸드셰이크, stdin을 언제 닫을지 결정                   │
├──────────────────────────────────────────────────────────────┤
│ 전송 계층       _internal/transport/                             │
│  Transport (ABC): connect / write / read_messages / end_input / close
│  SubprocessCLITransport: CLI 찾기, argv 만들기, 프로세스 실행,     │
│                         NDJSON 줄 단위로 자르기, 종료 처리          │
└──────────────────────────────────────────────────────────────┘
       보조 모듈: message_parser.py (dict → 타입 객체),
       sdk_mcp_bridge.py (프로세스 내부 MCP 서버),
       session_*.py / sessions.py (세션 저장소, resume, 트랜스크립트 조회)
```

여기서 중요한 설계 결정이 하나 있습니다. **`query()`도 내부적으로는 항상 streaming 모드로 동작합니다.** CLI는 항상 `--input-format stream-json`으로 실행됩니다. 문자열 프롬프트도 argv로 넘기지 않고 stdin에 JSON으로 씁니다. 그래야 agents, hooks 같은 큰 설정을 `initialize` 제어 요청으로 보낼 수 있습니다. 주석에도 "matching TypeScript SDK"라고 적혀 있습니다.

## 2. `query()` 한 번이 흘러가는 과정

예시로 `async for m in query(prompt="hi", options=opts)`를 따라가 보겠습니다.

### ① `query()`: `src/claude_agent_sdk/query.py:124`
`options`가 없으면 기본값을 만들고, `InternalClient().process_query()`가 돌려주는 메시지를 그대로 yield합니다. 이 함수 자체는 얇은 껍데기입니다.

### ② `InternalClient.process_query()`: `_internal/client.py:34`
1. `validate_session_store_options()`: 잘못된 session_store 조합이면 프로세스를 띄우기 전에 바로 실패시킵니다.
2. `materialize_resume_session()`: `resume`과 `session_store`를 함께 쓰는 경우에만 동작합니다. 저장소에서 세션을 꺼내 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다.
3. `finally`에서 내부 제너레이터를 먼저 `aclose()`해서 CLI를 종료시킨 뒤에 임시 디렉터리를 지웁니다(`client.py:59-71`). 순서가 바뀌면 CLI가 아직 쓰고 있는 디렉터리를 지우게 됩니다.

### ③ `_process_query_inner()`: `client.py:73`
| 단계 | 코드 | 하는 일 |
|---|---|---|
| 권한 설정 | `_configure_can_use_tool` (`types.py:2383`) | `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꿉니다. 그러면 CLI가 권한 질문을 제어 프로토콜로 보냅니다. |
| Transport 생성 | `client.py:89-95` | 사용자가 넘긴 transport가 없으면 `SubprocessCLITransport`를 만듭니다. |
| **프로세스 실행** | `await transport.connect()` | ④에서 설명합니다. |
| SDK MCP 추출 | `client.py:101-107` | `type == "sdk"`인 MCP 서버의 Python 인스턴스를 따로 모아 둡니다. |
| Query 생성 | `client.py:140` | hooks, can_use_tool, MCP 인스턴스, agents를 넘기고 `is_streaming_mode=True`로 고정합니다. |
| 읽기 시작 | `query.start()` | 백그라운드에서 `_read_messages()` 태스크를 띄웁니다. |
| 핸드셰이크 | `query.initialize()` | ⑤에서 설명합니다. |
| 프롬프트 전송 | `client.py:181-201` | ⑥에서 설명합니다. |
| 결과 전달 | `client.py:204-207` | `receive_messages()`로 받은 dict를 `parse_message()`로 변환해 yield합니다. 모르는 타입은 건너뜁니다. |
| 정리 | `finally: query.close()` | ⑧에서 설명합니다. |

### ④ `SubprocessCLITransport.connect()`: `transport/subprocess_cli.py:746`
1. **CLI 찾기** (`_find_cli`, `:272`): wheel에 포함된 `_bundled/claude`를 먼저 찾고, 없으면 `which claude`, 그다음 `~/.npm-global/bin`, `/usr/local/bin`, `~/.local/bin` 같은 경로를 차례로 봅니다. Windows에서는 `.cmd` shim을 거부합니다.
2. **argv 만들기** (`_build_command`, `:519`):
   ```
   claude --output-format stream-json --verbose
          --system-prompt ... --tools ... --allowedTools ... --model ...
          --permission-mode ... --mcp-config '{"mcpServers":{...}}'
          --resume=<id> ... [extra_args] --input-format stream-json
   ```
   - SDK MCP 서버는 `instance` 필드를 뺀 설정만 CLI에 넘깁니다. 실제 실행은 Python 쪽에서 합니다.
   - `--resume=값`처럼 등호 형식을 쓰는 데는 이유가 있습니다. 값이 `-`로 시작할 때 별도 플래그로 해석되는 인젝션을 막기 위해서입니다(`:591-598`).
   - agents는 플래그로 넘기지 않습니다. initialize 요청으로 보냅니다.
3. **환경변수 구성** (`:764-823`): 부모의 `CLAUDECODE`는 제거합니다. `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 설정하고, 그 위에 `options.env`를 덮어씁니다. OTEL `TRACEPARENT`도 전달합니다. 마지막으로 `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣어 CLI가 `session_state_changed` 이벤트를 보내도록 요청합니다.
4. **`anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, ...)`** (`:828`). stderr는 `options.stderr` 콜백이 있을 때만 파이프로 받습니다. 실행된 프로세스는 `_ACTIVE_CHILDREN`에 등록되고, 비정상 종료 시 atexit 정리 대상이 됩니다.

### ⑤ initialize 핸드셰이크: `_internal/query.py:339`
hook 콜백마다 `hook_0`, `hook_1`... 같은 ID를 붙여 `self.hook_callbacks`에 저장합니다. CLI에는 함수가 아니라 ID만 보냅니다.
```json
→ stdin  {"type":"control_request","request_id":"req_1_ab12cd34",
          "request":{"subtype":"initialize","hooks":{...},"agents":{...},"skills":[...]}}
← stdout {"type":"control_response","response":{"request_id":"req_1_...","subtype":"success",...}}
```
`_send_control_request()`(`:761`)는 `anyio.Event`를 만들어 `pending_control_responses[request_id]`에 등록하고, stdin에 요청을 쓴 다음 응답을 기다립니다. 대기 시간은 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`이고 최소 60초입니다. 응답은 백그라운드 리더가 받아서 이벤트를 깨웁니다.

### ⑥ 프롬프트 전송
- **문자열 프롬프트**: `{"type":"user","message":{"role":"user","content":"hi"},...}`를 stdin에 한 줄로 씁니다. 그 뒤 `wait_for_result_and_end_input()`을 백그라운드 태스크로 띄웁니다.
- **AsyncIterable 프롬프트**: `stream_input()`이 백그라운드에서 메시지를 하나씩 씁니다. 모두 쓰고 나면 같은 대기 로직을 탑니다.

### ⑦ 읽기 루프와 라우팅: `Query._read_messages()`, `query.py:442`
`transport.read_messages()`는 stdout 청크를 `_LineFramer`로 줄 단위로 자르고 JSON으로 파싱합니다. `max_buffer_size`를 넘는 메시지는 에러가 됩니다. 파싱된 메시지는 Query가 타입별로 나눕니다.

```
stdout 한 줄
 ├─ control_response       → 기다리는 _send_control_request를 깨움 (사용자에게 안 보임)
 ├─ control_request        → _handle_control_request를 별도 태스크로 실행
 │    ├─ can_use_tool      → 사용자 can_use_tool() → allow/deny 응답
 │    ├─ hook_callback     → hook_callbacks[id]() → 결과를 CLI 형식으로 변환해 응답
 │    └─ mcp_message       → SdkMcpBridge → 프로세스 내부 @tool 실행 → JSON-RPC 응답
 ├─ control_cancel_request → 실행 중인 handler 태스크 취소
 ├─ transcript_mirror      → SessionStore 배처에 넣음 (사용자에게 안 보임)
 └─ 그 외 (user/assistant/system/result/stream_event...)
       → 상태 갱신 후 메모리 스트림(버퍼 100)으로 전달 → receive_messages() → parse_message()
```

즉 **CLI가 SDK에게 질문하는 방향**(권한, hook, 내부 MCP 도구)도 있습니다. 그래서 `query()`라는 이름과 달리 내부는 양방향입니다.

### ⑧ 종료: stdin을 언제 닫을지가 가장 까다롭습니다
`wait_for_result_and_end_input()`(`query.py:1108`)이 담당합니다.
- hooks, can_use_tool, SDK MCP가 **하나도 없으면** 바로 `end_input()`으로 stdin을 닫습니다. CLI는 EOF를 받고 응답을 끝까지 출력한 뒤 종료합니다.
- **하나라도 있으면** stdin을 계속 열어 둡니다. `result`가 왔다고 끝난 게 아닐 수 있기 때문입니다. 백그라운드 에이전트가 아직 hook이나 MCP 응답을 필요로 할 수 있습니다(#1088, #1190). 그래서 다음 조건 중 하나가 될 때까지 기다립니다.
  - CLI가 `session_state_changed: idle`을 보낸다.
  - 세션 상태를 보내지 않는 구버전 CLI라면, 진행 중인 태스크 없이 `result`가 온다.
  - 둘 다 아니면 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` 상한이 지난다(기본 10분, `_arm_run_end_ceiling`).

stdout이 EOF가 되면 리더가 `{"type":"end"}`를 보내고, 사용자의 `async for`가 끝납니다. 그 뒤 `finally`의 `Query.close()`가 shielded scope 안에서 다음을 순서대로 합니다.
1. 미러 flush
2. 자식 태스크 취소
3. MCP bridge 종료
4. `transport.close()`

`transport.close()`는 stdin을 닫고, 프로세스가 스스로 끝나길 5초 기다립니다. 안 끝나면 SIGTERM을 보내고 5초, 그래도 안 끝나면 SIGKILL을 보냅니다(`subprocess_cli.py:984-1001`). 처음 5초를 기다리는 이유는 CLI가 세션 파일을 다 쓰기 전에 죽으면 마지막 메시지가 사라지기 때문입니다(#625).

**에러 변환**: CLI는 `is_error=True`인 result를 보낸 뒤 exit code 1로 종료합니다. 이때 생기는 `ProcessError("exit code 1")`는 정보가 없습니다. 그래서 직전 result 내용을 담은 `ResultError`로 바꿔서 던집니다(`query.py:575`).

## 3. 전체 순서도

```
사용자            InternalClient        Query (리더 태스크)          SubprocessCLITransport      claude CLI
  │ query()  ───▶ validate / resume
  │                configure options
  │                connect() ─────────────────────────────────────▶ find_cli, build argv
  │                                                                  open_process ──────────▶ (실행)
  │                Query(...).start() ─▶ read_messages 루프 ◀──────── stdout NDJSON ◀──────────┤
  │                initialize() ───────▶ control_request ──────────▶ stdin ──────────────────▶│
  │                                      control_response ◀──────────────────────────────────┤
  │                write(user msg) ───────────────────────────────▶ stdin ──────────────────▶│
  │                                      control_request(can_use_tool/hook/mcp) ◀────────────┤
  │                                      사용자 콜백 실행 → control_response ─▶ stdin ───────▶│
  │ ◀── Message ── parse_message ◀────── assistant / result ... ◀────────────────────────────┤
  │                                      (idle) → end_input() ──────▶ stdin EOF ───────────▶│ 종료
  │ ◀── 루프 종료 ── finally close() ───────────────────────────────▶ wait → TERM → KILL
```

## 4. `ClaudeSDKClient`와의 차이

`client.py`의 `ClaudeSDKClient.connect()`(`:93`)도 같은 부품(`SubprocessCLITransport`와 `Query`)을 조립합니다. 차이는 다음과 같습니다.
- 프롬프트를 처음에 한꺼번에 보내지 않고, 사용자가 `query()`를 여러 번 호출해 stdin에 계속 씁니다.
- `interrupt()`, `set_model()`, `set_permission_mode()`, `rewind_files()` 같은 SDK→CLI 제어 요청을 쓸 수 있습니다(`query.py:847-912`).
- stdin을 닫는 시점은 `disconnect()`할 때입니다.

정리하면 `query()`는 InternalClient가 "프롬프트 한 번 쓰고, run이 끝나면 stdin을 닫는" 정책을 자동으로 적용한 단축 경로입니다.

더 보고 싶은 부분이 있으면 말씀해 주세요. 예를 들어 SDK MCP 서버가 `@tool` 함수를 실행하는 경로(`sdk_mcp_bridge.py`), 또는 session_store와 resume 흐름을 이어서 설명할 수 있습니다.