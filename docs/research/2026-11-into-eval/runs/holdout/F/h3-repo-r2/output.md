`materials/claude-agent-sdk-python`는 Claude Code CLI(`claude`)를 자식 프로세스로 띄워 감싸는 얇은 Python 래퍼입니다. 에이전트 루프, 모델 호출, 도구 실행은 전부 CLI 안에서 일어납니다. SDK가 맡는 일은 네 가지입니다.

1. 옵션을 CLI 플래그로 바꿔서 프로세스를 띄웁니다.
2. stdin/stdout으로 NDJSON(한 줄에 JSON 하나)을 주고받습니다.
3. CLI가 거꾸로 묻는 요청(권한 확인, 훅, SDK 내장 MCP 도구)에 Python 콜백으로 답합니다.
4. 받은 JSON을 타입이 있는 `Message` 객체로 바꿔 돌려줍니다.

---

## 1. 레이어 구조

```
┌─────────────────────────────────────────────────────────────┐
│ 공개 API                                                     │
│  query()                    — query.py        (단발/단방향)   │
│  ClaudeSDKClient            — client.py       (대화형/양방향) │
│  tool(), create_sdk_mcp_server() — __init__.py (인프로세스 MCP)│
│  ClaudeAgentOptions, Message 타입들 — types.py               │
├─────────────────────────────────────────────────────────────┤
│ 오케스트레이션                                               │
│  InternalClient             — _internal/client.py            │
│   (옵션 정규화, 세션 복원, Transport/Query 조립)              │
├─────────────────────────────────────────────────────────────┤
│ 컨트롤 프로토콜                                              │
│  Query                      — _internal/query.py             │
│   (읽기 루프, control_request/response 라우팅, 훅/권한/MCP,  │
│    initialize 핸드셰이크, stdin 닫는 시점 판단)               │
│  SdkMcpBridge               — _internal/sdk_mcp_bridge.py    │
│  parse_message              — _internal/message_parser.py    │
├─────────────────────────────────────────────────────────────┤
│ 전송                                                        │
│  Transport (ABC)            — _internal/transport/__init__.py│
│  SubprocessCLITransport     — _internal/transport/subprocess_cli.py
│   (CLI 탐색, argv/env 구성, 프로세스 spawn, NDJSON 읽기/쓰기)  │
└─────────────────────────────────────────────────────────────┘
                         │ stdin / stdout (NDJSON)
                         ▼
                 claude CLI 프로세스
     --output-format stream-json --input-format stream-json
```

나머지 모듈은 이 흐름의 옆에 붙는 기능입니다.

- **세션 관련**: `sessions.py`, `session_store.py`, `session_resume.py`, `transcript_mirror_batcher.py`, `session_mutations.py`. 외부 `SessionStore`(Redis/S3/Postgres 예제)로 대화 기록을 미러링하거나 거기서 복원합니다.
- **호환 레이어**: `_errors.py`, `_task_compat.py`(asyncio/trio 공통 태스크 헬퍼), `_mcp_compat.py`.

`query()`와 `ClaudeSDKClient`는 아래 레이어를 함께 씁니다. `client.py:163`과 `client.py:208`에서도 똑같이 `SubprocessCLITransport`와 `Query`를 조립합니다. 차이는 연결 수명과 입력을 언제 닫느냐뿐입니다.

---

## 2. `query()` 한 번 호출했을 때의 흐름

```python
async for msg in query(prompt="2+2?", options=ClaudeAgentOptions(model="...")):
    print(msg)
```

### ① 진입: `query.py:124`
`options`가 없으면 기본값을 만들고 `InternalClient().process_query()`에 넘긴 뒤, 결과를 그대로 `yield`합니다. `query()` 자체는 async generator일 뿐입니다.

### ② 사전 준비: `_internal/client.py:34`
- `validate_session_store_options()`로 잘못된 옵션 조합을 프로세스를 띄우기 전에 걸러냅니다.
- `resume`/`continue`와 `session_store`를 함께 쓰면 `materialize_resume_session()`이 저장소의 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어놓습니다. 커스텀 transport를 쓰면 이 단계는 건너뜁니다.
- `finally`에서는 순서가 중요합니다. inner generator를 먼저 `aclose()`해서 subprocess를 종료한 뒤에 임시 디렉터리를 지웁니다(`client.py:58-71`).

### ③ 옵션 정규화와 Transport 생성: `client.py:81-98`
- `_configure_can_use_tool()`(`types.py:2383`): `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꿉니다. 그러면 CLI는 권한 확인을 stdout의 control_request로 보냅니다.
- `SubprocessCLITransport(prompt, options)`를 만들고 `connect()`를 호출합니다.

### ④ CLI 탐색과 spawn: `subprocess_cli.py:746`
1. **CLI 찾기**(`_find_cli`, `:272`): 먼저 wheel에 들어 있는 `_bundled/claude`를 찾습니다. 없으면 `shutil.which("claude")`, 그다음 `~/.npm-global/bin`, `/usr/local/bin`, `~/.local/bin` 같은 후보 경로를 봅니다. 그래도 없으면 `CLINotFoundError`를 냅니다.
2. **argv 만들기**(`_build_command`, `:519`): 항상 아래 형태로 시작하고 끝납니다.
   ```
   claude --output-format stream-json --verbose ... --input-format stream-json
   ```
   그 사이에 옵션이 플래그로 1:1 매핑됩니다. `system_prompt`→`--system-prompt`, `model`→`--model`, `permission_mode`→`--permission-mode`, `allowed_tools`→`--allowedTools`, `mcp_servers`→`--mcp-config <json>` 같은 식입니다. SDK MCP 서버는 Python 객체(`instance`)를 빼고 이름과 타입만 넘깁니다. 프롬프트 자체는 argv에 넣지 않습니다. `agents`도 플래그로 보내지 않고 뒤에 나올 initialize 요청에 실어 보냅니다(`:675`).
   - 보안 처리: `--resume=<v>`처럼 `=` 형태를 써서 `-`로 시작하는 값이 별도 플래그로 해석되는 주입을 막습니다(`:591-604`).
3. **환경변수**(`:764-823`): 부모 env에서 `CLAUDECODE`를 빼고, `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다. 그 밖에 `options.env`, OTEL `TRACEPARENT` 전파, 세션 상태 이벤트를 요청하는 플래그가 들어갑니다.
4. **실행**(`:828`): `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE 또는 None, cwd, env)`로 띄웁니다. stderr는 `options.stderr` 콜백이 있을 때만 파이프로 받고, 줄 단위로 끊어서 콜백에 넘깁니다.

### ⑤ Query 생성: `client.py:140`
SDK MCP 서버 인스턴스, 훅, 에이전트 정의, `can_use_tool`을 모아 `Query`를 만듭니다. 문자열 프롬프트여도 내부적으로는 항상 `is_streaming_mode=True`입니다. TypeScript SDK와 동작을 맞추려는 것이고, 그래야 initialize 요청을 보낼 수 있습니다.

### ⑥ 읽기 루프 시작: `query.start()` → `Query._read_messages` (`query.py:442`)
백그라운드 태스크가 `transport.read_messages()`를 계속 읽습니다. 이 함수는 stdout 청크를 `_LineFramer`로 줄 단위로 자르고, 줄마다 `json.loads`한 뒤 버퍼 크기 상한을 검사합니다. 읽은 메시지는 `type`에 따라 이렇게 처리됩니다.

| `type` | 처리 |
|---|---|
| `control_response` | 기다리고 있는 `_send_control_request`의 `anyio.Event`를 깨웁니다 |
| `control_request` | CLI가 SDK에 묻는 요청입니다. `_handle_control_request`를 별도 태스크로 실행합니다 |
| `control_cancel_request` | 진행 중인 핸들러 태스크를 취소합니다 |
| `transcript_mirror` | SessionStore 배처로 보내고 사용자에게는 넘기지 않습니다 |
| `result` | 턴이 끝났다는 뜻입니다. 런 종료 여부를 판단하고 에러 결과를 기록합니다 |
| 나머지(`assistant`, `user`, `system`, `stream_event`…) | 메모리 스트림(버퍼 100)으로 보냅니다 |

### ⑦ 핸드셰이크: `query.initialize()` (`query.py:339`)
stdin에 다음 한 줄을 씁니다.
```json
{"type":"control_request","request_id":"req_1_ab12cd34",
 "request":{"subtype":"initialize","hooks":{...},"agents":{...},"skills":[...]}}
```
훅 콜백마다 `hook_0`, `hook_1` 같은 ID를 붙여 등록하고, CLI에는 ID만 보냅니다. 응답이 올 때까지 기다리며, 타임아웃은 기본 60초이고 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`로 바꿀 수 있습니다. `on_failure="block"` 훅을 썼는데 CLI가 이를 지원하지 않으면 여기서 `CLIConnectionError`를 냅니다.

### ⑧ 프롬프트 전송: `client.py:181-201`
- **문자열 프롬프트**: 아래 줄을 stdin에 씁니다.
  ```json
  {"type":"user","session_id":"","message":{"role":"user","content":"2+2?"},"parent_tool_use_id":null}
  ```
  그다음 `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다.
- **AsyncIterable 프롬프트**: `stream_input()`이 백그라운드에서 하나씩 써 보냅니다.

### ⑨ CLI 내부 동작과 역방향 요청
CLI가 모델을 호출하고 도구를 실행하는 동안 `assistant`, `user`(tool_result), `system` 메시지가 stdout으로 나옵니다. 중간에 SDK 쪽 판단이 필요하면 CLI가 control_request를 보냅니다. 처리는 `query.py:631`에 있습니다.
- `can_use_tool`: 사용자 콜백이 `PermissionResultAllow`/`Deny`를 돌려주면 `{"behavior":"allow","updatedInput":...}` 형태로 바꿔 답합니다.
- `hook_callback`: `callback_id`로 등록된 Python 훅을 찾아 실행합니다. `async_`/`continue_` 같은 키는 `async`/`continue`로 바꿔서 보냅니다.
- `mcp_message`: `@tool`로 정의한 인프로세스 MCP 서버로 JSON-RPC를 넘깁니다(`SdkMcpBridge`).

응답은 `{"type":"control_response","response":{"subtype":"success","request_id":...,"response":{...}}}` 형태로 stdin에 씁니다. 예외가 나면 `subtype:"error"`로 답합니다.

### ⑩ 메시지를 사용자에게 전달: `client.py:204-207`
`query.receive_messages()`가 메모리 스트림에서 꺼낸 dict를 `parse_message()`(`message_parser.py:50`)에 넘겨 `AssistantMessage`, `UserMessage`, `SystemMessage`, `ResultMessage`, `StreamEvent` 등으로 바꿔 `yield`합니다. 내용 블록은 `TextBlock`, `ThinkingBlock`, `ToolUseBlock`, `ToolResultBlock` 등으로 변환됩니다. 모르는 타입이면 `None`을 돌려주고 건너뜁니다. 그래서 새 CLI가 새 메시지 타입을 추가해도 SDK가 깨지지 않습니다.

### ⑪ stdin 닫기: `wait_for_result_and_end_input` (`query.py:1108`)
- 훅, `can_use_tool`, SDK MCP 서버가 하나도 없으면 바로 `end_input()`으로 stdin을 닫습니다. CLI는 EOF를 받으면 남은 작업을 마치고 종료합니다.
- 하나라도 있으면 이른바 양방향 필요 상태(`_has_bidirectional_needs`)입니다. 이때는 `result` 하나만으로 닫지 않습니다. CLI가 `session_state_changed: idle`을 보낼 때까지 기다립니다. 백그라운드 서브에이전트가 끝난 뒤 이어지는 턴도 stdin으로 control_response를 받아야 하기 때문입니다. 다만 `result` 이후 새 턴 없이 `running` 상태만 이어지는 대기에는 상한이 있습니다. 기본 10분이고 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`로 바꿀 수 있습니다.

### ⑫ 종료와 정리
- stdout이 EOF가 되면 transport가 `process.wait()`를 합니다. 종료 코드가 0이 아니면 `ProcessError`를 냅니다(`subprocess_cli.py:1105`). 직전에 `is_error=True`인 result가 있었다면 `Query`가 이를 더 구체적인 `ResultError`로 바꿉니다(`query.py:575`).
- 읽기 루프의 `finally`가 `{"type":"end"}` 신호를 보내고, 그러면 `receive_messages()`가 끝납니다.
- `_process_query_inner`의 `finally`에서 `query.close()`가 실행됩니다(`query.py:1204`). 자식 태스크를 취소하고, MCP 브리지를 닫고, 읽기 태스크를 정리한 뒤 `transport.close()`를 부릅니다. `transport.close()`는 stdin을 닫고 5초 동안 정상 종료를 기다립니다. 그래도 안 끝나면 `terminate()` 후 5초, 그다음 `kill()`로 넘어갑니다(`subprocess_cli.py:984-1001`). 이 과정 전체가 `CancelScope(shield=True)` 안에서 돌기 때문에, 호출 쪽이 취소되더라도 자식 프로세스가 좀비로 남지 않습니다.

---

## 3. 시퀀스 요약

```
User          query()/InternalClient      Query                 SubprocessCLITransport     claude CLI
 │ query(...) ──▶│                          │                         │                       │
 │               │ _configure_can_use_tool  │                         │                       │
 │               │ connect() ───────────────────────────────────────▶ │ find_cli, build argv  │
 │               │                          │                         │ open_process ────────▶│ (spawn)
 │               │ Query(...) ─────────────▶│                         │                       │
 │               │ start() ────────────────▶│ read loop task          │◀─── stdout NDJSON ────│
 │               │ initialize() ───────────▶│ control_request ───────▶│ stdin ───────────────▶│
 │               │                          │◀── control_response ────│◀──────────────────────│
 │               │ write(user msg) ─────────────────────────────────▶ │ stdin ───────────────▶│ 에이전트 루프
 │               │                          │◀── control_request(can_use_tool/hook/mcp) ──────│
 │               │                          │ 콜백 실행 → control_response ──────────────────▶│
 │◀── Message ───│◀── parse_message ────────│◀── assistant/user/system ───────────────────────│
 │◀── Result ────│◀─────────────────────────│◀── result (+ session_state idle) ───────────────│
 │               │                          │ end_input() ───────────▶│ stdin EOF ───────────▶│ 종료
 │               │ finally: close() ───────▶│ transport.close() ─────▶│ wait/terminate/kill   │
```

---

## 4. 알아두면 좋은 설계 포인트

- **항상 스트리밍 모드**: 문자열 프롬프트여도 `--input-format stream-json`을 씁니다. agents나 hooks 같은 큰 설정은 argv가 아니라 initialize 메시지로 보냅니다. TS SDK와 같은 방식입니다.
- **Transport 추상화**: `query(transport=...)`로 원격 CLI 같은 다른 전송을 끼울 수 있습니다. 이때 CLI 플래그로 변환되는 옵션(model, cwd, permission_mode 등)은 적용되지 않고, initialize로 가는 설정만 적용됩니다(`query.py:63-70` docstring).
- **anyio 기반**: asyncio와 trio 모두에서 돌아갑니다. 태스크는 `spawn_detached`로 띄워서 trio의 태스크 소속 문제를 피합니다.
- **`query()`와 `ClaudeSDKClient`의 차이**: `query()`는 프롬프트를 보낸 뒤 런이 끝나면 알아서 stdin을 닫는 일회성 호출입니다. `ClaudeSDKClient`는 stdin을 계속 열어두고 `query()`로 후속 메시지를 보내며, `interrupt()`, `set_model()`, `set_permission_mode()` 같은 SDK→CLI 컨트롤 요청도 쓸 수 있습니다.

특정 부분, 예를 들어 SDK MCP 브리지의 JSON-RPC 처리나 세션 복원(`session_resume.py`)을 더 깊게 보고 싶으면 말씀해 주세요.