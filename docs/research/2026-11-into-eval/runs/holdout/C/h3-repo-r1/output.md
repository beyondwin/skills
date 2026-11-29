`claude-agent-sdk-python`는 Python 코드에서 Claude Code CLI(`claude`)를 하위 프로세스로 띄우고, 둘이 stdin/stdout으로 JSON을 한 줄씩 주고받게 해 주는 래퍼입니다.

`query()` 흐름의 핵심부터 말하면, 문자열 프롬프트도 CLI 인자로 넘기지 않습니다. CLI는 항상 `--input-format stream-json` 모드로 뜨고(`subprocess_cli.py:740-742`), SDK는 먼저 `initialize` 제어 요청을 보낸 뒤 프롬프트를 stdin에 JSON 한 줄로 씁니다(`_internal/client.py:175-197`).

## 전체 구조

```
사용자 코드 ─1→ query() / InternalClient ─2→ Query (제어 프로토콜) ─3,4→ SubprocessCLITransport ─→ claude CLI 프로세스
   ↑                                            │                                  │ stdin: control_request, user 메시지
   └──── Message 객체 ←─5── parse_message ←─5── 라우팅 ←─5── NDJSON 줄 ←─5──────────┘ stdout: assistant, result, control_request…
```

| 상자 | 하는 일 |
|---|---|
| `query()` / `InternalClient` | 옵션을 확인하고, 아래 층을 조립하고, 끝나면 정리합니다 |
| `Query` | 제어 프로토콜을 맡습니다. 요청과 응답을 짝짓고, 훅·권한·SDK MCP 요청에 답하고, stdin을 언제 닫을지 정합니다 |
| `Transport` (`SubprocessCLITransport`) | 원시 I/O를 맡습니다. CLI를 찾아 실행하고, stdin에 쓰고, stdout을 줄 단위로 끊어 읽고, 프로세스를 종료합니다 |
| `message_parser` | dict를 `AssistantMessage`, `ResultMessage` 같은 타입 객체로 바꿉니다 |

## query() 한 번 따라가기
예: `query(prompt="2+2는?")` (예시)

1. **진입**
   - `query()`가 `InternalClient().process_query()`를 부릅니다(`query.py:124-132`).
   - session_store 옵션 조합을 검사합니다. resume과 store를 같이 쓰면 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다(`_internal/client.py:44-53`).

2. **CLI 실행**(`transport.connect()`)
   - CLI를 찾는 순서는 번들된 `_bundled/claude` → PATH의 `claude` → 알려진 설치 경로입니다(`subprocess_cli.py:272-343`).
   - `_build_command()`가 옵션을 플래그로 바꿉니다: `claude --output-format stream-json --verbose [--model …] [--permission-mode …] … --input-format stream-json`(`519-744`).
   - 환경 변수 `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다. 부모 프로세스의 `CLAUDECODE`는 뺍니다(`764-770`).
   - `anyio.open_process`로 stdin/stdout을 PIPE로 열어 실행합니다. stderr는 콜백이 있을 때만 엽니다(`826-836`).

3. **읽기 시작과 핸드셰이크**
   - `Query.start()`가 `_read_messages`를 백그라운드 태스크로 띄웁니다(`_internal/query.py:419-422`).
   - 이어서 `initialize()`가 `{"type":"control_request","request":{"subtype":"initialize","hooks":…,"agents":…}}`를 stdin에 씁니다. 훅 콜백은 `hook_0`, `hook_1` 같은 ID로만 보냅니다(`339-417`).
   - 응답은 `request_id`로 짝지어 기다립니다. 기본 60초이고 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT`으로 늘릴 수 있습니다(`761-806`, `_internal/client.py:132-135`).

4. **프롬프트 전송과 stdin 닫기**
   - `{"type":"user","message":{"role":"user","content":"2+2는?"},…}` 한 줄을 씁니다(`_internal/client.py:184-197`).
   - 그다음 `wait_for_result_and_end_input()`이 돕니다. 훅·`can_use_tool`·SDK MCP 서버가 없으면 stdin을 바로 닫습니다. 하나라도 있으면 CLI가 `idle`을 알릴 때까지 열어 둡니다(`_internal/query.py:1096-1146`).

5. **응답 받기**
   - stdout의 조각은 `_LineFramer`가 줄로 맞추고, `_parse_stdout_line`이 JSON으로 바꿉니다(`subprocess_cli.py:177-235`, `1056-1083`).
   - `Query._read_messages`가 타입별로 나눕니다(`_internal/query.py:442-560`):
     - `control_response`: 기다리던 요청을 깨웁니다.
     - `control_request`: 권한·훅·MCP 처리기로 보냅니다. 처리기는 답을 stdin에 씁니다.
     - `transcript_mirror`: session store 배처로 보냅니다.
     - 나머지: 버퍼 100짜리 메모리 스트림에 넣습니다.
   - 스트림에서 꺼낸 것은 `parse_message`를 거쳐 사용자에게 yield됩니다(`_internal/client.py:204-207`).
   - stdout이 EOF가 되면 종료 코드를 확인합니다. `finally`에서 `query.close()` → `transport.close()`가 돌아 프로세스를 거둡니다.

## 기억할 것

1. **문자열 프롬프트도 stdin으로 갑니다.** SDK 안에서는 늘 스트리밍 모드입니다(`_internal/client.py:138-142`). agents처럼 큰 설정을 CLI 플래그가 아니라 `initialize`로 보내려는 설계입니다(`subprocess_cli.py:675-676`).
2. **docstring은 `query()`를 "단방향"이라고 하지만 실제 프로토콜은 양방향입니다.** CLI가 stdout으로 `can_use_tool`·`hook_callback`·`mcp_message`를 묻고, SDK가 stdin으로 답합니다(`_internal/query.py:631-759`). 그래서 이런 기능을 쓰면 stdin을 일찍 닫지 않습니다.
3. **`query()`와 `ClaudeSDKClient`는 아래 층이 같습니다.** 둘 다 같은 `Query`와 `SubprocessCLITransport`를 거의 같은 방식으로 조립합니다(`client.py:150-244`). 다른 것은 연결을 얼마나 오래 들고 있느냐, 그리고 interrupt나 후속 메시지를 보낼 수 있느냐입니다.

## 코드 지도

| 하는 일 | 위치 |
|---|---|
| 공개 API와 내보내기, `@tool`, `create_sdk_mcp_server` | `__init__.py` |
| 한 번 쓰고 끝내는 `query()` | `query.py` → `_internal/client.py` |
| 대화형 클라이언트 | `client.py` (`ClaudeSDKClient`) |
| 제어 프로토콜, stdin 닫는 시점, 실행 종료 판단 | `_internal/query.py` |
| CLI 찾기, 플래그 만들기, 프로세스 I/O와 종료 | `_internal/transport/subprocess_cli.py` |
| Transport 추상 클래스(직접 구현해 갈아 끼울 수 있음) | `_internal/transport/__init__.py` |
| JSON → 타입 객체 | `_internal/message_parser.py`, `types.py` |
| 프로세스 안 MCP 서버 연결 | `_internal/sdk_mcp_bridge.py` |
| 세션 목록·수정·store 미러링·resume | `_internal/sessions.py`, `session_mutations.py`, `transcript_mirror_batcher.py`, `session_resume.py` |
| 오류 타입 | `_errors.py` |
| CLI 바이너리 번들링 | `scripts/download_cli.py`, `scripts/build_wheel.py` |

## 상황별 동작

| 이럴 때 | 이렇게 |
|---|---|
| CLI가 없을 때 | `CLINotFoundError`와 설치 안내 (`subprocess_cli.py:321-328`) |
| `cwd`가 없는 경로일 때 | `CLIConnectionError("Working directory does not exist")` (`856-863`) |
| stdout에 JSON이 아닌 줄이 올 때 | 건너뜁니다 (`227-229`) |
| `{`로 시작하는데 파싱이 안 될 때 | `CLIJSONDecodeError` (`231-234`) |
| 메시지 하나가 1MB를 넘을 때 | 오류. `max_buffer_size`로 바꿀 수 있습니다 (`42`, `1065-1073`) |
| 모르는 메시지 타입이 올 때 | 건너뜁니다. 새 CLI가 와도 죽지 않게 하려는 것입니다 (`message_parser.py:395-401`) |
| CLI가 0이 아닌 코드로 끝날 때 | `ProcessError`. 직전에 `is_error` result가 있었으면 그 내용을 담은 `ResultError`로 바꿉니다 (`_internal/query.py:566-608`) |
| `can_use_tool` 요청이 왔는데 콜백이 없을 때 | CLI에 error 응답을 보냅니다 (`644-645`, `749-759`) |
| `idle`이 안 올 때 | result 뒤 10분(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 지나면 실행을 끝냅니다 (`59-62`, `1030-1088`) |
| 닫을 때 | stdin을 닫고 5초 기다립니다 → SIGTERM 후 5초 → SIGKILL (`subprocess_cli.py:979-1001`) |
| 파이썬 프로세스가 먼저 끝날 때 | `atexit`가 남은 CLI에 SIGTERM을 보냅니다 (`72-82`) |
| `transport=`를 직접 넘길 때 | 모델·cwd 같은 CLI 플래그 옵션은 적용되지 않습니다. store 기반 resume도 건너뜁니다 (`query.py:63-70`) |

## 불변 규칙

- stdin 쓰기와 닫기는 `_write_lock` 안에서만 합니다 (`subprocess_cli.py:1018-1050`).
- 외부 입력이 들어올 수 있는 값(`resume`, `session_id` 등)은 `--flag=value` 형태로만 붙입니다. `-`로 시작하는 값이 다른 플래그로 해석되는 것을 막기 위해서입니다 (`591-604`).
- 제어 메시지(`control_*`, `transcript_mirror`, `sdk_host_only` 상태 프레임)는 사용자 스트림에 나오지 않습니다 (`_internal/query.py:452-506`).
- 정리 작업은 취소 중에도 끝까지 돕니다. `close()`는 shield된 취소 범위 안에서 돌고, 그 안의 await에는 모두 시간 제한이 있습니다 (`_internal/query.py:1204-1237`, `subprocess_cli.py:917-1016`).

---
**읽은 것:** `query.py`, `_internal/client.py`, `_internal/query.py`(주요 함수), `transport/__init__.py`·`subprocess_cli.py` 전체, `message_parser.py` 앞부분, `client.py`의 `connect` 부분, 세션 모듈들의 docstring, `CLAUDE.md`.
**못 읽은 것:** `types.py` 본문(`_configure_can_use_tool` 포함), 세션 모듈 본문, `sdk_mcp_bridge.py` 본문, 테스트와 스크립트.