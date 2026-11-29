**`SubprocessCLITransport`는 `claude` CLI를 자식 프로세스로 띄우고, stdin과 stdout으로 한 줄에 JSON 하나(NDJSON)씩 주고받는 저수준 통로입니다.**

물어보신 통신 방식은 이렇습니다. 보내는 쪽은 stdin에 JSON 문자열과 줄바꿈을 쓰고, 받는 쪽은 stdout을 줄 단위로 잘라 `dict`로 넘깁니다. 메시지 내용을 해석하는 일(제어 프로토콜, 메시지 라우팅)은 이 위에 있는 `Query`가 맡습니다(`__init__.py:16-18`).

### 전체 구조

```
Query ──(3) JSON + "\n"──▶ write() ──stdin──▶ claude CLI 프로세스
                                                  │ stdout (NDJSON)
Query ◀──(4) dict──── read_messages() ◀── _LineFramer(줄 조립)
                                                  │ stderr (콜백이 있을 때만)
                                     options.stderr(line) ◀┘
```

### 요청 하나 따라가기: `query("안녕")` (예시)

1. **CLI를 찾고 명령줄을 만든다.** 찾는 순서는 번들된 CLI, PATH의 `claude`, 정해진 설치 경로 몇 곳입니다(`subprocess_cli.py:272-328`). 명령은 늘 `--output-format stream-json --verbose ... --input-format stream-json` 모양입니다(`:523`, `:742`). 모델이나 도구 같은 옵션은 CLI 플래그가 되고, agents처럼 큰 설정은 플래그 대신 initialize 요청으로 보냅니다(`:247-248`, `:675-676`).
2. **프로세스를 띄운다.** `anyio.open_process`로 stdin과 stdout을 PIPE로 엽니다. stderr는 `options.stderr` 콜백이 있을 때만 PIPE로 엽니다(`:826-836`). 환경변수에는 `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 SDK 버전이 들어가고, 부모 환경의 `CLAUDECODE`는 뺍니다(`:764-770`).
3. **보낸다.** `write(data)`가 `_write_lock`을 잡고, 프로세스가 살아 있는지 확인한 뒤 stdin에 씁니다. 쓰다가 실패하면 그 뒤로는 계속 `CLIConnectionError`를 냅니다(`:1018-1042`). `"안녕"`을 user 메시지 JSON으로 만드는 일은 `Query` 쪽이 합니다(추정, 안 읽음).
4. **받는다.** stdout은 줄이 아니라 덩어리(chunk)로 들어옵니다. 그래서 `_LineFramer`가 `\n` 기준으로 줄을 다시 맞추고(`:177-210`), 각 줄을 `json.loads`해서 yield합니다(`:1056-1083`). 첫 `system/init` 메시지로 CLI 버전이 낮은지 확인해 경고합니다(`:1153-1189`).
5. **끝낸다.** `end_input()`이 stdin을 닫아 CLI에 EOF를 보냅니다(`:1044-1050`). `close()`는 정상 종료를 5초 기다리고, 안 끝나면 SIGTERM을 보낸 뒤 5초, 그래도 안 끝나면 SIGKILL을 보냅니다(`:984-1001`). 종료 코드가 0이 아니면 `ProcessError`가 납니다(`:1112-1118`).

### 기억할 것

- **프롬프트가 문자열이어도 늘 stdin 스트리밍 모드입니다**(`:247-249`). 프롬프트는 명령줄 인자로 넘어가지 않습니다. 이 파일은 `_prompt`를 저장만 하고 직접 쓰지 않습니다.
- **stdout에서 JSON이 아닌 줄은 조용히 버립니다.** 예를 들어 `[SandboxDebug] ...` 같은 줄입니다. 반면 `{`로 시작하는데 파싱이 안 되는 줄은 에러를 냅니다(`:213-235`).
- **메시지 하나는 기본 1MB까지입니다**(`:42`). 넘으면 `CLIJSONDecodeError`가 나고(`:1065-1073`), 한도는 `max_buffer_size`로 바꿀 수 있습니다.

읽은 것은 `transport/__init__.py`와 `subprocess_cli.py` 전체입니다. `Query`(`_internal/query.py` 추정)와 제어 프로토콜 메시지 형식은 읽지 않았습니다. 실패할 때의 동작이나 지켜지는 규칙까지 보려면 "자세히"라고 해 주세요.