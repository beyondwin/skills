`claude-agent-sdk-python`은 파이썬에서 Claude Code CLI(`claude`)를 자식 프로세스로 띄우고, stdin/stdout으로 JSON을 한 줄씩 주고받는 라이브러리입니다.

`query()`를 한 번 부르면 SDK가 CLI를 하나 띄웁니다. 그다음 stdin에 초기화 요청과 프롬프트를 각각 JSON 한 줄로 씁니다. 그러고는 stdout에서 나오는 줄을 읽어 `Message` 객체로 바꿔 돌려줍니다.

## 전체 구조

```
 가는 길 →
[① query() / ClaudeSDKClient] →① [InternalClient: 옵션 조립] →②③④ [Query: 제어 프로토콜] →②③④ [SubprocessCLITransport: 프로세스·파이프] ⇄ [claude CLI]
                                                                                                                  │
 돌아오는 길 ↓                                                                                                    ⑤ stdout NDJSON
 Message ← parse_message ← Query._read_messages가 일반 메시지만 넘김 ← Transport.read_messages가 줄 단위로 자름 ←─┘
```

| 상자 | 하는 일 | 파일 |
|---|---|---|
| 공개 API | `query()`는 한 번 묻고 끝냅니다. `ClaudeSDKClient`는 대화를 이어 가고 중단(interrupt)도 할 수 있습니다 | `query.py`, `client.py`, `types.py` |
| InternalClient | 옵션을 검증합니다. 그다음 Transport와 Query를 만들어 연결합니다 | `_internal/client.py` |
| Query | 오가는 메시지를 나눠 보냅니다. `control_request`/`control_response`는 여기서 처리하고, 나머지는 사용자에게 넘깁니다 | `_internal/query.py` |
| Transport | CLI를 찾아 실행합니다. stdin에 쓰고, stdout을 줄 단위로 읽고, 프로세스를 종료합니다 | `_internal/transport/subprocess_cli.py` |
| 곁가지 | dict를 타입 있는 `Message`로 바꾸기(`message_parser.py`), 프로세스 안에서 도는 MCP 서버(`sdk_mcp_bridge.py`), 세션 파일 목록 보기·수정(`sessions.py` 등) | `_internal/` |

`ClaudeSDKClient`도 같은 Query와 Transport를 씁니다(`client.py:163`, `client.py:208`).

## 요청 하나 따라가기: `query(prompt="2+2는?")` (예시)

1. **진입** — `options`가 없으면 기본값을 넣고 `InternalClient.process_query()`로 넘깁니다. 여기서 `session_store` 옵션을 검증합니다. resume을 쓰면 store에서 세션을 꺼내 임시 config 폴더에 풀어 놓습니다(`query.py:124-132`, `_internal/client.py:44-54`).
2. **CLI 실행** — `SubprocessCLITransport.connect()`가 CLI를 찾습니다. 순서는 `options.cli_path` → 패키지에 들어 있는 `_bundled/claude` → `which claude` → 잘 알려진 설치 경로입니다(`subprocess_cli.py:272-305`). 그다음 명령을 조립합니다.
   `claude --output-format stream-json --verbose [옵션을 바꾼 플래그…] --input-format stream-json`(`:523`, `:742`)
   환경 변수에 `CLAUDE_CODE_ENTRYPOINT=sdk-py`를 넣고, `anyio.open_process`로 stdin과 stdout을 파이프로 연결해 띄웁니다(`:765-836`).
3. **초기화 핸드셰이크** — `Query.start()`가 stdout 읽기 태스크를 띄웁니다. 이어서 `initialize()`가 stdin에 다음 한 줄을 씁니다.
   `{"type":"control_request","request_id":"req_1_…","request":{"subtype":"initialize","hooks":…,"agents":…}}`
   그리고 같은 `request_id`의 `control_response`가 올 때까지 기다립니다. 기다리는 시간은 최소 60초입니다(`_internal/query.py:339-417`, `:761-806`).
4. **프롬프트 전송** — 프롬프트가 문자열이면 다음 한 줄을 stdin에 씁니다.
   `{"type":"user","message":{"role":"user","content":"2+2는?"},…}`
   그다음 "결과를 기다렸다가 stdin을 닫는" 작업을 백그라운드로 띄웁니다(`_internal/client.py:181-198`, `_internal/query.py:1108-1146`). 프롬프트가 async iterable이면 `stream_input()`이 하나씩 이어서 씁니다.
5. **응답 받기와 종료** — CLI는 stdout에 NDJSON(한 줄에 JSON 하나)을 씁니다. Transport는 이를 줄 단위로 자르고, 한 줄이 1MB를 넘으면 오류를 냅니다(`subprocess_cli.py:1056-1083`). Query는 줄마다 종류를 보고 나눕니다.
   - `control_*`: Query가 가로챕니다.
   - `assistant` / `result` 같은 일반 메시지: 버퍼 100개짜리 메모리 스트림에 넣습니다(`_internal/query.py:442-560`).
   스트림에서 꺼낸 dict는 `parse_message()`가 `AssistantMessage`, `ResultMessage` 같은 객체로 바꿔 yield합니다. 끝나면 `close()`가 stdin을 닫고 5초 기다립니다. 그래도 안 끝나면 SIGTERM, 다시 5초 뒤에 SIGKILL을 보냅니다(`subprocess_cli.py:984-1001`).

## 기억할 것

1. **`query()`도 내부에서는 항상 스트리밍 모드입니다.** 문자열 프롬프트도 CLI 인자로 가지 않고 stdin에 JSON 한 줄로 갑니다. agents나 hooks처럼 큰 설정은 `initialize` 요청에 실어 보냅니다(`_internal/client.py:138-142`).
2. **CLI가 SDK에 요청을 보내기도 합니다.** `can_use_tool`(권한 확인), `hook_callback`, `mcp_message`가 그렇습니다. Query는 이 요청을 받아 사용자 콜백을 실행하고, 결과를 `control_response`로 stdin에 다시 씁니다(`_internal/query.py:631-759`). 그래서 이런 콜백이 설정돼 있으면 `result`를 한 번 받았다고 stdin을 바로 닫지 않습니다. CLI가 `idle` 상태를 알릴 때까지 기다립니다. 다음 턴 없이 계속 `running`이면 기본 10분 뒤 실행을 끝냅니다(`:1096-1142`).
3. **`transport=`로 직접 만든 Transport를 주면** `options` 중 CLI 플래그가 되는 것(model, cwd, permission_mode, tools 등)은 적용되지 않습니다. hooks나 agents처럼 initialize로 가는 설정만 적용됩니다(`query.py:63-70`).

---
읽은 것: `query.py`, `_internal/client.py`, `_internal/query.py`(176–810, 1096–1284줄), `subprocess_cli.py`(238–347, 519–598, 735–1119줄), `transport/__init__.py`, `CLAUDE.md`.
함수 이름만 훑은 것: `message_parser.py`, `client.py`, `sessions.py`, `sdk_mcp_bridge.py`, `session_resume.py`.
안 읽은 것: `types.py`, `session_*` 내부, `tests/`, `e2e-tests/`.