**claude-agent-sdk-python은 Claude Code CLI(`claude`)를 자식 프로세스로 띄우고, 그 프로세스의 stdin/stdout으로 JSON 줄(NDJSON)을 주고받는 Python 래퍼입니다.** 요청은 Python 쪽에서 4개 층을 지나 CLI에 닿습니다. `query()` → `InternalClient` → `Query`(제어 프로토콜) → `SubprocessCLITransport`(프로세스) → `claude` CLI 순서입니다.

## 전체 구조

| 상자 | 하는 일 | 파일 |
|---|---|---|
| `query()` / `ClaudeSDKClient` | 공개 입구. 한 번 묻고 끝낼지(`query`), 연결을 붙잡고 계속 대화할지(`Client`)를 고름 | `query.py`, `client.py` |
| `InternalClient` | 옵션을 정리하고 부품을 조립함. 끝나면 정리까지 맡음 | `_internal/client.py` |
| `Query` | stdout에서 읽은 메시지를 대화 메시지와 제어 메시지로 나눔. 제어 요청(권한·훅·MCP)에 답함 | `_internal/query.py` |
| `SubprocessCLITransport` | CLI를 찾아 실행하고 stdin 쓰기, stdout 줄 읽기, 종료를 맡음 | `_internal/transport/subprocess_cli.py` |
| `parse_message` | dict를 `AssistantMessage`, `ResultMessage` 같은 타입 객체로 바꿈 | `_internal/message_parser.py` |

```
가는 길:     내 코드 ─①→ InternalClient ─②→ Transport ─② spawn→ claude CLI
                          Query ─③ stdin: initialize 요청 → user 메시지 →  CLI
돌아오는 길: CLI ─④ stdout NDJSON→ Transport → Query(나누기) ─⑤ Message→ 내 코드
                                                   └ control_request는 Query가 stdin으로 바로 답함(내 코드로 안 감)
```

## 요청 하나 따라가기: `query(prompt="2+2는?")` (예시)

1. **입구** (`query.py:124-132`): `options`가 없으면 `ClaudeAgentOptions()`로 채우고 `InternalClient().process_query()`에 넘깁니다. 넘기기 전에 `session_store` 옵션 조합을 검사합니다. resume이 걸려 있으면 저장된 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다(`_internal/client.py:44-53`).
2. **CLI 실행** (`_internal/client.py:88-98` → `subprocess_cli.py:746-836`)
   - CLI를 찾는 순서: 패키지에 든 `_bundled/claude` → `shutil.which("claude")` → `~/.npm-global/bin` 같은 알려진 경로(`:272-305`). 못 찾으면 `CLINotFoundError`가 납니다.
   - 실행 명령: `claude --output-format stream-json --verbose …옵션 플래그… --input-format stream-json`(`:523`, `:742`)
   - 환경 변수에 `CLAUDE_CODE_ENTRYPOINT=sdk-py`를 넣고, `anyio.open_process`로 stdin과 stdout을 PIPE로 연결해 띄웁니다.
3. **인사하고 질문 보내기** (`_internal/client.py:140-197`, `_internal/query.py:339-417`)
   - `Query.start()`가 stdout 읽기 태스크를 먼저 띄웁니다.
   - 이어서 `initialize()`가 stdin에 `{"type":"control_request","request":{"subtype":"initialize","hooks":…,"agents":…}}`를 씁니다. 같은 `request_id`가 붙은 `control_response`가 올 때까지 기다립니다(최소 60초).
   - 응답이 오면 `{"type":"user","message":{"role":"user","content":"2+2는?"}}` 한 줄을 stdin에 씁니다.
4. **읽고 나누기** (`subprocess_cli.py:1056-1083`, `_internal/query.py:442-560`)
   - Transport는 stdout을 줄 단위로 끊습니다. `{`로 시작하지 않는 줄은 버리고, 한 줄이 1MB를 넘으면 오류를 냅니다. 나머지 줄은 `json.loads`로 읽습니다.
   - `Query._read_messages`가 받은 메시지를 종류별로 보냅니다.

     | 종류 | 가는 곳 |
     |---|---|
     | `control_response` | 기다리던 요청을 깨움 |
     | `control_request` (`can_use_tool`, `hook_callback`, `mcp_message`) | 내 콜백을 실행하고 결과를 stdin으로 답함(`:631-759`) |
     | 그 밖(`assistant`, `result`, …) | 내부 메모리 스트림 |

5. **돌려주고 닫기** (`_internal/client.py:204-211`, `_internal/query.py:1108-1146`, `subprocess_cli.py:917-1016`)
   - 스트림의 dict는 `parse_message`를 거쳐 `AssistantMessage`("4"), `ResultMessage` 같은 객체가 되어 `yield`됩니다. 모르는 type은 `None`이 되어 건너뜁니다.
   - `result`가 오면 stdin을 닫습니다.
   - 마지막에 `close()`가 CLI를 정리합니다. stdin EOF 후 5초를 기다리고, 그래도 살아 있으면 SIGTERM을 보내고 5초, 그다음 SIGKILL 순서입니다.

## 기억할 것

1. **`query()`도 안에서는 늘 스트리밍 모드입니다.** 프롬프트를 CLI 인자로 넘기지 않고 stdin JSON으로 보냅니다(`_internal/client.py:138-142`). `ClaudeSDKClient`도 같은 `Query`와 `SubprocessCLITransport`를 씁니다(`client.py:163`, `:208`). 둘의 차이는 연결을 얼마나 오래 쥐고 있느냐뿐입니다.
2. **stdout은 대화 메시지와 제어 메시지가 섞인 양방향 채널입니다.** 그래서 hooks, `can_use_tool`, SDK MCP 서버 중 하나라도 있으면 `result`를 받은 뒤에도 바로 stdin을 닫지 않습니다. CLI가 "idle"이 될 때까지 열어 둡니다(`_internal/query.py:1096-1142`). 닫아 버리면 CLI 쪽 요청이 "Stream closed"로 실패합니다.
3. **`transport=`로 내 Transport를 넘기면 `options`의 CLI 플래그가 적용되지 않습니다.** model, cwd, permission_mode 같은 값이 여기에 해당하고, store 기반 resume도 건너뜁니다(`query.py:63-70`, `_internal/client.py:51-53`).

`query.py`, `_internal/client.py`, `_internal/query.py`(초기화, 읽기·나누기, 제어 요청 처리, 종료 부분), `subprocess_cli.py`(CLI 찾기, 실행, 읽기·쓰기, 닫기), `message_parser.py` 앞부분, `CLAUDE.md`를 읽었습니다. `types.py`, `sessions.py`와 세션 관련 모듈, `sdk_mcp_bridge.py`, `client.py` 본문, tests와 examples는 읽지 않았습니다.