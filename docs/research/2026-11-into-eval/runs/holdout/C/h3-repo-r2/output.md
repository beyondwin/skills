# claude-agent-sdk-python 아키텍처와 `query()`가 CLI까지 가는 길

이 저장소는 Claude Code CLI(`claude`)를 **자식 프로세스로 띄우고, stdin/stdout으로 한 줄에 JSON 하나씩(NDJSON) 주고받는 Python 래퍼**입니다. 모델을 직접 부르지 않고 CLI에게 일을 맡깁니다.

**물어보신 것부터:** `query(prompt="What is the capital of France?")`를 한 번 부르면 이렇게 흘러갑니다. ① 옵션을 정리하고 ② `claude --output-format stream-json --input-format stream-json …` 프로세스를 띄웁니다. ③ stdin으로 `initialize` 제어 요청을 보내 핸드셰이크를 하고 ④ 프롬프트를 `{"type":"user",…}` 한 줄로 씁니다. ⑤ stdout에서 읽은 줄 가운데 제어 메시지는 SDK가 처리하고, 나머지만 `Message` 객체로 바꿔 돌려줍니다. 프롬프트는 문자열이어도 argv로 가지 않고 **stdin으로** 갑니다.

---

## 전체 구조

```
 [내 코드]  ─1 prompt, options─▶  [query() / InternalClient]  ─2 argv, env─▶  [SubprocessCLITransport]  ─3·4 stdin: control_request, user 메시지─▶  [claude CLI 프로세스]
                                                                                                                                                   │
                                                                                                                                        5 stdout: NDJSON 한 줄씩
                                                                                                                                                   ▼
 [내 코드]  ◀─5 Message 객체─  parse_message  ◀─ 일반 메시지 ─  [Query: 읽기 루프 + 제어 프로토콜]  ─ control_response (stdin으로) ─▶ CLI
```

- **InternalClient**: 옵션을 검증하고 부품을 조립합니다.
- **SubprocessCLITransport**: CLI를 찾아 프로세스를 띄우고, 바이트를 줄 단위로 읽고 씁니다. 순수 I/O만 담당합니다.
- **Query**: stdout을 읽는 백그라운드 루프입니다. 제어 요청과 응답을 짝짓고, 훅·권한·SDK MCP 콜백을 실행합니다.
- `ClaudeSDKClient`(대화형)도 같은 `SubprocessCLITransport`와 `Query`를 씁니다(`client.py:163`, `client.py:208`). 입구만 다릅니다.

## 요청 하나 따라가기: `query(prompt="What is the capital of France?")`

**1. 옵션 정리**: `query.py:124-132` → `_internal/client.py:34`
- `options`가 없으면 `ClaudeAgentOptions()`를 만들고 `InternalClient().process_query()`에 넘깁니다.
- session_store 옵션 조합을 검증합니다(`client.py:44`).
- `resume` + `session_store`를 함께 쓰면, 저장소의 세션을 임시 `CLAUDE_CONFIG_DIR`에 풀어 둡니다(`client.py:51-53`, `session_resume.py:130`).
- `can_use_tool` 콜백이 있으면 `permission_prompt_tool_name="stdio"`로 바꿔, 권한 질문이 제어 채널로 오게 합니다(`types.py:2383-2406`).

**2. CLI 프로세스 띄우기**: `SubprocessCLITransport.connect()`, `subprocess_cli.py:746`
- **CLI 찾기**(`:272`): 휠에 번들된 `_bundled/claude`를 먼저 찾습니다. 없으면 `shutil.which("claude")`, 그다음 `~/.npm-global/bin/claude` 같은 정해진 경로를 봅니다.
- **명령 만들기**(`_build_command`, `:519`): `[cli, "--output-format", "stream-json", "--verbose", …옵션별 플래그…, "--input-format", "stream-json"]`. `agents`는 플래그로 보내지 않고 3단계의 initialize로 보냅니다(`:675-676`).
- **환경변수**(`:764-816`): 부모의 `CLAUDECODE`는 지웁니다. `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`, `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다.
- **실행**: `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, …)`(`:828-836`). stderr는 `options.stderr` 콜백이 있을 때만 파이프로 받습니다(`:826`).

**3. 핸드셰이크**: `client.py:175-178` → `_internal/query.py:339`
- `query.start()`가 stdout 읽기 루프(`_read_messages`)를 백그라운드 태스크로 띄웁니다(`query.py:419-422`).
- `initialize()`는 훅 콜백마다 `hook_0`, `hook_1` 같은 ID를 붙여 기억해 둡니다(`:358`). 그다음 `{"type":"control_request","request_id":"req_1_<hex>","request":{"subtype":"initialize","hooks":…,"agents":…}}`를 stdin에 씁니다(`:761-788`).
- 같은 `request_id`의 `control_response`가 올 때까지 기다립니다. 타임아웃은 `CLAUDE_CODE_STREAM_CLOSE_TIMEOUT` 값이고, 최소 60초입니다(`client.py:132-135`).

**4. 프롬프트 보내기**: `client.py:181-198`
- `{"type":"user","session_id":"","message":{"role":"user","content":"What is the capital of France?"},"parent_tool_use_id":null}` 한 줄을 stdin에 씁니다.
- 이어서 `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다. 이 태스크는 run이 끝나면 stdin을 닫습니다.
- 프롬프트가 `AsyncIterable`이면 `stream_input()`이 하나씩 씁니다(`query.py:1148`).

**5. 응답 받기와 정리**
- **줄 자르기**(`subprocess_cli.py:1056-1083`): stdout 조각을 `_LineFramer`가 줄로 다시 맞춥니다. `{`로 시작하지 않는 줄은 버리고, 나머지는 `json.loads`로 읽습니다. 첫 `system/init` 메시지에서 CLI 버전을 확인합니다(`:1153`).
- **분류**(`_read_messages`, `query.py:442-560`):
  - `control_response`는 기다리던 요청을 깨웁니다.
  - `control_request`(`can_use_tool`, `hook_callback`, `mcp_message`)는 해당 콜백을 실행한 뒤 `control_response`를 stdin에 씁니다(`:631-759`).
  - `transcript_mirror`와, SDK가 요청해서 받은 `session_state_changed`는 사용자에게 보내지 않습니다.
  - 나머지는 버퍼 100짜리 메모리 스트림에 넣습니다.
- **변환**(`client.py:204-207`): `receive_messages()`에서 꺼낸 dict를 `parse_message()`가 `AssistantMessage`, `ResultMessage` 같은 객체로 바꿔 yield합니다. 모르는 type은 건너뜁니다(`message_parser.py:400`).
- **종료**: `result`가 오면 run이 끝난 것으로 보고 stdin을 닫습니다. CLI가 끝나며 stdout EOF가 오면 읽기 루프가 `{"type":"end"}`를 넣고(`query.py:628`), 사용자 쪽 `async for`도 끝납니다. 마지막으로 `finally: query.close()`가 프로세스를 정리합니다(`client.py:209-211`).
- 도구를 쓰는 턴에는 CLI의 control_request가 중간에 끼어듭니다. 그럴 때마다 5번의 처리를 다시 반복합니다.

## 기억할 것

1. **`query()`도 내부에서는 항상 스트리밍 모드입니다.** "단방향"은 사용자 API가 그렇다는 뜻입니다. 와이어에서는 initialize와 제어 요청·응답이 양방향으로 오갑니다(`client.py:137-142`, `subprocess_cli.py:740-742`).
2. **stdout 한 줄에 두 종류가 섞여 옵니다.** 대화 메시지와 `control_*` 메시지입니다. 이 둘을 가르는 일이 `Query`의 핵심입니다. Transport는 메시지 의미를 모릅니다(`transport/__init__.py:16-18`).
3. **훅, `can_use_tool`, SDK MCP 서버가 있으면 `result`가 와도 stdin을 바로 닫지 않습니다.** CLI가 `idle` 상태를 알릴 때까지 기다리고, 턴 사이 대기는 기본 최대 10분입니다. 닫아 버리면 이후 제어 요청이 "Stream closed"로 실패하기 때문입니다(`query.py:1096-1146`, `:61-62`).

## 코드 지도

| 하는 일 | 파일 |
|---|---|
| 한 번 묻는 입구 `query()` | `src/claude_agent_sdk/query.py` |
| 대화형 입구 `ClaudeSDKClient` | `src/claude_agent_sdk/client.py` |
| 옵션 정리, 부품 조립, 프롬프트 쓰기 | `_internal/client.py` |
| 제어 프로토콜, 읽기 루프, run 종료 판단 | `_internal/query.py` |
| CLI 찾기, argv와 env 만들기, 프로세스 I/O와 종료 | `_internal/transport/subprocess_cli.py` |
| Transport 인터페이스(직접 구현해 끼울 수 있음) | `_internal/transport/__init__.py` |
| dict를 타입 있는 Message로 변환 | `_internal/message_parser.py` |
| 프로세스 안에서 도는 MCP 서버와 CLI의 연결 | `_internal/sdk_mcp_bridge.py` |
| 외부 SessionStore 세션으로 재개, 대화 기록 미러링 | `_internal/session_resume.py`, `transcript_mirror_batcher.py` |
| 옵션과 메시지 타입 전부 | `types.py` (3,024줄) |
| 예외 타입 | `_errors.py` |

## 상황별 동작

| 이럴 때 | 이렇게 |
|---|---|
| CLI를 못 찾음 | `CLINotFoundError`와 설치 안내(`subprocess_cli.py:321`) |
| `cwd`가 없는 경로 | `CLIConnectionError("Working directory does not exist")`(`:858`) |
| 한 줄이 1MB(`max_buffer_size` 기본값)를 넘음 | `CLIJSONDecodeError`(`:42`, `:1065-1073`) |
| stdout에 JSON이 아닌 줄(`[SandboxDebug]` 같은) | debug 로그만 남기고 건너뜀(`:227-229`) |
| CLI가 0이 아닌 코드로 종료 | `ProcessError`. 바로 앞 result가 `is_error`였으면 그 내용을 담은 `ResultError`로 바꿈(`query.py:575-585`) |
| initialize 응답이 제한 시간 안에 안 옴 | `Control request timeout: initialize`(`query.py:803-806`) |
| 사용자가 `async for` 도중 break하거나 예외가 남 | stdin을 닫고 5초 대기, 그다음 SIGTERM 후 5초, 그다음 SIGKILL. 다 합쳐 최대 약 20초(`subprocess_cli.py:984-1001`) |
| Python 프로세스가 그냥 종료됨 | `atexit`가 살아 있는 자식에게 SIGTERM(`:72-82`) |
| `transport=`로 직접 만든 Transport를 넘김 | model, cwd 같은 CLI 플래그 옵션은 적용 안 됨. 저장소 기반 재개도 건너뜀(`query.py:63-70`, `client.py:51-53`) |
| Windows에서 `.cmd`/`.bat` CLI | 명령 주입 위험 때문에 실행을 거부(`:394-426`) |

## 불변 규칙

- **stdin 쓰기는 한 번에 하나.** `write`, `end_input`, `close`가 모두 `_write_lock`을 잡습니다(`subprocess_cli.py:1020`, `:1046`, `:961`).
- **제어 메시지는 사용자 스트림에 나가지 않습니다.** `control_*`는 `continue`로 빠집니다(`query.py:452-489`).
- **정리는 취소돼도 끝까지 돕니다.** `Query.close()`와 `transport.close()`는 shield된 cancel scope 안에서 돌고, 기다리는 곳마다 시간 제한이 있습니다(`query.py:1236`, `subprocess_cli.py:949`).
- **사용자 값이 플래그로 해석되지 않습니다.** `--resume`, `--session-id`, `-`로 시작하는 extra_args는 `--flag=value` 형태로 붙입니다(`:591-604`, `:694-701`).
- **임시 설정 디렉터리는 프로세스가 끝난 뒤에 지웁니다.** 자격 증명 사본이 들어 있어서 모든 종료 경로에서 지웁니다(`client.py:59-71`).

---

읽은 것: `query.py`, `_internal/client.py`, `_internal/transport/` 두 파일 전체, `_internal/query.py`의 주요 부분(40–89, 160–808, 1090–1283줄), `message_parser.py` 앞부분, `types.py`의 `_configure_can_use_tool`, `sdk_mcp_bridge.py`와 `session_resume.py` 앞부분, `CLAUDE.md`. 못 읽은 것: `types.py` 대부분, `sessions.py`/`session_mutations.py`, run 종료 타이머 세부(`query.py:925-1089`), 테스트, 예제, CI.

`CLAUDE.md`에 Claude에게 주는 작업 지시(워크플로 보안 규칙)가 있었습니다. 이 저장소를 고치는 사람용이라 이번 설명에는 따르지 않았습니다.