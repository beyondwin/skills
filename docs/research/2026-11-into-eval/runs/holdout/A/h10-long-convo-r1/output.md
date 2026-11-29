transport 레이어는 Claude Code CLI를 자식 프로세스로 띄우고, 표준 입출력(stdin/stdout)으로 **한 줄에 JSON 하나씩(NDJSON)** 주고받습니다. 이 레이어는 문자열을 쓰고 JSON을 읽는 일만 합니다. 제어 프로토콜과 메시지 라우팅은 그 위의 `Query` 클래스가 맡습니다.

## 구조
- **`Transport`** (`__init__.py`): 추상 인터페이스입니다. `connect`, `write`, `read_messages`, `end_input`, `close`, `is_ready`를 정의합니다. 원격 연결 같은 커스텀 transport를 만들 때 이것을 구현합니다.
- **`SubprocessCLITransport`** (`subprocess_cli.py`): 유일한 구현체로, 로컬 CLI 프로세스와 통신합니다.

## 통신 흐름

**1. 프로세스 실행** (`connect`, `subprocess_cli.py:746`)
- CLI 위치를 찾고 명령을 조립합니다. 핵심 플래그는 `--output-format stream-json --verbose ... --input-format stream-json`입니다(`:523`, `:742`). 입력과 출력이 모두 스트리밍 JSON입니다.
- `anyio.open_process`로 stdin과 stdout을 파이프로 연결합니다. stderr는 사용자가 `options.stderr` 콜백을 등록했을 때만 파이프로 받습니다(`:826`).
- 환경변수도 넣습니다. `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 SDK 버전, OTEL trace context 등이 들어가고, `CLAUDECODE`는 제거합니다.

**2. 보내기** (`write`, `:1018`)
- JSON 문자열에 개행을 붙여 stdin에 씁니다.
- `_write_lock`으로 동시 쓰기를 막고, 쓰기 전에 프로세스가 이미 종료됐는지 확인합니다.
- `end_input()`은 stdin을 닫아 CLI에 EOF를 보냅니다.

**3. 받기** (`read_messages`, `:1056`)
- stdout은 줄 단위가 아니라 임의 크기의 청크(최대 64KiB)로 들어옵니다. 그래서 `_LineFramer`(`:177`)가 청크를 이어 붙여 완성된 줄을 만듭니다.
- 완성된 줄은 `_parse_stdout_line`(`:213`)이 처리합니다.
  - 빈 줄이나 `{`로 시작하지 않는 줄(예: `[SandboxDebug]` 같은 디버그 출력)은 무시합니다.
  - JSON처럼 보이는데 파싱에 실패하면 `SDKJSONDecodeError`를 던집니다.
- 메시지 하나가 `max_buffer_size`를 넘으면 에러를 냅니다. 개행 없이 출력이 계속 쌓이는 경우에 대비한 장치입니다.
- stdout이 끝나면 종료 코드를 확인하고, 0이 아니면 `ProcessError`를 던집니다.

**4. stderr** (`_handle_stderr`, `:872`)
- 백그라운드 태스크가 stderr도 같은 방식으로 줄 단위로 나눠 사용자 콜백에 넘깁니다.
- 콜백에서 예외가 나도 읽기 루프는 계속 돕니다.

**5. 종료** (`close`, `:917`)
- 정리 작업 전체가 취소에 막히지 않는 scope(shielded cancel scope) 안에서 실행됩니다.
- stdin을 닫고 최대 5초 기다립니다. CLI가 세션 파일을 다 쓸 시간을 주려는 것입니다.
- 그래도 끝나지 않으면 SIGTERM을 보내고 5초, 그다음 SIGKILL을 보내고 5초를 기다립니다.
- 끝내 회수하지 못한 프로세스는 `_ACTIVE_CHILDREN`에 남겨 두고, 프로그램 종료 시 정리 루틴이 처리합니다.

```
SDK (Query)  ──write(JSON+\n)──▶  stdin  ──▶ ┐
                                              │ claude CLI
SDK (Query)  ◀──dict yield──── stdout (NDJSON)┘
                               stderr ──▶ options.stderr 콜백
```