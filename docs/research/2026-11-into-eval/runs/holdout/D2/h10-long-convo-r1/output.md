**결론**

transport는 `claude` CLI를 자식 프로세스로 띄워요. 그다음 **stdin/stdout 파이프로 한 줄에 JSON 하나씩(NDJSON) 주고받아요**. 소켓이나 HTTP는 쓰지 않아요. transport는 바이트를 줄 단위로 나르는 일만 해요. 메시지의 의미(제어 요청, 응답 라우팅)는 그 위의 `Query`가 처리해요(`__init__.py`의 docstring).

**How it works**

아래 경로는 `src/claude_agent_sdk/_internal/transport/` 기준이에요.

1. **CLI 찾기**: `connect()`가 `_find_cli()`를 호출해요(`subprocess_cli.py:752`).
   - 패키지 안의 `_bundled/claude`를 먼저 찾아요(`:330-343`).
   - 없으면 `shutil.which("claude")`, 그다음 고정 후보 경로(`~/.npm-global/bin/claude` 등) 순서로 찾아요(`:291-305`).
   - Windows에서는 `.bat`/`.cmd`를 거부해요. cmd.exe를 거치면 인자에 명령을 주입할 수 있어서예요(`:394-426`).

2. **명령줄 조립**: `_build_command()`가 `[cli, "--output-format", "stream-json", "--verbose"]`로 시작해요(`:523`).
   - 옵션을 하나씩 플래그로 바꾸고, 마지막에 항상 `--input-format stream-json`을 붙여요(`:742`). 그래서 양방향이 모두 스트리밍 JSON이에요.
   - 주석에 따르면 항상 스트리밍 모드인 이유는 agents처럼 큰 설정을 argv가 아니라 stdin의 initialize 요청으로 보내기 위해서예요(`:247-249`, `:675-676`).
   - `--resume`처럼 값이 외부 입력일 수 있는 옵션은 `--flag=value` 한 토큰으로 넘겨요. 값이 `-`로 시작해도 별도 플래그로 해석되지 않게 하려는 거예요(`:591-598`).

3. **환경변수 구성 후 프로세스 생성**:
   - 부모 환경에서 `CLAUDECODE`를 빼요.
   - `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`, `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣어요. 활성 OTEL span이 있으면 `TRACEPARENT`도 넣어요(`:764-816`).
   - 그다음 `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=...)`로 프로세스를 띄워요(`:828-836`). stderr는 `options.stderr` 콜백이 있을 때만 PIPE로 받아요(`:826`).
   - 생성된 프로세스는 `_ACTIVE_CHILDREN`에 등록돼요. 부모 Python이 종료되면 `atexit`이 SIGTERM을 보내요(`:72-82`, `:837`).

4. **보내기 (SDK → CLI)**: 호출하는 쪽이 `json.dumps(msg) + "\n"`을 만들어서 `write()`에 넘겨요(`query.py:788`, `client.py:254`).
   - `write()`는 `_write_lock` 안에서 `_ready`, 종료 코드, `_exit_error`를 확인해요. 그다음 stdin에 `send`해요(`:1018-1042`).
   - 쓰기에 실패하면 `_ready=False`로 바꿔요. 이후 쓰기는 모두 `CLIConnectionError`가 돼요.

5. **받기 (CLI → SDK)**: `read_messages()`가 stdout을 읽어요.
   - stdout은 줄이 아니라 청크 단위로 들어와요. asyncio 백엔드에서는 최대 64KiB예요. `_LineFramer`가 이 청크들을 `\n` 기준으로 다시 완전한 줄로 이어 붙여요(`:177-210`).
   - 각 줄은 `_parse_stdout_line()`이 처리해요(`:213-235`).
     - 빈 줄이나 `{`로 시작하지 않는 줄(`[SandboxDebug] ...` 같은 디버그 출력)은 건너뛰어요.
     - `{`로 시작했는데 파싱에 실패하면 `CLIJSONDecodeError`를 던져요. 줄 단위로 끊었으니 뒤에 이어질 데이터가 없어서, 손상된 메시지로 보는 거예요.
   - 메시지 하나가 `max_buffer_size`(기본 1MB, `:42`)를 넘으면 완성 전이라도 에러를 내요(`:1065-1083`).
   - 첫 `system`/`init` 메시지에서 CLI 버전을 확인하고 경고해요(`:1153-1189`).
   - stdout이 끝나면 `process.wait()`를 호출해요. 종료 코드가 0이 아니면 `ProcessError`를 던져요(`:1105-1118`).

6. **stderr**: 별도 태스크 `_handle_stderr()`가 같은 `_LineFramer`로 줄을 나눠요. 그 줄을 `options.stderr` 콜백에 넘겨요. 콜백이 예외를 던져도 루프는 계속 돌아요(`:872-915`).

7. **종료**:
   - `end_input()`은 stdin만 닫아서 CLI에 EOF를 보내요(`:1044-1050`).
   - `close()`는 shield된 cancel scope 안에서 이 순서로 정리해요(`:949-1001`).
     1. stderr 태스크를 취소해요.
     2. stdin을 닫아요.
     3. 5초 동안 자연 종료를 기다려요.
     4. 안 끝나면 `terminate()`를 보내고 5초 기다려요.
     5. 그래도 안 끝나면 `kill()`을 보내요.
   - 처음 5초를 기다리는 이유가 주석에 있어요. CLI가 세션 파일을 flush하기 전에 SIGTERM을 받으면 마지막 assistant 메시지가 유실된다고 해요(#625).

**판단**

실무에서 한 가지 주의할 점이 있어요. `ProcessError`의 `stderr` 필드에는 실제 stderr가 아니라 `"Check stderr output for details"`라는 고정 문자열이 들어가요(`:1116`). 그리고 stderr는 콜백을 등록해야만 파이프로 받아요. 그러니 CLI가 비정상 종료된 원인을 코드에서 잡으려면 `ClaudeAgentOptions(stderr=...)`를 꼭 달아야 해요. 콜백이 없으면 stderr가 부모 프로세스의 stderr로 그대로 나갈 거예요(`배경지식`: `subprocess`에서 `stderr=None`은 부모 것을 상속한다는 Python 동작).

**읽은 범위**: `transport/__init__.py`와 `subprocess_cli.py`는 전체를 읽었어요. `query.py`와 `client.py`는 `transport.write`/`read_messages`를 호출하는 줄만 grep으로 확인했어요. `Query`의 제어 프로토콜(initialize, control_request의 내용)은 읽지 않았어요.