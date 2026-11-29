# claude-agent-sdk-python 아키텍처와 `query()` 호출 흐름

## 1. 한 줄 요약

이 SDK는 에이전트 로직을 직접 구현하지 않습니다. **Claude Code CLI(`claude`)를 자식 프로세스로 띄우고, stdin/stdout으로 NDJSON(한 줄에 JSON 하나)을 주고받는 클라이언트**입니다. 모델 호출, 도구 실행, 세션 파일 기록은 CLI가 맡습니다. SDK가 하는 일은 세 가지입니다:
- 옵션을 CLI 플래그와 initialize 요청으로 변환
- CLI가 거꾸로 보내는 요청(권한 확인, 훅, 인프로세스 MCP 도구 호출)에 Python 콜백으로 답하기
- 출력을 타입이 있는 `Message` 객체로 바꾸기

## 2. 레이어 구조

```
┌──────────────────────────────────────────────────────────────┐
│ 공개 API                                                      │
│   query.py ── query()            (단방향, 일회성)             │
│   client.py ── ClaudeSDKClient   (양방향, 상태 유지, interrupt 등) │
│   __init__.py ── tool(), create_sdk_mcp_server(), 세션 함수 export │
│   types.py ── ClaudeAgentOptions, Message 타입, 훅/권한 타입   │
├──────────────────────────────────────────────────────────────┤
│ 오케스트레이션: _internal/client.py ── InternalClient          │
│   옵션 검증, Transport/Query 조립, 프롬프트 전송, 정리(cleanup) │
├──────────────────────────────────────────────────────────────┤
│ 제어 프로토콜: _internal/query.py ── Query                     │
│   initialize 핸드셰이크, control_request/response 라우팅,      │
│   훅·can_use_tool·SDK MCP 콜백 디스패치, stdin을 닫을 시점 판단 │
│   └ sdk_mcp_bridge.py ── 인프로세스 MCP 서버에 JSON-RPC 중계   │
├──────────────────────────────────────────────────────────────┤
│ 전송: _internal/transport/                                     │
│   __init__.py ── Transport (ABC: connect/write/read_messages/...) │
│   subprocess_cli.py ── SubprocessCLITransport                  │
│     CLI 탐색, argv 구성, env 구성, 프로세스 spawn, NDJSON 프레이밍 │
├──────────────────────────────────────────────────────────────┤
│ 파싱: _internal/message_parser.py ── dict를 Message 타입으로   │
└──────────────────────────────────────────────────────────────┘
          ▲ stdout (NDJSON)            │ stdin (NDJSON)
          │                            ▼
                 claude CLI 프로세스
```

**보조 모듈 (`query()`의 핵심 경로 밖)**
- `sessions.py`, `session_mutations.py`: `~/.claude/projects/<cwd>/*.jsonl`을 직접 읽고 씁니다. 세션 목록 조회, 메시지 조회, rename, tag, fork, delete를 CLI 없이 처리합니다.
- `session_store.py`, `session_resume.py`, `transcript_mirror_batcher.py`: 외부 `SessionStore` 연동입니다. resume할 때는 스토어 내용을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다. 실행 중에는 CLI가 보내는 `transcript_mirror` 프레임을 스토어로 미러링합니다.
- `_task_compat.py`: asyncio와 trio 양쪽에서 동작하는 detached task 유틸입니다.
- `_errors.py`: `CLINotFoundError`, `ProcessError`, `ResultError`, `CLIJSONDecodeError` 등의 예외를 정의합니다.

## 3. `query()` 한 번 호출할 때의 흐름

예시 호출: `async for m in query(prompt="hi", options=...)`

### ① 진입: `query.py:124-132`
`options`가 없으면 기본값을 만듭니다. 그다음 `InternalClient().process_query(...)`가 내주는 메시지를 그대로 yield합니다. 이 함수 자체에는 로직이 거의 없습니다.

### ② 사전 검증과 resume 준비: `_internal/client.py:34-71`
- `validate_session_store_options()`가 session_store 옵션 조합을 subprocess를 띄우기 전에 검증합니다.
- `resume`과 `session_store`를 함께 쓰면 `materialize_resume_session()`이 스토어의 세션을 임시 디렉터리에 씁니다. custom transport를 넘긴 경우에는 이 단계를 건너뜁니다.
- `finally`에서 inner generator를 명시적으로 `aclose()`합니다. 순서는 subprocess 종료가 먼저이고 임시 디렉터리 삭제가 나중입니다. 주석에 따르면 `async for` 본문에서 예외가 나도 iterator가 자동으로 닫히지 않기 때문입니다(PEP 533).

### ③ 옵션 정리와 Transport 생성: `_internal/client.py:81-98`
- `_configure_can_use_tool()`(`types.py:2383`): `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꿉니다. 이렇게 하면 CLI가 권한 질의를 제어 프로토콜로 보냅니다.
- `SubprocessCLITransport(prompt, options)`를 만들고 `connect()`를 호출합니다.

### ④ CLI 프로세스 spawn: `transport/subprocess_cli.py:746-870`
1. **CLI 탐색** (`_find_cli`, :272). 다음 순서로 찾습니다.
   - 패키지에 번들된 `_bundled/claude`
   - `shutil.which("claude")`
   - `~/.npm-global/bin`, `~/.local/bin` 같은 알려진 경로

   Windows에서는 `.bat`/`.cmd` 실행을 거부합니다(BatBadBut 대응, :394).
2. **argv 구성** (`_build_command`, :519). 항상 이 형태로 시작합니다.
   ```
   claude --output-format stream-json --verbose ... --input-format stream-json
   ```
   그 사이에 옵션이 플래그로 들어갑니다. 예: `--system-prompt`, `--allowedTools`, `--model`, `--permission-mode`, `--mcp-config`, `--resume=...`
   - SDK MCP 서버는 `instance` 필드를 빼고 설정만 `--mcp-config`에 넣습니다. 실제 서버 객체는 Python 프로세스에 남습니다.
   - `--resume`, `--session-id` 같은 값은 `--flag=value` 형태로 붙입니다. `-`로 시작하는 값이 별도 플래그로 해석되는 플래그 주입을 막기 위해서입니다.
   - 프롬프트는 argv에 넣지 않고 나중에 stdin으로 보냅니다.
3. **환경변수 구성** (:764-823)
   - `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`을 설정합니다.
   - `CLAUDECODE`를 제거합니다. 자식 CLI가 Claude Code 안에서 실행 중이라고 착각하지 않게 하려는 것입니다.
   - OTEL `TRACEPARENT`를 전파합니다.
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 설정합니다. 이 값이 있어야 CLI가 run 종료 판단에 쓰는 `session_state_changed` 프레임을 보냅니다.
4. **실행**: `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, ...)`로 띄웁니다(:828). 프로세스는 `_ACTIVE_CHILDREN`에 등록되고, Python이 종료될 때 atexit 훅이 SIGTERM을 보냅니다. stderr는 `options.stderr` 콜백이 있을 때만 파이프로 받습니다.

### ⑤ Query 생성과 읽기 루프 시작: `_internal/client.py:100-175`
- `mcp_servers` 중 `type == "sdk"`인 항목에서 Python 서버 인스턴스를 꺼냅니다. `agents`는 dict로 변환합니다.
- `Query(...)`를 만들고 `query.start()`를 호출합니다. 이때 `_read_messages()`가 백그라운드 태스크로 돌기 시작합니다(`_internal/query.py:419`).
- 읽기 루프(`_internal/query.py:442-629`)는 stdout의 각 프레임을 종류별로 처리합니다.

  | 프레임 type | 처리 |
  |---|---|
  | `control_response` | 대기 중인 요청을 `request_id`로 찾아 `anyio.Event`를 깨웁니다 |
  | `control_request` | 핸들러 태스크를 띄웁니다: `can_use_tool` / `hook_callback` / `mcp_message` |
  | `control_cancel_request` | 해당 핸들러 태스크를 취소합니다 |
  | `transcript_mirror` | SessionStore 배처로 보냅니다. 사용자에게는 넘기지 않습니다 |
  | `system` `session_state_changed` (`sdk_host_only`) | run 상태만 갱신하고 버립니다 |
  | 그 외 (`assistant`, `user`, `result`, `system`, `stream_event`…) | 메모리 스트림(버퍼 100)으로 보냅니다 |

### ⑥ initialize 핸드셰이크: `_internal/query.py:339-417`
`query()`도 내부적으로는 항상 streaming 모드로 동작합니다. 그래서 프롬프트보다 먼저 stdin에 아래 요청을 씁니다.
```json
{"type":"control_request","request_id":"req_1_ab12cd34",
 "request":{"subtype":"initialize","hooks":{...},"agents":{...},"skills":[...]}}
```
- 훅 콜백은 Python 함수라서 보낼 수 없습니다. 대신 `hook_0`, `hook_1` 같은 ID를 붙여 등록하고, CLI에는 ID만 보냅니다.
- `_send_control_request()`(:761)는 요청을 쓴 뒤 Event를 기다립니다. 타임아웃은 기본 60초이고, `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`으로 조절합니다. 응답은 ⑤의 읽기 루프가 넣어 줍니다.

### ⑦ 프롬프트 전송: `_internal/client.py:181-201`
- **문자열 프롬프트**: 아래 user 메시지 한 줄을 stdin에 쓰고, `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다.
  ```json
  {"type":"user","session_id":"","message":{"role":"user","content":"hi"},"parent_tool_use_id":null}
  ```
- **AsyncIterable 프롬프트**: `stream_input()`이 백그라운드에서 하나씩 씁니다.

### ⑧ 실행 중 CLI가 SDK에 거는 요청: `_internal/query.py:631-759`
CLI는 도구를 쓰기 전 권한 확인, 훅 이벤트 발생, SDK MCP 도구 호출 시점에 stdout으로 `control_request`를 보냅니다. 그리고 답이 올 때까지 기다립니다.
- `can_use_tool`: 사용자 콜백 결과를 `{"behavior":"allow","updatedInput":...}` 또는 `{"behavior":"deny",...}`로 돌려줍니다.
- `hook_callback`: `callback_id`로 Python 함수를 찾아 실행합니다. `async_`, `continue_` 같은 필드는 CLI 쪽 이름(`async`, `continue`)으로 바꿔서 보냅니다.
- `mcp_message`: `SdkMcpBridge`가 JSON-RPC를 인프로세스 MCP 서버로 넘기고 응답을 받아 옵니다.

성공이든 실패든 결과는 `control_response`로 stdin에 다시 씁니다.

### ⑨ 메시지 수신과 파싱: `_internal/client.py:204-207`
`query.receive_messages()`가 메모리 스트림에서 dict를 꺼내고, `parse_message()`(`message_parser.py:50`)가 이를 타입 객체로 바꿉니다. 결과는 `AssistantMessage`, `UserMessage`, `SystemMessage`/`Task*Message`, `ResultMessage`, `StreamEvent` 등입니다. 모르는 type은 `None`이 되어 건너뜁니다. 읽기 루프에서 예외가 나면 `{"type":"error"}`를 통해 사용자 쪽에서 원래 타입 그대로 다시 raise됩니다.

### ⑩ 종료: stdin 닫기부터 프로세스 정리까지
- **stdin을 닫는 시점** (`wait_for_result_and_end_input`, `_internal/query.py:1108`)
  - 훅, `can_use_tool`, SDK MCP가 모두 없으면 바로 닫습니다.
  - 하나라도 있으면 바로 닫을 수 없습니다. 이후 control 요청이 "Stream closed"로 실패하기 때문입니다. 그래서 `result`를 받은 뒤 CLI가 `idle`을 보낼 때까지 기다립니다. 백그라운드 태스크가 남아 있으면 그것도 기다립니다.
  - 무한 대기를 막기 위해 턴 사이 대기에 ceiling이 있습니다. 기본 10분입니다.
- **stdin EOF 이후**: CLI가 종료하면서 stdout을 닫습니다. 그러면 읽기 루프의 `finally`가 `{"type":"end"}`를 보내고, 사용자의 `async for`가 끝납니다.
- **비정상 종료 처리**: 종료 코드가 0이 아니면 `ProcessError`가 됩니다. 직전에 `is_error` result가 있었다면 그 내용을 담은 `ResultError`로 바꿔 던집니다(:575).
- **정리**: `query.close()`가 shield된 스코프에서 다음 순서로 진행합니다. 이 과정은 취소 중에도 끝까지 실행됩니다.
  1. 자식 태스크 취소
  2. MCP 브리지 종료
  3. 읽기 태스크 취소
  4. `transport.close()`: stdin을 닫고 5초 기다린 뒤 SIGTERM을 보냅니다. 다시 5초 안에 끝나지 않으면 SIGKILL을 보냅니다(`subprocess_cli.py:917`).

## 4. 시퀀스 요약

```
User          query()/InternalClient     Query(read loop)        Transport          claude CLI
 │ query(...) ─▶│                          │                       │                   │
 │              │── connect() ─────────────┼──────────────────────▶│ open_process ────▶│ (spawn)
 │              │── start() ──────────────▶│ read_messages() ◀─────│◀── stdout ────────│
 │              │── initialize() ─────────▶│── control_request ───▶│── stdin ─────────▶│
 │              │                          │◀─ control_response ───│◀──────────────────│
 │              │── write(user msg) ───────┼──────────────────────▶│──────────────────▶│
 │              │                          │◀─ control_request(can_use_tool/hook/mcp) ─│
 │              │                          │── (Python 콜백) → control_response ──────▶│
 │◀─ Message ───│◀─ receive_messages() ────│◀─ assistant / user / result ...           │
 │              │                          │  (idle 확인) → end_input() ──────────────▶│ stdin EOF → 종료
 │◀─ (루프 끝) ─│◀─ {"type":"end"} ────────│                       │                   │
 │              │── close() → terminate/kill (필요 시) ───────────▶│                   │
```

## 5. 설계 포인트

- **`query()`와 `ClaudeSDKClient`는 같은 엔진을 씁니다.** 둘 다 `SubprocessCLITransport`, `Query`, `parse_message`를 사용합니다. `query()`는 일회성으로 쓰기 좋게 감싼 형태이고, 프롬프트를 보낸 뒤 stdin 종료까지 자동으로 처리합니다. `ClaudeSDKClient`는 연결을 유지한 채 `interrupt`, `set_model` 같은 control 요청을 추가로 보낼 수 있습니다.
- **Transport가 교체 가능합니다.** `query(transport=...)`로 원격 CLI 연결 같은 구현을 넣을 수 있습니다. 다만 CLI 플래그로 변환되는 옵션(model, cwd, permission_mode 등)은 custom transport에 적용되지 않습니다. initialize로 보내는 것(hooks, agents 등)만 전달됩니다.
- **설정을 보내는 경로가 두 가지입니다.** 정적인 설정은 argv 플래그로 보냅니다. Python 객체에 묶여 있거나 크기가 큰 설정(hooks, agents, skills)은 initialize 요청으로 보냅니다. 주석에 따르면 TypeScript SDK와 동작을 맞춘 것입니다.
- **방어 코드가 많습니다.** 예를 들면 다음과 같습니다.
  - 청크 경계를 고려한 줄 프레이밍(`_LineFramer`)과 버퍼 1MB 제한
  - stdout에 섞여 나오는 JSON이 아닌 줄은 무시
  - Windows 명령줄 주입 방어
  - shield된 cleanup과 atexit 리퍼로 고아 프로세스 방지

더 보고 싶은 부분이 있으면 이어서 설명할게요. 예를 들어 `ClaudeSDKClient`가 `query()`와 어디서 갈라지는지, SDK MCP 도구 호출이 브리지를 거쳐 어떻게 처리되는지, session_store resume 경로 같은 것들이요.