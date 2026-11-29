저장소 루트에 `repo-map.html`을 만들었습니다. 외부 리소스 없이 그 파일 하나로 열립니다. 그림은 직접 그린 SVG와 CSS입니다.

**결론:** `query()`는 얇은 껍데기입니다. 실제 일은 세 곳이 나눠 맡습니다.
- `InternalClient`가 `SubprocessCLITransport`로 claude CLI를 자식 프로세스로 띄웁니다.
- `Query`가 그 프로세스의 stdin/stdout 위에서 한 줄에 JSON 하나씩 주고받는 제어 프로토콜(NDJSON)을 처리합니다. 처음의 `initialize` 요청과, 권한 확인·훅·SDK MCP처럼 CLI가 SDK에 되묻는 요청이 여기서 오갑니다.
- `parse_message`가 일반 메시지를 타입이 붙은 `Message`로 바꿔 `yield`합니다.

문자열 프롬프트를 넘겨도 내부는 항상 스트리밍 모드입니다.

**페이지 구성**
1. **저장소 지도:** 공개 API → `_internal/` → `transport/` → 번들 CLI 순서의 층 구조입니다. `query()`가 지나가는 파일은 주황 테두리로 표시했고, 파일마다 줄 수를 붙였습니다.
2. **`query()` 시퀀스 다이어그램:** 준비 → CLI 프로세스 기동 → initialize 핸드셰이크 → 대화 → 종료의 5단계, 22개 화살표입니다. 화살표마다 `file:line`을 달았습니다. CLI 명령줄과 환경변수 뼈대, "왜 항상 스트리밍인가"와 "왜 `close()`를 shield로 감싸나" 설명을 함께 넣었습니다.
3. **읽기 루프 분기:** stdout 한 줄이 `type`에 따라 5갈래로 나뉘는 그림입니다. 에러가 나면 `ProcessError`가 `ResultError`로 바뀌는 경로도 담았습니다.
4. **stdin을 닫는 시점:** hooks, `can_use_tool`, SDK MCP 서버 중 하나라도 있으면 stdin을 run이 끝날 때까지 열어 둡니다. 이 조건과 대기 상한(기본 600000ms)을 정리했습니다.

**판단:** 놓치기 쉬운 점이 두 가지 있습니다.
- custom `transport`를 넘기면 model, cwd, permission_mode처럼 명령줄 플래그로 바뀌는 옵션이 적용되지 않습니다(`query.py:63-70`).
- 코드에 적힌 한계가 있습니다. session state를 보고하지 않는 CLI에 `AsyncIterable` 프롬프트를 쓰면, 뒤 턴의 제어 요청이 이미 닫힌 stdin을 만날 수 있습니다(`_internal/query.py:1129-1133`).

**확인 못 한 것:** 렌더링 결과는 눈으로 보지 못했습니다. headless Chrome 스크린샷이 샌드박스에 막혔습니다. HTML 파싱은 통과했지만 SVG 라벨 일부가 좁은 칸에서 옆 세로선에 겹칠 수 있습니다. 직접 열려면 `open repo-map.html`을 실행하세요.

**읽은 범위:** `query.py`, `_internal/client.py`, `_internal/query.py`, `transport/__init__.py`, `transport/subprocess_cli.py`(관련 구간), `message_parser.py`(분기 부분), `types.py:2383-2425`, `client.py:200-225`, `CLAUDE.md`를 읽었습니다. 세션 저장 계열(`sessions.py`, `session_*`), `sdk_mcp_bridge.py` 내부, 테스트 본문은 이름과 줄 수만 확인했습니다. 페이지 하단에도 같은 범위를 적었습니다.

파일은 아직 커밋하지 않았습니다(`git status`: untracked).