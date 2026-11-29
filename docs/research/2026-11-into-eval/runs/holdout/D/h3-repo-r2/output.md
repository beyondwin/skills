## 결론

이 SDK는 에이전트 루프를 직접 구현하지 않습니다. Claude Code CLI(`claude`)를 자식 프로세스로 띄우고, stdin/stdout으로 **한 줄에 JSON 하나(NDJSON)** 를 주고받는 얇은 래퍼입니다. `query()`를 한 번 호출하면 다음 순서로 흘러갑니다.

1. 옵션을 CLI 플래그(argv)와 환경변수로 바꿉니다.
2. 프로세스를 spawn합니다.
3. stdin에 `initialize` 제어 요청을 쓰고 응답을 기다립니다.
4. stdin에 user 메시지 한 줄을 씁니다.
5. stdout에서 나오는 줄을 파싱해 `Message` 객체로 yield합니다.
6. 실행(run)이 끝나면 stdin을 닫고 프로세스가 종료되기를 기다립니다.

이름은 "단방향 one-shot"이지만, 내부는 항상 양방향 streaming 모드와 제어 프로토콜로 돕니다.

---

## 1. 저장소 구조: 레이어별 책임

| 레이어 | 모듈 | 책임 |
|---|---|---|
| 공개 API | `query.py`, `client.py`(`ClaudeSDKClient`), `types.py`(`ClaudeAgentOptions`, Message 타입), `__init__.py`(`create_sdk_mcp_server`, `tool`) | 사용자 진입점과 타입 정의 |
| 조립 | `_internal/client.py`의 `InternalClient` | `query()` 전용. 옵션 정리, Transport와 Query 생성, 수명 관리 |
| 제어 프로토콜 | `_internal/query.py`의 `Query` | stdout 메시지 라우팅, `control_request`/`control_response` 매칭, hook·`can_use_tool`·SDK MCP 콜백 실행, "run이 끝났는가" 판단 |
| 전송 | `_internal/transport/__init__.py`(`Transport` ABC), `subprocess_cli.py`(`SubprocessCLITransport`) | CLI 탐색, argv와 env 구성, 프로세스 spawn과 종료, NDJSON 줄 단위 분리 |
| 파싱 | `_internal/message_parser.py`의 `parse_message` | dict를 타입 있는 `Message`로 변환 |
| 부가 기능 | `sdk_mcp_bridge.py`, `session_resume.py`, `transcript_mirror_batcher.py`, `sessions.py` 등 | in-process MCP 서버 연결, SessionStore 기반 세션 복원과 미러링 |
| 번들 CLI | `_bundled/` | 이 저장소에서는 비어 있습니다(확인함). `scripts/download_cli.py`, `build_wheel.py`가 wheel을 빌드할 때 채우는 것으로 보입니다(추정: 파일 이름과 `subprocess_cli.py:52-54` 주석 근거) |

`query()`와 `ClaudeSDKClient`는 아래 세 레이어(Query, Transport, parser)를 그대로 공유합니다. 차이는 stdin을 언제 닫느냐뿐입니다(아래 판단 섹션 참고).

```mermaid
flowchart TD
    U[사용자 코드] -->|"prompt, ClaudeAgentOptions"| Q["query()<br/>query.py"]
    U -->|"connect / query / receive"| C["ClaudeSDKClient<br/>client.py"]
    Q -->|"process_query()"| IC["InternalClient<br/>_internal/client.py"]
    IC -->|"Transport 생성"| T["SubprocessCLITransport<br/>subprocess_cli.py"]
    IC -->|"Query 생성"| QY["Query<br/>_internal/query.py"]
    C -->|"같은 두 객체 생성"| QY
    QY -->|"write(JSON+\\n), end_input()"| T
    T -->|"read_messages(): dict"| QY
    T <-->|"stdin / stdout NDJSON"| CLI["claude CLI 프로세스"]
    QY -->|"mcp_message JSON-RPC"| B["SdkMcpBridge"]
    QY -->|"raw dict"| P["parse_message()"]
    P -->|"AssistantMessage, ResultMessage ..."| U
```

---

## 2. `query()` 한 번의 흐름

아래 내용은 모두 코드에서 확인했습니다. 위치는 `src/claude_agent_sdk/` 기준입니다.

**① 진입** (`query.py:124-132`)
- `options`가 없으면 `ClaudeAgentOptions()`를 씁니다.
- `InternalClient().process_query()`가 yield하는 것을 그대로 다시 yield합니다.

**② 사전 검증과 세션 복원** (`_internal/client.py:44-53`)
- `validate_session_store_options()`로 잘못된 옵션 조합을 spawn 전에 걸러냅니다.
- `materialize_resume_session()`은 `session_store`가 있고 `resume` 또는 `continue_conversation`이 설정된 경우에만 동작합니다(`session_resume.py:144-147`). 그 밖에는 `None`을 돌려줍니다. custom transport를 넘기면 이 단계는 건너뜁니다.

**③ 권한 콜백 정리** (`_internal/client.py:81`, `types.py:2397-2406`)
- `can_use_tool`이 있으면 옵션 복사본에 `permission_prompt_tool_name="stdio"`를 넣습니다.
- 이 값은 나중에 `--permission-prompt-tool stdio` 플래그가 됩니다(`subprocess_cli.py:580-583`).
- 그 결과 CLI는 권한 질문을 터미널이 아니라 제어 프로토콜로 SDK에 보냅니다.

**④ Transport 생성과 `connect()`** (`_internal/client.py:92-98`, `subprocess_cli.py:746-870`)
- **CLI 탐색** (`_find_cli`, 272-328): 스레드에서 실행합니다. 순서는 번들 `_bundled/claude` → `shutil.which("claude")` → `~/.npm-global/bin` 등 고정 경로입니다. Windows에서는 `.bat/.cmd`를 거부합니다(BatBadBut 대응, 394-426).
- **argv 구성** (`_build_command`, 519-744)
  - 항상 `claude --output-format stream-json --verbose ... --input-format stream-json` 형태입니다(523, 742).
  - `model`, `permission_mode`, `allowed_tools`, `max_turns` 등은 각각 대응하는 플래그가 됩니다.
  - `resume`과 `session_id`는 `--resume=값`처럼 등호 형태로 붙입니다. `-`로 시작하는 값이 별도 플래그로 해석되는 플래그 주입을 막기 위해서입니다(591-604).
  - SDK MCP 서버는 Python 객체(`instance`)만 빼고 `--mcp-config` JSON으로 넘깁니다(616-638).
  - `agents`는 플래그로 넘기지 않고 initialize 요청으로 보냅니다(675-676).
- **env 구성** (764-823)
  - 부모 env를 상속하되 `CLAUDECODE`는 뺍니다.
  - `CLAUDE_CODE_ENTRYPOINT=sdk-py`를 넣고, 그 위에 `options.env`를 덮어씁니다.
  - `CLAUDE_AGENT_SDK_VERSION`, `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다.
  - 활성 OTEL span이 있으면 `TRACEPARENT`를 넣습니다.
- **spawn** (826-837)
  - `anyio.open_process`로 띄우며 stdin과 stdout은 PIPE입니다.
  - stderr는 `options.stderr` 콜백이 있을 때만 PIPE입니다. 없으면 부모의 stderr를 그대로 물려받습니다.
  - 띄운 프로세스는 `_ACTIVE_CHILDREN`에 등록되고, `atexit`에서 SIGTERM을 보냅니다(72-82).

**⑤ Query 생성** (`_internal/client.py:101-156`)
- `type == "sdk"`인 MCP 서버의 instance를 추려냅니다.
- `agents`를 dict로 변환합니다.
- initialize 타임아웃은 `max(CLAUDE_CODE_STREAM_CLOSE_TIMEOUT/1000, 60)`초입니다.
- `Query(is_streaming_mode=True, ...)`를 만듭니다. 주석 설명은 "Always streaming internally, matching TypeScript SDK"입니다.

**⑥ 읽기 태스크 시작** (`query.start()`, `_internal/query.py:419-422`)
- `spawn_detached(self._read_messages())`로 stdout을 읽는 백그라운드 태스크를 띄웁니다.
- 이 태스크가 먼저 돌고 있어야 다음 단계의 initialize 응답을 받을 수 있습니다.

**⑦ initialize 핸드셰이크** (`_internal/query.py:339-417`, `761-806`)
- hook 콜백마다 `hook_0`, `hook_1`, ... 형태의 ID를 붙여 `self.hook_callbacks`에 저장합니다. CLI에는 ID만 보냅니다.
- `{"subtype":"initialize","hooks":..., "agents":..., "skills":...}`를 만듭니다.
- `_send_control_request`가 하는 일:
  - `request_id = req_{N}_{random hex}`를 만들고 `anyio.Event`를 등록합니다.
  - `{"type":"control_request",...}` 한 줄을 stdin에 씁니다.
  - `fail_after(timeout)` 안에서 Event를 기다립니다.
- 응답은 ⑨의 읽기 루프가 `control_response`를 보고 Event를 set해 줍니다(452-464).

**⑧ 프롬프트 쓰기** (`_internal/client.py:181-201`)
- 문자열 프롬프트라면:
  - `{"type":"user","session_id":"","message":{"role":"user","content":prompt},"parent_tool_use_id":null}` 한 줄을 stdin에 씁니다.
  - 그다음 `wait_for_result_and_end_input()`을 백그라운드로 띄웁니다.
- AsyncIterable 프롬프트라면 `stream_input()`을 백그라운드로 띄웁니다.

**⑨ stdout 읽기: 두 단계**
- **Transport 단계** (`subprocess_cli.py:1056-1118`)
  - `TextReceiveStream`이 주는 덩어리(chunk)를 `_LineFramer`로 줄 단위로 다시 맞춥니다. chunk 경계는 JSON 문자열 한가운데에도 생길 수 있기 때문입니다.
  - `{`로 시작하지 않는 줄(예: `[SandboxDebug]`)은 건너뜁니다. `{`로 시작하는데 파싱이 안 되면 `CLIJSONDecodeError`를 냅니다(213-235).
  - 한 줄이 `max_buffer_size`(기본 1MB, 42행)를 넘으면 에러입니다.
  - 첫 `system/init` 메시지로 CLI 버전을 검사합니다. 버전이 낮으면 경고만 하고 막지는 않습니다.
- **Query 단계** (`_internal/query.py:442-560`): `type`에 따라 라우팅합니다.
  - `control_response`: 대기 중인 Event를 깨웁니다.
  - `control_request`: CLI가 SDK에 묻는 요청입니다. 별도 태스크에서 `can_use_tool`, `hook_callback`, `mcp_message`(SdkMcpBridge로 전달) 중 하나를 실행합니다. 결과는 `control_response` 한 줄로 stdin에 씁니다(631-759).
  - `control_cancel_request`: 진행 중인 핸들러를 취소합니다.
  - `transcript_mirror`: SessionStore batcher로 보냅니다. 사용자에게는 보이지 않습니다.
  - `sdk_host_only`가 붙은 `session_state_changed`: 내부 상태만 갱신하고 사용자에게는 숨깁니다.
  - `result`: run 종료 판단으로 넘어갑니다(⑪).
  - 그 밖의 메시지: 크기 100짜리 memory stream에 넣습니다(259-261).

**⑩ 사용자에게 yield** (`_internal/client.py:204-207`, `message_parser.py:397-401`)
- `receive_messages()`가 stream에서 꺼냅니다. `end` sentinel을 만나면 종료하고, `error` sentinel이면 안에 담긴 예외를 다시 던집니다.
- `parse_message()`가 타입 있는 Message로 바꿉니다. 모르는 `type`은 `None`이 되어 조용히 건너뜁니다. 새 CLI가 낡은 SDK를 깨뜨리지 않게 하려는 설계입니다.

**⑪ run 종료와 stdin 닫기** (`_internal/query.py:1096-1146`)
- hook, `can_use_tool`, SDK MCP 중 하나라도 있으면(`_has_bidirectional_needs`) stdin을 바로 닫을 수 없습니다. CLI가 나중에도 제어 요청을 보낼 수 있기 때문입니다.
- 그래서 다음 조건 중 하나가 될 때까지 기다립니다.
  - `result` 뒤에 CLI가 `idle` 상태를 보고하고, 추적 중인 백그라운드 agent(`local_agent`, `local_workflow`)도 없을 때
  - 결과 이후 새 턴 없이 ceiling(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`, 기본 600000ms)이 지났을 때
- 셋 다 없으면 프롬프트를 쓰자마자 곧바로 `end_input()`을 호출합니다. CLI는 stdin EOF를 받고도 그 턴은 끝까지 처리한 뒤 종료합니다.

**⑫ 종료와 에러 변환** (`subprocess_cli.py:1105-1118`, `_internal/query.py:566-629`)
- stdout EOF가 오면 `process.wait()`로 종료 코드를 받습니다. 0이 아니면 `ProcessError`입니다.
- 직전 `result`가 `is_error`였다면 이 `ProcessError`를 CLI가 보고한 내용을 담은 `ResultError`로 바꿉니다.
- 읽기 루프의 `finally`는 `{"type":"end"}`를 보내 소비 측을 풀어 줍니다.

**⑬ 정리** (`_internal/client.py:58-71`, `_internal/query.py:1236-1262`, `subprocess_cli.py:949-1016`)
- `inner.aclose()` → `Query.close()` 순서로 진행합니다. 이 구간은 shield되어 있어 취소 신호가 와도 끝까지 실행됩니다.
- 자식 태스크와 MCP bridge, 읽기 태스크를 정리한 뒤 `transport.close()`를 부릅니다.
- `transport.close()`는 stdin을 닫고, 종료를 5초 기다리고, 안 되면 SIGTERM 후 5초, 그래도 안 되면 SIGKILL 후 5초를 기다립니다.
- 마지막으로 임시 `CLAUDE_CONFIG_DIR`을 지웁니다. 순서가 중요해서, 주석은 "프로세스를 먼저 죽이고 나서 지운다"고 적고 있습니다.

```mermaid
sequenceDiagram
    participant U as 사용자 코드
    participant IC as InternalClient
    participant QY as Query
    participant T as SubprocessCLITransport
    participant CLI as claude 프로세스
    U->>IC: query(prompt, options)
    IC->>T: connect()
    T->>CLI: spawn (argv: --output-format/--input-format stream-json ..., env: ENTRYPOINT=sdk-py ...)
    IC->>QY: start() → _read_messages 태스크
    QY->>T: write(control_request initialize: hooks ID, agents, skills)
    T->>CLI: stdin 한 줄
    CLI-->>T: stdout control_response(request_id)
    T-->>QY: dict → Event.set()
    IC->>T: write(user 메시지 한 줄)
    T->>CLI: stdin
    CLI-->>QY: control_request (can_use_tool / hook_callback / mcp_message)
    QY->>T: write(control_response) → stdin
    CLI-->>QY: assistant / system / stream_event 줄
    QY-->>IC: memory stream (raw dict)
    IC-->>U: parse_message() → Message yield
    CLI-->>QY: result (+ session_state idle)
    QY->>T: end_input() → stdin EOF
    CLI-->>T: stdout EOF, 종료 코드
    IC->>QY: close() → T.close(): wait → SIGTERM → SIGKILL
```

---

## 3. 판단

**설계 의도** (원문 주장과 추정)
- 코드 주석에 "matching TypeScript SDK"가 반복해서 나옵니다(원문 주장). 언어별 SDK는 와이어 프로토콜만 맞추고, 실제 에이전트 기능은 CLI 하나에 몰아 둔 구조로 보입니다(추정).
- 얻는 것: 도구, 권한, 서브에이전트, 세션을 Python에서 다시 만들 필요가 없습니다.
- 대가: 호출마다 프로세스를 하나 띄우는 비용이 듭니다. 또 SDK와 CLI 버전이 강하게 묶입니다. 최소 버전 `2.0.0`(`subprocess_cli.py:43`)은 경고만 하고 막지 않습니다.

**"단방향"이라는 설명과 실제 와이어** (확인함)
- docstring은 `query()`를 "Unidirectional, No interrupts"라고 설명합니다.
- 실제로는 CLI가 `control_request`를 보내고 SDK가 응답하는 양방향 통신입니다. "단방향"은 사용자가 후속 메시지를 보낼 수 없다는 뜻으로 읽어야 합니다.
- `ClaudeSDKClient`와의 실질적 차이는 다음과 같습니다(`client.py:247-258`).
  - 문자열 프롬프트를 보낸 뒤 `wait_for_result_and_end_input`을 부르지 않습니다. 그래서 stdin이 열린 채 유지됩니다.
  - `session_id`가 `""`가 아니라 `"default"`입니다.

**놓치기 쉬운 기본값** (확인함)
- `system_prompt=None`이면 `--system-prompt ""`를 넘깁니다(`subprocess_cli.py:525-526`). 이 경우 Claude Code 기본 시스템 프롬프트가 빈 문자열로 대체되는 것으로 보입니다. CLI 쪽 해석은 저장소에 없어서 추정입니다. 기본 프롬프트를 쓰려면 `{"type":"preset", ...}` 형태로 지정해야 합니다.
- stdout 한 줄의 상한은 1MB입니다. 큰 도구 결과가 오면 `CLIJSONDecodeError`가 날 수 있으며, `max_buffer_size`로 늘릴 수 있습니다.
- initialize 타임아웃은 60초보다 짧게 설정할 수 없습니다(`max(..., 60.0)`).
- stderr는 기본적으로 파이프하지 않습니다. 그래서 `ProcessError.stderr`에는 "Check stderr output for details"라는 고정 문구만 들어갑니다(`subprocess_cli.py:1116`).
- custom `transport=`를 넘기면 CLI 플래그로 바뀌는 옵션(model, cwd, permission_mode 등)이 적용되지 않습니다. 세션 복원도 건너뜁니다(`query.py:63-70`, docstring에 명시됨).

**약점과 그 밖의 관찰**
- 코드가 직접 밝힌 한계가 있습니다(`_internal/query.py:1129-1133`). CLI가 세션 상태를 보고하지 않고 AsyncIterable로 프롬프트를 여러 개 보내는 경우, 앞 프롬프트의 result가 run을 끝내 버려 뒤 턴의 제어 요청이 닫힌 stdin을 만날 수 있습니다.
- `SubprocessCLITransport.__init__`는 `prompt`를 `self._prompt`에 저장하지만, 파일 안 어디에서도 읽지 않습니다(grep으로 확인함). 프롬프트는 항상 Query 쪽에서 `write()`로 보냅니다. 예전 구조의 흔적으로 보입니다(추정).
- run 종료 판단(⑪)이 이 저장소에서 가장 복잡한 부분입니다. 주석에 #1088, #1190 이슈 번호가 반복해서 나옵니다. "result 한 번 = 끝"이 아니라는 점 때문에 여러 번 고친 영역으로 보입니다(추정).

---

## 읽은 범위

- **전부 읽음:** `query.py`, `_internal/client.py`, `_internal/query.py`, `_internal/transport/subprocess_cli.py`, `_internal/transport/__init__.py`
- **일부 읽음:** `client.py` 93-307행, `message_parser.py`, `types.py`(`_configure_can_use_tool`, `_hooks_to_internal_format`), `session_resume.py`, `sdk_mcp_bridge.py`의 머리 주석
- **읽지 않음:** `sessions.py`, `session_mutations.py`, `transcript_mirror_batcher.py`, `scripts/`(빌드와 CLI 다운로드), `tests/`, `e2e-tests/`
- **저장소에 없음:** CLI 쪽에서 각 플래그와 메시지를 어떻게 처리하는지는 이 저장소에 코드가 없어 확인하지 못했습니다.