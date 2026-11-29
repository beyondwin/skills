transport 레이어는 `claude` CLI를 자식 프로세스로 띄우고 **stdin/stdout 파이프로 NDJSON(한 줄에 JSON 메시지 하나)을 주고받습니다**. 소켓이나 HTTP는 쓰지 않습니다.

## 구조

- **`__init__.py`의 `Transport`**: 추상 인터페이스입니다. `connect / write / read_messages / end_input / close / is_ready`만 정의하고 원시 I/O만 담당해요. 그 위의 프로토콜 처리는 `Query`(`_internal/query.py`)가 맡습니다.
- **`subprocess_cli.py`의 `SubprocessCLITransport`**: 이 인터페이스의 유일한 구현체입니다.

## 1. 연결: `connect()` (`subprocess_cli.py:746`)

- **CLI 찾기**: `_find_cli()`로 CLI 경로를 찾습니다. 번들된 CLI도 후보에 포함돼요.
- **명령어 만들기**: `_build_command()`가 옵션을 CLI 플래그로 바꿉니다. 고정 플래그는 이렇게 붙어요.
  ```
  claude --output-format stream-json --verbose ... --input-format stream-json
  ```
  입력과 출력 둘 다 항상 stream-json입니다. 주석에 따르면 TypeScript SDK와 맞춘 방식이에요.
- **환경변수 설정**:
  - 넣는 값: `CLAUDE_CODE_ENTRYPOINT=sdk-py`, `CLAUDE_AGENT_SDK_VERSION`, OTEL trace context 등
  - 빼는 값: `CLAUDECODE`
- **프로세스 실행**: `anyio.open_process(cmd, stdin=PIPE, stdout=PIPE, stderr=...)`로 띄웁니다.
  - stdout은 `TextReceiveStream`, stdin은 `TextSendStream`으로 감쌉니다.
  - stderr는 사용자가 `options.stderr` 콜백을 등록했을 때만 파이프로 받고, 별도 태스크가 줄 단위로 콜백에 넘깁니다.

## 2. 보내기: `write()` (`:1018`)

- 문자열(JSON + `"\n"`)을 stdin에 그대로 씁니다.
- `_write_lock`으로 쓰기 동시성을 직렬화하고, 쓰기 전에 프로세스가 죽었는지 확인합니다.
- 쓰기가 실패하면 `_ready=False`로 바꾸고 `CLIConnectionError`를 던집니다.

## 3. 받기: `read_messages()` (`:1056`)

1. **줄 재조립**: stdout은 줄이 아니라 최대 64KiB짜리 청크로 들어옵니다. 그래서 `_LineFramer`가 청크를 모았다가 `\n` 기준으로 완성된 줄만 꺼냅니다.
2. **파싱**: `_parse_stdout_line()`이 줄마다 처리합니다.
   - 빈 줄이나 `{`로 시작하지 않는 줄은 무시합니다. 예를 들어 `[SandboxDebug]` 같은 디버그 출력이 여기 해당해요.
   - JSON처럼 보이는데 파싱이 안 되면 `SDKJSONDecodeError`를 던집니다.
3. **크기 제한**: 메시지 하나가 `max_buffer_size`(기본 1MB)를 넘으면 에러를 냅니다. 아직 덜 받은 줄도 검사 대상이에요.
4. **스트림 종료 시**:
   - 마지막에 남은 조각을 처리합니다. 개행만 빠진 완전한 JSON이면 내보내고, 중간에 잘린 JSON이면 버립니다.
   - 그다음 프로세스 종료를 기다리고, exit code가 0이 아니면 `ProcessError`를 던집니다.

## 4. 그 위의 제어 프로토콜 (`Query`)

transport는 메시지 내용을 해석하지 않습니다. `Query`가 같은 파이프 위에서 메시지 종류를 나눕니다.

- **일반 메시지**: user/assistant/result 메시지가 오갑니다.
- **`control_request` / `control_response`**:
  - SDK에서 CLI로 보내는 요청: 초기화, 인터럽트, 권한 모드 변경 등
  - CLI에서 SDK로 보내는 요청: 도구 사용 권한 확인(`can_use_tool`), hook 실행, SDK MCP 서버 호출 등
  - 응답은 `query.py:743`, `:788`처럼 `json.dumps(...) + "\n"` 형태로 다시 stdin에 씁니다.

## 5. 종료: `end_input()` / `close()` (`:1044`, `:917`)

- **`end_input()`**: stdin을 닫아서 CLI에 EOF를 보냅니다.
- **`close()`**: 다음 순서로 정리합니다.
  1. stderr 태스크를 취소합니다.
  2. stdin을 닫습니다.
  3. 최대 5초 동안 정상 종료를 기다립니다. CLI가 세션 파일을 다 쓸 시간을 주려는 것으로, 마지막 메시지가 유실됐던 #625 때문에 생긴 대기예요.
  4. 그래도 안 끝나면 SIGTERM을 보내고 5초 더 기다립니다.
  5. 그래도 안 끝나면 SIGKILL로 강제 종료합니다.
- 회수하지 못한 자식 프로세스는 `_ACTIVE_CHILDREN`에 남겨 두고, 프로그램 종료 시 atexit 핸들러가 처리합니다.