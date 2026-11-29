# claude-agent-sdk-python 아키텍처와 `query()` 호출 흐름

## 한 줄 요약

이 SDK는 Claude Code CLI(`claude`)를 자식 프로세스로 띄웁니다. 그 프로세스와 **stdin/stdout으로 NDJSON**(한 줄에 JSON 하나)을 주고받는 얇은 래퍼입니다. 모델 호출, 도구 실행, 세션 관리는 모두 CLI가 맡습니다. Python 쪽은 세 가지 일만 합니다.
- 옵션을 CLI 인자로 바꾼다.
- 제어 프로토콜(control protocol)을 처리한다.
- CLI가 보낸 메시지를 타입이 있는 객체로 파싱한다.

## 1. 레이어 구조

```
┌─────────────────────────────────────────────────────────────┐
│ 공개 API                                                     │
│  query.py: query()            client.py: ClaudeSDKClient    │
│  types.py: ClaudeAgentOptions, Message 타입들 (3000줄)         │
│  __init__.py: tool(), create_sdk_mcp_server() (인프로세스 MCP) │
└───────────────┬─────────────────────────────┬───────────────┘
                │                             │
┌───────────────▼──────────────┐              │ (직접 Query 조립)
│ _internal/client.py          │              │
│  InternalClient.process_query│              │
└───────────────┬──────────────┘              │
┌───────────────▼─────────────────────────────▼───────────────┐
│ _internal/query.py: Query  ← 제어 프로토콜 계층                  │
│  - control_request/response 라우팅, initialize 핸드셰이크        │
│  - hook / can_use_tool / SDK MCP 콜백 처리                     │
│  - stdin을 언제 닫을지 결정하는 "run 종료" 판단                    │
└───────────────┬─────────────────────────────────────────────┘
┌───────────────▼─────────────────────────────────────────────┐
│ _internal/transport/: Transport(ABC) ← 원시 I/O 계층            │
│  subprocess_cli.py: SubprocessCLITransport                   │
│   - CLI 탐색, argv 조립, 프로세스 spawn/종료, NDJSON 프레이밍       │
└───────────────┬─────────────────────────────────────────────┘
                ▼  stdin / stdout (stream-json)
            claude CLI 프로세스
```

나머지 보조 모듈은 다음과 같습니다.
- `message_parser.py`: dict를 `AssistantMessage`, `ResultMessage` 같은 dataclass로 바꿉니다.
- `sdk_mcp_bridge.py`: CLI가 보낸 `mcp_message` 제어 요청을 인프로세스 `mcp.server.Server`로 연결합니다.
- `session_store.py`, `session_resume.py`, `transcript_mirror_batcher.py`: 외부 `SessionStore`에 대화 기록을 미러링하고, 저장된 세션을 복원합니다.
- `sessions.py`, `session_mutations.py`: 디스크에 있는 세션 파일을 조회하고 수정하는 유틸입니다.
- `_task_compat.py`: asyncio와 trio 양쪽에서 동작하는 `spawn_detached`입니다. anyio 기반입니다.

`query()`와 `ClaudeSDKClient`는 결국 같은 부품(`SubprocessCLITransport`와 `Query`)을 조립합니다. 차이는 수명입니다. `query()`는 한 번 쓰고 닫습니다. `ClaudeSDKClient`는 연결을 유지하고 `interrupt`, `set_model` 같은 기능을 씁니다. 그래서 `client.py:141` `_connect_inner`와 `_internal/client.py:73` `_process_query_inner`는 내용이 거의 같습니다.

## 2. `query()` 한 번의 흐름

예시로 `async for m in query(prompt="hi", options=opts)`를 따라가 보겠습니다.

### ① 진입: `query.py:124`
`options`가 없으면 기본값을 채웁니다. 그다음 `InternalClient().process_query()`가 내놓는 메시지를 그대로 yield합니다.

### ② 사전 준비: `_internal/client.py:34`
- `validate_session_store_options()`: 잘못된 옵션 조합이면 프로세스를 띄우기 전에 바로 실패합니다.
- `materialize_resume_session()`: `resume`과 `session_store`를 같이 쓰는 경우입니다. store에 있는 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다. 커스텀 transport를 쓰면 이 단계는 건너뜁니다.
- `finally`의 정리 순서가 중요합니다. 먼저 `inner.aclose()`로 서브프로세스를 끝내고, 그다음에 임시 디렉터리를 지웁니다. 이 디렉터리에는 `.credentials.json` 사본이 들어 있습니다. PEP 533 문제 때문에 `aclose()`를 명시적으로 호출합니다.

### ③ 옵션 가공과 transport 생성: `client.py:81-98`
- `_configure_can_use_tool()`(`types.py:2383`): `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꿉니다. 그러면 CLI가 권한 요청을 stdout의 제어 메시지로 보냅니다.
- `SubprocessCLITransport(prompt, options)`를 만들고 `connect()`를 호출합니다.

### ④ CLI 프로세스 spawn: `subprocess_cli.py:746`
1. **CLI 찾기**(`_find_cli`, :272). 패키지 안의 `_bundled/claude`를 먼저 봅니다. 없으면 `shutil.which("claude")`, 그것도 없으면 `~/.npm-global/bin` 같은 알려진 경로를 차례로 봅니다.
2. **argv 조립**(`_build_command`, :519).
   ```
   claude --output-format stream-json --verbose
          --system-prompt ... --model ... --permission-mode ...
          --allowedTools ... --mcp-config '{"mcpServers":{...}}'
          --resume=<id> ...  --input-format stream-json
   ```
   - 입력과 출력은 **항상 `stream-json`**입니다. 문자열 프롬프트도 argv로 넘기지 않고 stdin으로 씁니다. 그래서 생성자가 받은 `self._prompt`는 저장만 되고 쓰이지 않습니다.
   - SDK MCP 서버는 `instance` 필드를 뺀 설정만 `--mcp-config`로 넘깁니다.
   - `agents`는 CLI 플래그로 넘기지 않고 initialize 요청에 담아 보냅니다.
   - `--resume=...`은 `=` 형식으로 씁니다. 값이 `-`로 시작할 때 플래그가 주입되는 것을 막기 위해서입니다.
3. **환경변수 구성**. `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다. 상속받은 `CLAUDECODE`는 지우고, OTEL `TRACEPARENT`는 전파합니다. `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`도 넣는데, CLI에 `session_state_changed` 이벤트를 보내 달라고 요청하는 값입니다.
4. `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE 또는 None)`로 실행합니다. stderr는 `options.stderr` 콜백이 있을 때만 파이프로 받습니다. 띄운 프로세스는 `_ACTIVE_CHILDREN`에 등록해서 atexit reaper가 정리할 수 있게 합니다.

### ⑤ Query 생성과 읽기 루프 시작: `client.py:140-175`
- 옵션에서 SDK MCP 서버 인스턴스, hooks, agents를 꺼내 `Query`를 만듭니다. `is_streaming_mode=True`로 고정입니다.
- `query.start()`는 백그라운드 태스크 `_read_messages()`(`_internal/query.py:442`)를 띄웁니다.

`_read_messages`가 이 SDK의 중심입니다. stdout에서 들어온 줄을 종류별로 나눕니다.

| stdout `type` | 처리 |
|---|---|
| `control_response` | 대기 중인 `_send_control_request`의 Event를 깨워 응답을 넘김 |
| `control_request` | CLI→SDK 요청. `_handle_control_request`를 별도 태스크로 실행 |
| `control_cancel_request` | 진행 중인 핸들러 태스크를 cancel |
| `transcript_mirror` | SessionStore batcher로 보냄. 사용자에게는 노출하지 않음 |
| `system` / `result` / `assistant`... | 태스크 수명주기와 세션 상태를 추적한 뒤 메모리 스트림(버퍼 100)으로 보냄 |

스트림이 끝나거나 예외가 나면 `{"type":"error"}`나 `{"type":"end"}` 센티널을 넣습니다. CLI가 `is_error` result를 보낸 뒤 exit 1로 끝나면, 의미 없는 `ProcessError` 대신 `ResultError`로 바꿔서 올립니다.

transport 쪽 `_read_messages_impl`(`subprocess_cli.py:1056`)은 바이트 청크를 `_LineFramer`로 줄 단위로 자르고 `json.loads` 합니다. 한 줄이 `max_buffer_size`를 넘으면 `SDKJSONDecodeError`를 냅니다. EOF가 오면 `process.wait()`로 종료 코드를 확인합니다.

### ⑥ initialize 핸드셰이크: `_internal/query.py:339`
stdin으로 아래 요청을 씁니다.
```json
{"type":"control_request","request_id":"req_1_ab12cd34",
 "request":{"subtype":"initialize","hooks":{"PreToolUse":[{"matcher":"Bash","hookCallbackIds":["hook_0"]}]},
            "agents":{...},"skills":[...]}}
```
- Python의 hook 함수는 직렬화할 수 없습니다. 그래서 `hook_N`이라는 ID만 보내고, 실제 함수는 `self.hook_callbacks`에 보관합니다.
- 응답은 `anyio.Event`로 기다립니다. 타임아웃은 기본 60초이고 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`으로 조정할 수 있습니다.
- `on_failure="block"` hook이 있는데 CLI가 이 기능을 지원하지 않으면 `CLIConnectionError`를 냅니다. 실패해도 막히지 않는 "fail open"을 막기 위해서입니다.

### ⑦ 프롬프트 전송: `client.py:181-201`
- **문자열 프롬프트**는 `{"type":"user","message":{"role":"user","content":"hi"},...}` 한 줄을 stdin에 쓰고, `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다.
- **AsyncIterable 프롬프트**는 `stream_input()`이 하나씩 쓴 다음, 같은 대기 로직으로 넘어갑니다.

### ⑧ 실행 중 CLI가 SDK를 호출할 때 (양방향): `_internal/query.py:631`
CLI가 도구를 쓰다가 Python 쪽 판단이 필요하면 stdout으로 `control_request`를 보냅니다.
- `can_use_tool`: 사용자 콜백을 호출하고, `PermissionResultAllow`/`Deny`를 `{"behavior":"allow","updatedInput":...}` 형태로 바꿉니다.
- `hook_callback`: `callback_id`로 함수를 찾아 실행합니다. `async_`나 `continue_` 같은 키는 `async`, `continue`로 바꿉니다.
- `mcp_message`: `SdkMcpBridge`가 JSON-RPC를 인프로세스 MCP 서버에 넘깁니다. `@tool`로 정의한 Python 함수가 여기서 실행됩니다.

결과는 `control_response`로 stdin에 씁니다. 그동안 CLI는 응답이 올 때까지 기다립니다.

### ⑨ stdin을 언제 닫을지: `_internal/query.py:1108`
코드에서 가장 복잡한 부분입니다.
- hooks, `can_use_tool`, SDK MCP가 **하나도 없으면** 첫 `result`에서 바로 stdin을 닫습니다. CLI는 EOF를 받으면 종료합니다.
- **하나라도 있으면** 일찍 닫을 수 없습니다. 백그라운드 에이전트가 `result` 이후에도 제어 요청을 보낼 수 있기 때문입니다(#1088, #1190). 그래서 다음을 지켜봅니다.
  - `session_state_changed`가 `idle`이 되는지
  - 추적 중인 task(`_inflight_tasks`)가 남아 있는지
  - 상한 타이머(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`, 기본 10분)

  이 조건들을 보고 run 종료 이벤트를 발생시킨 뒤 `transport.end_input()`을 호출합니다.

### ⑩ 메시지 yield와 종료
- `query.receive_messages()`는 `end` 센티널을 받으면 멈추고, `error`를 받으면 예외를 다시 올립니다. 각 메시지는 `parse_message()`(`message_parser.py:50`)로 `UserMessage`, `AssistantMessage`(TextBlock/ToolUseBlock 등), `SystemMessage`, `ResultMessage`, `StreamEvent` 등으로 바뀝니다. 모르는 타입이면 `None`이라 건너뜁니다.
- 마지막 `finally`에서 `query.close()`가 shield된 스코프 안에서 다음을 수행합니다.
  1. mirror flush
  2. 자식 태스크 cancel
  3. MCP 브리지 종료
  4. 읽기 태스크 종료
  5. `transport.close()`
- `transport.close()`(`subprocess_cli.py:917`)는 stdin을 닫고 5초 동안 정상 종료를 기다립니다. 세션 파일을 다 쓸 시간을 주기 위해서입니다(#625). 안 끝나면 SIGTERM을 보내고 5초, 그래도 안 끝나면 SIGKILL을 보냅니다. 모든 await에 제한이 걸려 있어 최악의 경우 약 20초입니다.

## 3. 시퀀스 요약

```
User         query()/InternalClient        Query              Transport          claude CLI
 │ async for ──▶│ validate/materialize       │                   │                    │
 │              │── SubprocessCLITransport ──────────────────────▶│ connect()          │
 │              │                            │                   │── spawn(argv,env) ─▶│
 │              │── Query(...).start() ─────▶│ _read_messages 태스크│                    │
 │              │── initialize() ───────────▶│── control_request ─▶│── stdin ──────────▶│
 │              │                            │◀─ control_response ─│◀─ stdout ──────────│
 │              │── write(user msg) ─────────────────────────────▶│── stdin ──────────▶│
 │              │                            │◀─ control_request(can_use_tool/hook/mcp)─│
 │              │                            │── 콜백 실행 → control_response ─────────▶│
 │◀─ Message ───│◀─ parse_message ◀── stream ◀─ assistant/result ─│◀─ stdout ──────────│
 │              │                            │ run 종료 판단 → end_input() ──▶ stdin EOF │
 │              │── finally: query.close() ─▶│── transport.close() ▶ wait/TERM/KILL ───▶│
```

## 알아두면 좋은 점
- **`transport=`로 커스텀 Transport를 넘기면** CLI 플래그로 바뀌는 옵션(model, cwd, permission_mode, tools 등)은 **적용되지 않습니다**. argv를 조립하는 일은 `SubprocessCLITransport`만 하기 때문입니다. initialize 요청으로 보내는 hooks, agents, skills는 그대로 동작합니다. `query.py:63` docstring에도 이렇게 적혀 있습니다.
- 대부분의 설계 결정에 "TypeScript SDK와 동일하게"라는 주석이 붙어 있습니다. 두 SDK가 같은 CLI 프로토콜을 쓰기 때문에 동작을 맞춰 두고 있습니다.

`sdk_mcp_bridge`나 세션 resume/mirror 경로도 같은 수준으로 더 자세히 정리해 드릴 수 있습니다.