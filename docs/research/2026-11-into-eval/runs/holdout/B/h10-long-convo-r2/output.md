transport 코드를 다 읽었고, 이제 설명을 씁니다.

**한 줄 요약:** transport 레이어는 `claude` CLI를 자식 프로세스로 띄우고, 한 줄에 JSON 하나씩(NDJSON) stdin으로 보내고 stdout으로 받습니다. 줄의 내용을 해석하는 일은 하지 않습니다.

**전체 구조**

```
Query / client ──(1,2,3) JSON+"\n"──▶ SubprocessCLITransport ──stdin──▶ claude CLI
      ▲                                                                      │
      └──(4) dict ◀── 줄 단위로 잘라 json.loads ◀──────────stdout──────────┘
                                            (stderr: 콜백을 줬을 때만 줄 단위로 전달)
```

**요청 하나 따라가기:** `query("안녕")`처럼 문자열 프롬프트를 보낸다고 해 봅시다 (예시).

1. **실행:** `connect()`가 CLI를 찾습니다. 순서는 패키지에 들어 있는 CLI, `PATH`, 알려진 설치 위치입니다. 그다음 `claude --output-format stream-json --verbose … --input-format stream-json` 명령을 만들어 `anyio.open_process`로 띄웁니다. stdin과 stdout은 항상 파이프로 연결합니다.
2. **초기화:** Query가 `{"type":"control_request","request_id":…,"request":{…initialize…}}`를 한 줄로 `write()`합니다. 여러 곳에서 동시에 써도 줄이 섞이지 않도록 쓰기는 lock 안에서 합니다.
3. **프롬프트 전송:** client가 `{"type":"user","message":{"role":"user","content":"안녕"},…}`를 한 줄로 stdin에 씁니다.
4. **응답 수신:** `read_messages()`가 stdout을 읽습니다. stdout은 줄 단위가 아니라 임의의 조각으로 들어오기 때문에 `_LineFramer`가 조각을 이어 붙여 완전한 줄로 만듭니다. `{`로 시작하지 않는 줄(디버그 출력 등)은 건너뛰고, 나머지는 `json.loads`로 파싱해 dict로 넘깁니다. 메시지 하나가 1MB(기본값)를 넘으면 오류를 냅니다.
5. **종료:** 결과가 오면 `end_input()`이 stdin을 닫고, `close()`가 프로세스를 정리합니다. 5초 기다려도 안 끝나면 SIGTERM을 보내고, 다시 5초 뒤에는 SIGKILL을 보냅니다. CLI가 0이 아닌 코드로 끝났으면 `ProcessError`를 냅니다.

**기억할 것**

- **transport는 줄을 옮기기만 합니다.** `request_id`로 응답을 짝짓는 일, 훅, 권한 콜백 같은 control protocol은 그 위의 Query가 맡습니다 (`transport/__init__.py:16-18`).
- **요청은 양쪽에서 옵니다.** 같은 파이프로 CLI도 SDK에 control request를 보내고(훅, SDK MCP, `can_use_tool`), SDK는 stdin으로 응답을 돌려줍니다 (`query.py:743`). 그래서 이런 기능이 켜져 있으면 결과가 올 때까지 stdin을 닫지 않습니다.
- **항상 스트리밍 모드입니다.** 문자열 프롬프트도 CLI 인자로 넘기지 않고 stdin으로 보냅니다. agents처럼 큰 설정은 initialize 요청에 실려 갑니다 (`subprocess_cli.py:247-249`, `740-742`).

이 설명은 `transport/__init__.py`, `subprocess_cli.py` 전체, 그리고 `query.py`와 `client.py`에서 `write`/`end_input`을 부르는 부분만 보고 썼습니다. Query가 받은 메시지를 어떻게 나눠 보내는지(`query.py`의 나머지)는 읽지 않았습니다.