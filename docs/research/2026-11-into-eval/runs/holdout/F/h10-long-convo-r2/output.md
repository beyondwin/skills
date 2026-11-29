`transport`는 Claude Code CLI를 자식 프로세스로 띄우고, **stdin/stdout으로 줄바꿈 단위 JSON(NDJSON)을 주고받는 방식**으로 통신해요. 이 계층은 원시 입출력만 맡고, 제어 프로토콜과 메시지 라우팅은 그 위의 `Query` 클래스가 처리해요.

**1. 인터페이스 (`__init__.py`)**
추상 클래스 `Transport`가 `connect`, `write`, `read_messages`, `end_input`, `close`, `is_ready`를 정의해요. 원격 연결 같은 다른 통신 방식을 직접 구현할 수 있도록 열어둔 인터페이스예요.

**2. 프로세스 실행 (`SubprocessCLITransport.connect`)**
- 번들된 CLI나 시스템에 설치된 `claude`를 찾아서 다음 명령으로 실행해요:
  `claude --output-format stream-json --verbose ... --input-format stream-json`
  즉 입력과 출력이 모두 스트리밍 JSON이에요 (`subprocess_cli.py:523`, `:742`).
- 옵션 대부분(MCP 서버, 설정, JSON 스키마 등)은 CLI 인자로 넘기고, 일부는 환경변수로 넘겨요.
- `anyio.open_process`로 stdin과 stdout을 파이프로 연결해요. stderr는 사용자가 `options.stderr` 콜백을 등록했을 때만 파이프로 받아서 줄 단위로 콜백에 넘겨요 (`:826`).

**3. 보내기 (`write`)**
- `json + "\n"` 문자열을 stdin에 씁니다.
- 동시에 여러 곳에서 쓰거나 `close()`와 겹치지 않도록 `_write_lock`으로 보호해요.
- 프로세스가 이미 끝났거나 쓰기에 실패하면 `CLIConnectionError`를 던져요 (`:1018`).

**4. 받기 (`read_messages`)**
- stdout은 줄 단위가 아니라 최대 64KiB 덩어리로 들어와요. 그래서 `_LineFramer`가 덩어리를 이어 붙여 완전한 줄로 다시 맞춰요 (`:177`).
- 각 줄은 이렇게 처리해요 (`:213`):
  - 빈 줄이나 `{`로 시작하지 않는 줄(예: `[SandboxDebug]` 같은 디버그 출력)은 건너뜀
  - JSON 파싱에 실패하면 `SDKJSONDecodeError`
- 메시지 하나가 `max_buffer_size`를 넘으면 에러를 내요.
- 스트림이 끝나면 프로세스 종료 코드를 확인하고, 0이 아니면 `ProcessError`를 내요.

**5. 종료 (`end_input` / `close`)**
- `end_input`은 stdin을 닫아서 CLI에 입력이 끝났다는 EOF를 보내요.
- `close`는 stderr 리더를 멈추고 stdin을 닫은 뒤 아래 순서로 정리해요 (`:979`):
  - 최대 5초 동안 정상 종료를 기다림. CLI가 세션 파일을 다 쓸 시간을 주기 위해서예요.
  - 그래도 안 끝나면 SIGTERM을 보내고 5초 더 기다림
  - 그래도 안 끝나면 SIGKILL
- 끝까지 정리하지 못한 프로세스는 프로그램 종료 시 실행되는 정리 함수가 마지막으로 처리해요.

정리하면 SDK가 보낸 사용자 메시지와 제어 요청은 stdin으로, CLI가 보낸 응답·도구 호출·결과 메시지는 stdout으로 오가고, 모두 한 줄에 JSON 하나 형식이에요.