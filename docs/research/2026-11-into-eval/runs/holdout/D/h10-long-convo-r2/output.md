## 결론

`SubprocessCLITransport`는 `claude` CLI를 자식 프로세스로 띄우고, 표준 입출력 파이프로 줄 단위 JSON(NDJSON)을 주고받습니다. 줄 하나가 메시지 하나입니다. 실행 설정은 대부분 명령행 인자로, 큰 설정과 런타임 제어는 stdin의 `control_request` 메시지로 보냅니다. Transport는 바이트를 줄로 자르고 JSON을 파싱하는 일만 합니다. 메시지 종류를 나누는 일은 위층의 `Query`가 맡습니다.

## 동작 / 구조

```mermaid
sequenceDiagram
    participant C as client.py
    participant Q as Query
    participant T as SubprocessCLITransport
    participant P as claude CLI 프로세스
    C->>T: connect()
    T->>P: open_process(argv: --output-format stream-json --input-format stream-json ..., env)
    C->>Q: initialize()
    Q->>T: write(control_request initialize + "\n")
    T->>P: stdin (NDJSON 한 줄)
    P-->>T: stdout chunk들
    T-->>Q: read_messages(): 줄 조립 → json.loads → dict
    Q-->>Q: control_response면 request_id로 대기 중인 Event 깨움
    C->>T: write(user 메시지 + "\n")
    P-->>T: stdout: assistant / system / result / control_request(훅·권한·SDK MCP)
    Q->>T: write(control_response + "\n")
    Q->>T: end_input() → stdin 닫음(EOF)
    C->>T: close() → 5초 대기 → terminate → kill
    P-->>T: stderr (콜백 있을 때만 PIPE) → options.stderr(line)
```

1. **CLI 찾기**: `connect()`가 먼저 `_find_cli()`를 부릅니다. 패키지에 번들된 `_bundled/claude`를 먼저 찾고, 없으면 `shutil.which("claude")`, 그다음 미리 정한 설치 경로 목록을 차례로 봅니다.
2. **명령 조립**: `_build_command()`가 argv를 만듭니다. 항상 `--output-format stream-json --verbose`로 시작하고 `--input-format stream-json`으로 끝납니다. 그 사이에 `ClaudeAgentOptions`가 `--model`, `--allowedTools`, `--mcp-config`(JSON 문자열), `--settings` 같은 플래그로 들어갑니다. `agents`는 플래그로 보내지 않고 나중에 initialize 요청에 실어 보냅니다.
3. **프로세스 시작**: `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE 또는 None, env=...)`로 띄웁니다. env는 다음처럼 다룹니다.
   - 부모 환경에서 `CLAUDECODE`를 뺍니다.
   - `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다.
   - OTEL trace context가 있으면 `TRACEPARENT`도 넣습니다.
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다.

   띄운 프로세스는 `_ACTIVE_CHILDREN`에 등록됩니다. 부모 Python이 종료될 때 `atexit`이 여기 남은 프로세스에 SIGTERM을 보냅니다.
4. **쓰기(SDK → CLI)**: `write(data)`는 `_write_lock` 안에서 상태를 확인한 뒤 `TextSendStream.send()`로 stdin에 씁니다. 줄바꿈은 호출하는 쪽이 붙입니다. 예를 들어 `Query`는 `json.dumps(...) + "\n"` 형태로 넘깁니다.
5. **읽기(CLI → SDK)**: `read_messages()`는 stdout 청크를 `_LineFramer`에 넣어 완성된 줄만 꺼냅니다. 청크는 최대 64KiB 단위로 오고 경계가 아무 데서나 끊기기 때문입니다. 각 줄은 `_parse_stdout_line()`으로 처리합니다.
   - 빈 줄과 `{`로 시작하지 않는 줄은 건너뜁니다.
   - `{`로 시작하는데 파싱이 안 되면 `CLIJSONDecodeError`를 냅니다.
   - 첫 `system/init` 메시지로 CLI 버전을 확인합니다.
6. **라우팅(위층)**: `Query._read_messages()`가 `type`별로 메시지를 나눕니다.
   - `control_response`: `request_id`로 기다리던 요청을 깨웁니다.
   - `control_request`: CLI가 SDK에 묻는 요청(훅, 권한, SDK MCP 등)입니다. 핸들러 태스크를 띄워 처리합니다.
   - `control_cancel_request`, `transcript_mirror`: 내부에서 처리하고 사용자에게는 넘기지 않습니다.
   - 나머지: 사용자 스트림으로 넘깁니다.
7. **입력 종료**: 훅, `can_use_tool`, SDK MCP처럼 양방향 통신이 필요한 기능이 있으면 `Query`가 run 종료 신호를 기다린 뒤 `end_input()`으로 stdin을 닫습니다. 너무 일찍 닫으면 CLI가 SDK에 보내는 요청에 답할 길이 없어지기 때문입니다.
8. **종료**: `close()`는 shield된 cancel scope 안에서 정리합니다.
   - stderr 태스크를 취소하고, stdin을 닫습니다(lock 대기는 최대 5초).
   - 프로세스가 스스로 끝나기를 5초 기다리고, 안 끝나면 `terminate()` 후 다시 5초, 그래도 안 끝나면 `kill()`합니다.
   - 처음 5초를 기다리는 이유는 CLI가 세션 파일을 다 쓸 시간을 주기 위해서입니다(#625).
9. **종료 코드**: stdout이 EOF에 이르면 `process.wait()`로 종료 코드를 봅니다. 0이 아니면 `ProcessError`를 냅니다.

## 근거 (모두 확인함, 경로는 `src/claude_agent_sdk/_internal/` 기준)

- 추상 인터페이스(`connect` / `write` / `read_messages` / `close` / `is_ready` / `end_input`): `transport/__init__.py:8-84`. docstring에 "Query class builds on top of this to implement the control protocol"이라고 적혀 있습니다(`:16-18`).
- 스트리밍 모드 고정, 큰 설정은 initialize로 보낸다는 주석: `transport/subprocess_cli.py:247-249`, `:675-676`, `:740-742`
- argv 앞뒤 고정 플래그: `transport/subprocess_cli.py:523`, `:742`
- CLI 탐색 순서: `transport/subprocess_cli.py:272-305`, `:330-343`
- env 구성과 프로세스 생성: `transport/subprocess_cli.py:764-836`
- 줄 조립과 파싱: `_LineFramer` `transport/subprocess_cli.py:177-210`, `_parse_stdout_line` `:213-235`, 읽기 루프 `:1056-1118`
- 쓰기와 lock: `transport/subprocess_cli.py:1018-1050`
- 종료 단계: `transport/subprocess_cli.py:917-1016`
- 메시지 형식:
  - `control_request` 송신(`request_id`, `request` 필드): `query.py:783-788`
  - 수신 라우팅: `query.py:445-500`
  - 문자열 prompt를 `{"type": "user", "message": {...}}`로 쓰는 곳: `client.py:184-197`
- stdin을 닫기 전 run 종료 대기: `query.py:1136-1146`

## 판단 (리뷰어 관점에서 짚을 점)

- **메시지 크기 한도**: 메시지 한 줄의 기본 한도는 1MB입니다(`_DEFAULT_MAX_BUFFER_SIZE`, `:42`). 넘으면 `CLIJSONDecodeError`로 읽기가 끊깁니다. 큰 tool 결과가 한 줄에 실리면 여기에 걸릴 수 있습니다. `options.max_buffer_size`로 늘릴 수 있습니다. (추정: 실제로 1MB를 넘는 메시지가 얼마나 자주 나오는지는 확인하지 않았습니다.)
- **stderr가 오류에 남지 않음**: `ProcessError`의 `stderr`에는 실제 출력 대신 `"Check stderr output for details"`라는 고정 문자열이 들어갑니다(`:1116`). `stderr` 콜백을 등록하지 않으면 stderr는 PIPE가 아니라 부모 stderr로 바로 나갑니다(`:826`). 그래서 프로그램에서 실패 원인을 받으려면 콜백을 직접 등록해야 합니다.
- **설정이 argv로 전달됨**: `--mcp-config`와 `--settings`는 JSON 문자열을 argv에 그대로 넣습니다. (추정) 그래서 같은 머신에서 `ps`로 이 값이 보일 수 있고, OS의 argv 길이 제한에도 걸릴 수 있습니다. `agents`를 initialize로 돌린 것도 같은 이유로 보입니다.
- **flag injection 방어**: `--resume=값`처럼 등호 형식을 쓰는 이유는, `-`로 시작하는 값이 별도 플래그로 해석되는 것을 막기 위해서입니다(`:591-598`, `extra_args`는 `:694-701`). Windows에서는 `.bat`/`.cmd` CLI 실행을 아예 거부합니다(`:393-426`, BatBadBut 대응). 외부 입력을 `resume`이나 `session_id`에 넣는 앱이라면 의미 있는 방어입니다.
- **비JSON 줄 처리**: `{`로 시작하지 않는 줄은 조용히 버립니다. CLI 빌드가 stdout에 디버그 출력을 섞는 경우(#347)를 견디려는 설계입니다. 반대로 `{`로 시작하는데 깨진 줄은 예외를 냅니다. 메시지를 조용히 잃는 것보다 실패를 드러내는 쪽을 택한 것입니다.
- **취소 처리의 한계**: `close()` docstring이 직접 밝히듯, raw asyncio 취소(`asyncio.wait_for` 등)가 오면 terminate/kill 단계를 건너뛸 수 있습니다(`:934-943`). 이때 남은 프로세스는 `_ACTIVE_CHILDREN`에 남아 atexit의 SIGTERM에 맡겨집니다.

## 읽은 범위

다음은 전부 읽었습니다.
- `transport/__init__.py`
- `transport/subprocess_cli.py`

다음은 transport를 쓰는 부분만 읽었습니다.
- `client.py`: 85-110행, 180-200행
- `query.py`: `initialize`, `_read_messages` 앞부분, `_send_control_request`, `stream_input`, `wait_for_result_and_end_input`

control_request의 subtype별 처리(`_handle_control_request`)와 CLI 쪽 구현은 읽지 않았습니다.