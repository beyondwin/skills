**결론**

transport는 Claude Code CLI를 자식 프로세스로 띄웁니다. 그다음 stdin과 stdout 파이프로 **NDJSON**(한 줄에 JSON 하나)을 주고받습니다. 이 계층은 바이트를 옮기고 줄을 잘라 JSON으로 파싱하는 일만 합니다. 메시지에 어떤 의미가 있는지(control request, 응답 라우팅)는 그 위의 `Query`가 정합니다(`__init__.py:16-18`).

**동작 순서**

경로 기준은 `materials/claude-agent-sdk-python/src/claude_agent_sdk/_internal/transport/`입니다.

1. **CLI 찾기**: `connect()`가 `_find_cli()`를 부릅니다(`subprocess_cli.py:752`). 찾는 순서는 세 단계입니다.
   - 패키지 안에 번들된 `_bundled/claude`(`:337`)
   - `shutil.which("claude")`
   - 고정 경로 목록(`~/.npm-global/bin/claude` 등, `:294-301`)

   Windows에서는 `.bat`/`.cmd`를 실행하지 않고 거부합니다(`:755`). cmd.exe를 거치면 인자에 명령을 주입할 수 있어서입니다(`:394-426`).

2. **명령줄 만들기**: `_build_command()`는 늘 `--output-format stream-json --verbose`로 시작하고(`:523`) `--input-format stream-json`으로 끝납니다(`:742`). 즉 입력과 출력 둘 다 스트리밍 JSON입니다. `ClaudeAgentOptions`의 각 필드는 CLI 플래그로 바뀝니다(`--model`, `--allowedTools`, `--mcp-config` 등). `agents` 설정은 플래그로 보내지 않습니다. 대신 연결한 뒤 stdin으로 보내는 initialize 요청에 실립니다(`:675-676`). 항상 스트리밍 모드를 쓰는 이유도 여기 있습니다. 주석에 따르면 큰 설정을 initialize 요청으로 보내기 위해서이고, TypeScript SDK와 동작을 맞춘 것입니다(`:247-249`, `:740-741`). `--resume=값`처럼 `=`를 붙이는 이유도 있습니다. 값이 `-`로 시작하면 CLI가 그 값을 별도 플래그로 해석할 수 있어서, 이를 막으려는 것입니다(`:591-598`).

3. **환경변수 설정**(`:764-823`):
   - `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 `CLAUDE_AGENT_SDK_VERSION`을 넣습니다.
   - 부모 환경의 `CLAUDECODE`는 지웁니다.
   - `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`을 넣습니다. CLI에 `session_state_changed` 프레임을 보내 달라고 요청하는 값입니다. `Query`는 이 프레임으로 실행이 끝났는지 판단합니다(`:55-58`).
   - OTEL trace context가 활성화돼 있으면 `TRACEPARENT`도 함께 넘깁니다.

4. **프로세스 시작**: `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=...)`로 띄웁니다(`:828-836`). stderr는 사용자가 `options.stderr` 콜백을 등록했을 때만 파이프로 받습니다(`:826`). 시작한 프로세스는 `_ACTIVE_CHILDREN`에 등록됩니다. 부모 Python이 갑자기 종료되면 `atexit` 핸들러가 이 목록의 프로세스에 SIGTERM을 보냅니다(`:72-82`).

5. **보내기(SDK → CLI)**: `write(data)`는 받은 문자열을 그대로 stdin에 씁니다(`:1036`). 직렬화는 하지 않습니다. 호출하는 쪽이 `json.dumps(...) + "\n"`을 만들어 넘깁니다(`query.py:788`). 쓰기는 `_write_lock` 안에서 일어납니다. 락 안에서 세 가지를 확인한 뒤에 씁니다(`:1020-1033`).
   - `_ready` 상태인지
   - 프로세스가 이미 종료되지 않았는지
   - 이전에 기록된 에러(`_exit_error`)가 없는지

   `close()`와 동시에 실행돼도 경쟁이 생기지 않게 하려는 장치입니다.

6. **받기(CLI → SDK)**: `read_messages()`가 stdout을 읽습니다.
   - anyio 스트림은 줄 단위가 아니라 임의 크기의 chunk(최대 64KiB)를 돌려줍니다. 그래서 `_LineFramer`가 `\n` 기준으로 완성된 줄을 다시 조립합니다(`:177-210`).
   - `_parse_stdout_line()`은 빈 줄과 `{`로 시작하지 않는 줄(예: `[SandboxDebug] ...`)을 건너뜁니다. `{`로 시작하는데 파싱에 실패하면 `CLIJSONDecodeError`를 던집니다(`:213-235`).
   - 메시지 하나가 `max_buffer_size`(기본 1MB, `:42`)를 넘으면 에러가 납니다. 아직 줄이 끝나지 않은 조각에도 같은 제한이 걸립니다(`:1065-1083`).
   - 첫 `system/init` 메시지가 오면 `claude_code_version`을 확인하고, 버전이 낮으면 경고만 남깁니다(`:1153-1189`).

7. **stdout이 끝났을 때**: 남은 꼬리 줄을 처리합니다. 파싱되면 내보내고, 잘린 JSON이면 버립니다(`:1096-1103`). 그다음 `process.wait()`로 종료 코드를 받습니다. 0이 아니면 `ProcessError`를 던집니다(`:1106-1118`).

8. **stderr**: 별도 태스크 `_handle_stderr()`가 같은 `_LineFramer`로 stderr를 줄 단위로 나눠 콜백에 넘깁니다. 콜백이 예외를 던져도 다음 줄은 계속 처리합니다(`:872-915`).

9. **종료**: `end_input()`은 stdin만 닫습니다. CLI는 이것을 입력 끝(EOF)으로 받습니다(`:1044-1050`). `close()`는 shield된 cancel scope 안에서 다음 순서로 진행합니다(`:949-1016`).
   - stderr 태스크를 취소합니다.
   - 락을 잡고 stdin을 닫습니다. 락은 최대 5초 기다립니다.
   - 프로세스가 스스로 끝나기를 5초 기다리고, 안 끝나면 `terminate()`, 다시 5초 뒤 `kill()`로 올라갑니다.

   처음 5초를 기다리는 이유는 주석에 있습니다. CLI가 세션 파일을 다 쓰기 전에 SIGTERM을 받으면 마지막 assistant 메시지가 사라지는 문제가 있었다고 합니다(#625, `:979-983`).

**참고할 점**

종료 코드가 0이 아닐 때 `ProcessError`의 `stderr` 필드에는 실제 출력이 아니라 고정 문구 `"Check stderr output for details"`가 들어갑니다(`:1116`). stderr를 콜백 없이는 아예 파이프로 받지 않기 때문입니다(`:826`). 그래서 콜백을 등록하지 않으면 CLI가 왜 실패했는지 예외만 보고는 알 수 없습니다. `stderr=None`이면 CLI의 stderr는 부모 프로세스의 stderr로 그대로 나갈 것으로 보입니다(추정).

**읽은 범위**: `transport/__init__.py`, `transport/subprocess_cli.py` 전체를 읽었습니다. `query.py`와 `client.py`는 `transport.write`/`read_messages`/`end_input`을 호출하는 줄만 grep으로 확인했습니다. 그 위에서 메시지 형식과 control protocol을 다루는 부분(`Query`)은 읽지 않았습니다.