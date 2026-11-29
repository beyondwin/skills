`repo-map.html`을 저장소 루트에 만들었습니다. 외부 의존성 없는 파일 한 개라서 브라우저에서 바로 열면 됩니다.

**구성 (8개 섹션, 대부분 그림)**
1. **계층 구조도**: 사용자 코드 → 공개 API → `_internal` → Transport → Claude Code CLI 자식 프로세스. 각 층이 stdin/stdout NDJSON으로 이어지는 모습을 그렸습니다.
2. **디렉터리 트리 + 파일별 줄 수 막대그래프**: `query()` 경로에 나오는 파일은 ★로 강조했습니다.
3. **`query()` 시퀀스 다이어그램**: 사용자 / `query()` / `InternalClient` / `Query` / `SubprocessCLITransport` / CLI 사이를 22단계로 그렸습니다. 아래 표에 단계별 설명과 `파일:줄` 위치를 달았습니다.
4. **`_read_messages()` 라우팅도**: stdout 한 줄이 `type`에 따라 어디로 가는지 보여 줍니다. control_response, control_request(권한/훅/MCP), cancel, transcript_mirror, result로 갈라지고, 나머지는 사용자에게 가는 Message가 됩니다.
5. **stdin 닫는 시점 결정 흐름**: 훅, 권한 콜백(`can_use_tool`), SDK MCP 서버가 있으면 `idle` 상태가 되거나 10분 상한에 걸릴 때까지 stdin을 닫지 않습니다.
6. **옵션 → CLI 플래그 매핑**: 옵션 대부분은 argv 플래그가 되고, hooks/agents/skills는 initialize 요청으로 따로 보냅니다.
7. **메시지 타입 카드와 에러 클래스 계층**
8. **`query()`와 `ClaudeSDKClient` 비교표**

**확인한 것과 못 한 것**
- 내용은 `query.py`, `_internal/client.py`, `_internal/query.py`, `transport/subprocess_cli.py`, `message_parser.py`, `types.py`, `_errors.py`를 직접 읽고 정리했습니다. 줄 번호는 커밋 `ddbc7c4` 기준입니다.
- 브라우저 렌더링은 확인하지 못했습니다. 샌드박스가 headless Chrome 실행을 막았습니다. 대신 Node로 페이지 스크립트를 돌려 오류가 없는지 보고, 시퀀스 다이어그램 글자가 그림 밖으로 나가는지 근사 계산으로 검사했습니다. 넘친 라벨 1개는 짧게 고쳤습니다.
- 시퀀스 다이어그램과 단계 표, 파일 분량 막대는 페이지 안의 JavaScript로 그리므로 JS를 끄면 이 부분이 보이지 않습니다.

직접 열어 보시려면 이 명령을 쓰시면 됩니다:
```
open repo-map.html
```