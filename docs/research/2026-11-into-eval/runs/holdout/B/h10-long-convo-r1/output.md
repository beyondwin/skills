transport 레이어는 Claude Code CLI를 자식 프로세스로 띄우고, 그 프로세스의 stdin과 stdout으로 **한 줄에 JSON 하나(NDJSON)**를 주고받습니다.

- **보내기:** SDK가 JSON에 `"\n"`을 붙여 CLI의 **stdin**에 씁니다.
- **받기:** CLI가 **stdout**에 쓴 줄을 SDK가 한 줄씩 읽어 dict로 바꿉니다.
- **stderr:** 기본으로는 파이프를 연결하지 않습니다. 사용자가 `options.stderr` 콜백을 넘겼을 때만 줄 단위로 읽어 그 콜백에 넘깁니다.

**한 줄 요약**
`SubprocessCLITransport`는 문자열을 받아 stdin에 쓰고, stdout에서 읽은 메시지를 dict로 내놓습니다. 그 메시지를 해석하는 일(control protocol, 메시지 라우팅)은 이 레이어가 아니라 위쪽 `Query`가 맡습니다.

**쓰임**
`query()`나 `ClaudeSDKClient`를 쓰면 내부에서 자동으로 만들어집니다. 원격 연결처럼 다른 통로를 쓰고 싶으면 `__init__.py`의 추상 클래스 `Transport`를 구현해 갈아 끼울 수 있습니다. 이 클래스의 메서드는 `connect` · `write` · `read_messages` · `end_input` · `close` · `is_ready`입니다.

**입력과 출력**
```
SDK ──write("{...}\n")──▶ stdin  ┐
                                 ├─ claude --input-format stream-json --output-format stream-json --verbose
SDK ◀──yield dict──────── stdout ┘
(options.stderr 콜백 ◀── stderr 한 줄씩, 콜백이 있을 때만)
```

**입력 하나 따라가기** — `query(prompt="2+2는?")` (예시)
1. **`connect()`:** CLI 경로를 찾고 위 옵션으로 명령을 만듭니다. 그다음 `anyio.open_process`로 프로세스를 띄웁니다(stdin과 stdout은 PIPE). 환경변수에는 `CLAUDE_CODE_ENTRYPOINT=sdk-py`와 SDK 버전이 들어갑니다.
2. **initialize:** `Query.initialize()`가 먼저 `control_request`라는 JSON 한 줄을 stdin에 씁니다.
3. **프롬프트 전송:** `{"type":"user","message":{"role":"user","content":"2+2는?"},...}`에 `"\n"`을 붙여 stdin에 씁니다(`_internal/client.py:184-190`). `write()`는 lock을 잡고 씁니다. 프로세스가 이미 끝났으면 `CLIConnectionError`를 냅니다.
4. **응답 받기:**
   - stdout은 줄 단위가 아니라 최대 64KiB짜리 덩어리로 들어옵니다. `_LineFramer`가 이것을 `\n` 기준으로 다시 이어 붙여 줄로 만듭니다.
   - `{`로 시작하지 않는 줄(예: `[SandboxDebug] ...`)은 건너뜁니다. 나머지는 `json.loads`로 dict로 바꿔 `yield`합니다.
   - 첫 `system/init` 메시지를 받으면 CLI 버전을 확인합니다.
5. **종료:**
   - `end_input()`이 stdin을 닫으면, CLI는 EOF를 받고 스스로 끝납니다.
   - `close()`는 5초를 기다리고, 그래도 안 끝나면 SIGTERM을 보내고 다시 5초를 기다리고, 마지막으로 SIGKILL을 보냅니다. 바로 죽이지 않는 이유는 CLI가 세션 파일을 다 쓸 시간을 주려는 것입니다(#625).
   - 프로세스가 0이 아닌 종료 코드로 끝나면 `ProcessError`가 납니다.

**주의할 점**
- **조용히 버려지는 데이터:** stdout이 끝날 때 줄바꿈 없이 남은 조각이 잘린 JSON이면 오류 없이 버립니다. 로그는 debug 수준으로만 남습니다. 메시지 하나가 사라져도 겉으로는 정상처럼 보일 수 있습니다.
- **크기 제한:** 한 줄이 `max_buffer_size`(기본 1MB)를 넘으면 `SDKJSONDecodeError`가 납니다. 이 경우는 오류가 그대로 드러납니다.

읽은 것은 `transport/__init__.py` 전체와 `subprocess_cli.py`의 주요 부분입니다(170–270줄, 519–530줄, 746–1193줄). 그리고 `write()`를 부르는 곳을 `query.py`와 `client.py`에서 grep으로 찾았습니다. `_build_command`의 옵션 처리 대부분(530–745줄)과 `query.py`의 control protocol 본문은 읽지 않았습니다.