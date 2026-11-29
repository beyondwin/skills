`Transport` 추상 클래스(`transport/__init__.py`)는 원시 I/O만 담당합니다. 구현체는 `SubprocessCLITransport`(`subprocess_cli.py`) 하나이고, `claude` CLI를 자식 프로세스로 띄운 뒤 **stdin/stdout으로 줄 단위 JSON(NDJSON)을 주고받습니다.** 아래는 `subprocess_cli.py`에서 직접 읽은 내용입니다.

## 1. 프로세스 실행 (`connect`, `subprocess_cli.py:746`)
- CLI는 항상 **양방향 스트리밍 모드**로 띄웁니다(`:523`, `:742`).
  ```
  claude --output-format stream-json --verbose ... --input-format stream-json
  ```
- 옵션(모델, MCP 서버, JSON 스키마 등)은 커맨드라인 인자로 바꿔서 넘깁니다(`_build_command`).
- 환경변수로 `CLAUDE_CODE_ENTRYPOINT=sdk-py` 등을 넣고 `cwd`를 지정합니다.
- `anyio.open_process`로 stdin과 stdout을 파이프로 엽니다(`:828`). stderr는 사용자가 `options.stderr` 콜백을 등록한 경우에만 파이프로 엽니다.

## 2. 보내기: SDK → CLI (`write`, `:1018`)
- JSON 문자열 한 줄(`...\n`)을 stdin에 씁니다.
- `_write_lock`으로 쓰기를 직렬화해서 `close()`/`end_input()`과 경합이 생기지 않게 합니다.
- 프로세스가 이미 종료됐거나 이전 쓰기가 실패했다면 `CLIConnectionError`를 던집니다.
- `end_input()`은 stdin을 닫아 CLI에 EOF를 보냅니다.

## 3. 받기: CLI → SDK (`read_messages`, `:1056`)
- stdout은 줄 단위가 아니라 **청크 단위**로 들어옵니다(최대 64KiB). 그래서 `_LineFramer`(`:177`)가 청크를 이어 붙여 `\n` 기준으로 완성된 줄만 꺼냅니다.
- `_parse_stdout_line`(`:213`)은 다음처럼 처리합니다.
  - 빈 줄, 그리고 `{`로 시작하지 않는 디버그 출력(`[SandboxDebug]` 등)은 건너뜁니다.
  - `{`로 시작하는데 파싱이 안 되면 손상된 줄로 보고 `SDKJSONDecodeError`를 던집니다.
- 메시지 하나가 `max_buffer_size`를 넘으면 에러를 던집니다. 메모리 보호용입니다.
- stdout이 끝나면 남은 꼬리 데이터를 처리하고 종료 코드를 확인합니다. 0이 아니면 `ProcessError`를 던집니다.

## 4. stderr (`_handle_stderr`, `:872`)
- 별도 태스크가 stderr를 줄 단위로 읽어서 사용자 콜백에 한 줄씩 넘깁니다.
- 콜백에서 예외가 나도 읽기는 계속됩니다.

## 5. 종료 (`close`, `:917`)
1. stderr 태스크를 취소합니다.
2. stdin을 닫아 EOF를 보냅니다.
3. **5초간 정상 종료를 기다립니다.** CLI가 세션 파일을 flush할 시간을 주는 것이고, 기다리지 않으면 마지막 메시지가 유실될 수 있습니다(#625).
4. 그래도 안 끝나면 SIGTERM을 보내고 다시 5초 기다린 뒤, SIGKILL을 보냅니다.
5. 회수하지 못한 자식 프로세스는 atexit 정리기가 처리하도록 `_ACTIVE_CHILDREN` 목록에 남겨 둡니다.

## 상위 계층과의 관계
transport는 JSON dict를 그대로 읽고 쓸 뿐이고 메시지 의미는 해석하지 않습니다. `__init__.py` 주석에 따르면 그 위의 `Query` 클래스가 제어 프로토콜(초기화 요청, 권한/훅 콜백 등)과 메시지 라우팅을 맡습니다. `Query` 쪽 코드는 아직 열어 보지 않았습니다.