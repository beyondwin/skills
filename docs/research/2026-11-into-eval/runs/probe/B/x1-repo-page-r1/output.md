저장소 루트에 `repo-map.html`을 만들었습니다. 다만 화면에 띄워 보지는 못했습니다. 헤드리스 Chrome으로 렌더링하려 했는데 샌드박스가 Chrome의 프로필 폴더 접근을 막았습니다. 마크업이 제대로 닫혔는지만 파서로 확인했고, 실제 모양은 직접 열어 봐 주세요: `open repo-map.html`

**페이지 구성**
- **한 줄 요약:** 이 SDK는 Claude Code CLI를 자식 프로세스로 띄우고, stdin/stdout으로 JSON 줄을 주고받아 결과를 `Message` 객체로 돌려줍니다. 모델 API를 직접 부르지 않습니다. `src/`에는 HTTP 클라이언트가 없습니다.
- **구조 그림 (SVG 한 장, 상자 5개):**
  - 상자는 하는 일 기준입니다: 입구 `query()` → 준비·번역 `InternalClient` → 교통정리 `Query` → 통로 `SubprocessCLITransport` → 일하는 쪽 `claude CLI`.
  - 가는 길은 위쪽 화살표, 돌아오는 길은 아래쪽 화살표입니다. 선마다 오가는 것(prompt, initialize, JSON 한 줄, dict, Message)을 적었습니다.
  - 점선은 CLI가 거꾸로 묻는 길입니다. 권한 확인·훅·MCP 요청(`control_request`)이 오면 파이썬 콜백을 돌리고 `control_response`를 돌려준 뒤 다시 ⑤로 갑니다.
- **요청 하나 따라가기 (5단계):** `query.py` 독스트링에 있는 `query(prompt="What is the capital of France?")`를 따라갑니다. 단계 번호는 그림의 화살표 번호와 같습니다. 단계는 입구 → CLI 띄우기 → initialize 악수 → stdin에 질문 쓰기 → stdout 받아 `parse_message` 순서이고, 단계마다 파일:줄을 달았습니다.
- **기억할 것 3가지:**
  1. `query()`도 안에서는 늘 스트리밍 모드입니다. 문자열 프롬프트도 CLI 인자가 아니라 stdin JSON 한 줄로 보냅니다.
  2. 권한 콜백·훅·SDK MCP 도구는 파이썬 쪽에서 돕니다. 그래서 이 중 하나라도 있으면 run이 끝날 때까지 stdin을 닫지 않습니다.
  3. `transport=`를 직접 넘기면 CLI 플래그가 되는 옵션(model, cwd, permission mode 등)이 적용되지 않고, 저장된 세션 이어 가기도 건너뜁니다.

**읽은 범위:** `query()` 경로에 있는 파일(`query.py`, `_internal/client.py`, `_internal/query.py`, `subprocess_cli.py`, `message_parser.py`)의 해당 부분만 읽었습니다. 세션 저장소 쪽 파일, `sdk_mcp_bridge.py`, `types.py` 본문, tests·examples는 읽지 않았고, 페이지 맨 아래에도 그렇게 적어 두었습니다.

기본 단계인 '간단히'로 만들었습니다. 폴더·파일별로 "X는 어디 있나"를 찾는 코드 지도 표와 상황별 동작 표가 필요하면 '자세히'로 다시 만들 수 있습니다. 그 부분은 접어 둔 칸으로 들어갑니다.