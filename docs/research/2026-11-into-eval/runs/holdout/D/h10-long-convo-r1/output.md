## 결론

transport 레이어는 `claude` CLI를 **자식 프로세스로 띄우고 stdin/stdout 파이프로 NDJSON을 주고받습니다.** NDJSON은 한 줄에 JSON 객체 하나씩 쓰는 형식입니다. SDK는 stdin에 쓰고 CLI는 stdout에 씁니다. 그 위에서 `Query`가 `control_request`/`control_response`라는 양방향 RPC를 따로 구현합니다. transport는 "줄 단위 JSON을 쓰고 읽는 파이프"까지만 맡습니다. 메시지의 의미는 모릅니다.

## 동작 / 구조

```mermaid
sequenceDiagram
    participant Q as Query (query.py)
    participant T as SubprocessCLITransport
    participant C as claude CLI 프로세스

    Q->>T: connect()
    T->>C: anyio.open_process(cmd, stdin/stdout=PIPE)<br/>argv: --output-format stream-json --input-format stream-json ...<br/>env: CLAUDE_CODE_ENTRYPOINT=sdk-py 등
    Q->>T: write(control_request initialize + "\n")
    T->>C: stdin (NDJSON 한 줄)
    C-->>T: stdout: control_response / system init / assistant ...
    T-->>Q: read_messages() → dict 하나씩 yield
    C-->>T: stdout: control_request (hook, can_use_tool, SDK MCP)
    T-->>Q: dict
    Q->>T: write(control_response + "\n")
    T->>C: stdin
    Q->>T: end_input()
    T->>C: stdin 닫기 (EOF)
    Q->>T: close()
    T->>C: 5초 대기 → SIGTERM → 5초 → SIGKILL
```

1. **CLI 찾기**: `_find_cli()`. 패키지에 번들된 `_bundled/claude`를 먼저 찾고, 없으면 `shutil.which("claude")`, 그다음 알려진 설치 경로 순서로 찾습니다. Windows에서는 `.bat/.cmd`를 거부합니다(`_reject_windows_batch_cli`).
2. **명령줄 조립**: `_build_command()`. 기본값은 `--output-format stream-json --verbose`이고, 끝에 항상 `--input-format stream-json`을 붙입니다. 그래서 입출력이 모두 스트리밍 JSON입니다. `ClaudeAgentOptions`의 각 필드는 CLI 플래그로 바뀝니다(`--model`, `--allowedTools`, `--mcp-config` …).
3. **프로세스 시작**: `connect()`가 `anyio.open_process(..., stdin=PIPE, stdout=PIPE)`로 띄웁니다. stderr는 `options.stderr` 콜백이 있을 때만 파이프합니다. 환경변수도 여기서 넣습니다. 부모의 `CLAUDECODE`는 지우고, `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`, `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`, OTEL `TRACEPARENT`를 넣습니다.
4. **쓰기 (SDK → CLI)**: `write(data)`는 받은 문자열을 `_write_lock` 안에서 `TextSendStream`으로 stdin에 보냅니다. 줄바꿈과 JSON 직렬화는 호출하는 쪽(`Query`)이 `json.dumps(...) + "\n"`으로 해서 넘깁니다.
5. **읽기 (CLI → SDK)**: `read_messages()`가 stdout 청크를 `_LineFramer`로 줄 단위로 다시 맞춥니다. 각 줄은 `_parse_stdout_line()`으로 `json.loads`합니다. 이어서 `_check_claude_version`으로 첫 `system/init` 메시지의 CLI 버전을 확인한 뒤 dict를 yield합니다.
6. **종료**: `end_input()`은 stdin만 닫아 CLI에 EOF를 보냅니다. `close()`는 shield된 cancel scope 안에서 정리합니다. stderr 태스크 취소, stdin 닫기, 그다음 `wait()` 5초 → `terminate()` → 5초 → `kill()` 순서입니다.

## 근거 (확인함)

**프로토콜 자체**
- 출력/입력 형식 플래그: `subprocess_cli.py:523`, `:742`
- 문자열 프롬프트도 항상 스트리밍 모드로 처리합니다. agents처럼 큰 설정을 argv 대신 initialize 요청으로 보내기 위해서입니다. `:247-249`, `:675-676`
- 줄 프레이밍: `_LineFramer` `:177-210`. anyio의 `TextReceiveStream`은 줄이 아니라 최대 64KiB 단위 청크를 주기 때문에 필요합니다. 주석은 청크를 strip하지 않아야 경계에 걸린 공백이 보존된다고 설명합니다.
- `{`로 시작하지 않는 줄(예: `[SandboxDebug] ...`)은 debug 로그만 남기고 건너뜁니다. 반대로 `{`로 시작하는데 파싱이 안 되면 `CLIJSONDecodeError`를 던집니다: `:213-235`
- 메시지 하나의 크기 상한은 기본 1MB(`_DEFAULT_MAX_BUFFER_SIZE`, `:42`)입니다. 줄이 아직 끝나지 않았어도 `guard()`가 검사합니다: `:1065-1083`
- 프로세스 종료 코드가 0이 아니면 `ProcessError`가 납니다: `:1105-1118`

**그 위의 RPC (`query.py`)**
- `_send_control_request`: `request_id = req_{카운터}_{랜덤hex}`를 만들고 `{"type":"control_request", "request_id", "request"}`를 씁니다. 그다음 `anyio.Event`로 응답을 기다리며 기본 타임아웃은 60초입니다: `query.py:761-796`
- `_read_messages`는 읽은 메시지를 `type`으로 나눕니다: `query.py:445-480`
  - `control_response`: `request_id`로 대기 중인 Event를 깨웁니다.
  - `control_request`: CLI가 SDK에 묻는 요청입니다. 별도 태스크로 처리합니다.
  - `control_cancel_request`: 진행 중인 처리를 취소합니다.
  - 나머지: 사용자에게 가는 일반 메시지입니다.
- 첫 요청은 `subtype: "initialize"`로 hooks, agents, skills 등을 실어 보냅니다: `query.py:375-395`
- 사용자 프롬프트는 `stream_input`이 한 줄씩 `transport.write(json.dumps(...) + "\n")`로 보냅니다: `query.py:1167-1168`

## 판단

- **stdin을 언제 닫느냐가 핵심 제약입니다.** hook, `can_use_tool`, SDK MCP 서버는 CLI가 stdout으로 `control_request`를 보내고 stdin으로 오는 응답을 기다리는 방식입니다. 그래서 stdin을 일찍 닫으면 이후 요청이 CLI 쪽에서 "Stream closed"로 실패합니다. `Query.wait_for_result_and_end_input`이 세션 상태 `idle`(또는 result)을 본 뒤에 `end_input()`을 부르는 이유입니다(`query.py:1095-1146`). transport 자체는 이 규칙을 모르고 호출 순서에 의존합니다.
- **close를 방어적으로 만든 이유는 데이터 유실과 고아 프로세스 때문입니다.** 코드 주석의 설명은 이렇습니다(원문 주장):
  - EOF 직후 바로 SIGTERM을 보내면 CLI가 세션 파일을 쓰다 끊겨 마지막 assistant 메시지가 사라질 수 있습니다(#625, `:979-983`).
  - 취소 중에 close가 중단되면 자식이 `<defunct>`로 남을 수 있습니다(`:920-925`).
  - 최후 안전장치로 `atexit`에서 `_ACTIVE_CHILDREN`에 SIGTERM을 보냅니다(`:68-82`).
- **명령줄 인젝션 방어가 여러 겹 있습니다.** `--resume=값`처럼 equals 형식을 쓰는 이유는 `-`로 시작하는 값이 별도 플래그로 해석되지 않게 하기 위해서입니다(`:591-598`, `:689-704`). Windows에서는 batch shim과 cmd.exe 메타문자를 거부합니다. 외부 입력을 세션 ID나 resume 값으로 넘기는 앱이라면 의미 있는 설계입니다(판단).
- **한계 (코드 주석이 직접 밝힘)**: anyio shield는 raw asyncio 취소(`asyncio.wait_for` 등)까지 막지 못합니다. 그 경우 terminate/kill 단계를 건너뛸 수 있고, 주석은 이를 follow-up 과제로 남겨 두었습니다(`:934-943`, `__init__.py`의 `close` docstring).
- **`Transport` ABC는 바꿔 끼울 수 있게 열려 있습니다.** `connect / write / read_messages / end_input / close / is_ready` 여섯 개입니다. 원격 연결 같은 커스텀 transport를 염두에 둔 구조지만, docstring은 언제든 바뀔 수 있는 내부 API라고 경고합니다(`transport/__init__.py:9-19`).

## 읽은 범위

`transport/__init__.py`와 `subprocess_cli.py`는 전부 읽었습니다. `query.py`는 initialize, 메시지 라우팅, control request 전송, `stream_input`/`end_input` 구간만 보고 hook·권한·MCP 요청을 실제로 처리하는 부분(`_handle_control_request` 본문)은 읽지 않았습니다. CLI 쪽 구현은 이 저장소에 없어서 확인하지 못했습니다.