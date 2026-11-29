PR #3627에서 바뀌는 것은 하나입니다. 2026-07-28 연결에서 `Client.call_tool`이 서버로부터 `-32020`(`HeaderMismatch`, 헤더와 본문 인자가 맞지 않는다는 거절)을 받으면, `tools/list`를 다시 받아 온 뒤 같은 호출을 **한 번** 다시 보냅니다.

**리스크 요약.** 실행 코드는 `src/mcp/client/client.py`에 +39줄뿐이라 범위는 좁습니다. 리뷰할 곳은 세 군데입니다.
1. 재시도 조건에 **트랜스포트 검사가 없습니다.** stdio 같은 HTTP가 아닌 2026-07-28 연결에서도 재시도가 돕니다. 그 경우 `-32020`은 tool 핸들러가 직접 던진 것뿐이라, 다시 보내면 tool이 두 번 실행됩니다(추정).
2. 재시도는 **input-required 라운드마다** 따로 돕니다. 본문의 "한 번만 다시 보낸다"보다 범위가 넓습니다.
3. **목록을 받지 않은 tool을 여러 개 동시에 호출하면** 각 호출이 따로 전체 re-list를 돌립니다. 중복을 막는 장치가 없습니다.

아래는 `아주 자세히` 단계입니다. 줄 번호는 diff 헝크에서 계산한 병합 후 기준입니다.

---

## 간단히

**한 줄 요약**
2026-07-28 Streamable HTTP에서 `x-mcp-header`가 붙은 tool을 목록 없이 호출하면, 예전에는 `-32020`이 바로 올라왔습니다. 이제는 클라이언트가 스스로 고쳐서 성공합니다.

**왜 바꿨나**
클라이언트는 tool 스키마를 알아야 `Mcp-Param-*` 헤더를 만들 수 있습니다. 그래서 목록을 받지 않은 tool, 또는 목록을 받은 뒤 스키마에 annotation이 새로 생긴 tool은 항상 거절됐습니다(issue #3483). spec의 Client Behavior는 이때 re-list 후 retry를 SHOULD로 정하고 있고, TypeScript SDK는 이미 그렇게 합니다.

**전 → 후** (예: docs 튜토리얼의 `check_stock`, `region="eu"`. `tests/docs_src/test_header_parameters.py`에 있는 실제 순서입니다)
```
전: call_tool → tools/call (헤더 없음) → 400 -32020 → MCPError 올라감
후: call_tool → tools/call (헤더 없음) → 400 -32020 → tools/list → tools/call (Mcp-Param-Region: eu) → "Dune: 3 copies in eu."
```

**바뀌지 않은 것**
`ClientSession.call_tool`은 그대로 한 번만 보냅니다. 복구는 고수준 `Client`에만 있습니다. 공개 API, 시그니처, 새 이름도 없습니다.

**주의할 점**
복구 한 번에 걸리는 시간은 read timeout의 최대 **3배**입니다. 거절된 호출, re-list 전체, 재전송이 각각 timeout을 따로 받기 때문입니다. timeout을 둘 다 설정하지 않았으면 re-list에는 시간 제한이 없고, 100페이지 상한만 적용됩니다.

## 자세히

**동작 순서** (`client.py:824-837`)
1. `send()`는 예전 `retry`의 이름만 바꾼 것으로, `session.call_tool`을 한 번 부릅니다. 새 `retry()`가 이것을 감쌉니다.
2. 에러가 `MCPError`이고 code가 `HEADER_MISMATCH`이며 `protocol_version ∈ MODERN_PROTOCOL_VERSIONS`일 때만 복구에 들어갑니다. 아니면 그대로 raise합니다.
3. `anyio.fail_after(호출 timeout 또는 클라이언트 기본값)` 안에서 `_relist_tool(name)`을 부릅니다. 이 함수는 `list_tools(cursor, cache_mode="refresh")`로 페이지를 넘기다가, tool이 보이거나 cursor가 끝나거나 100페이지에 닿으면 멈춥니다(`:973-980`).
4. re-list 중에 `MCPError`, `TimeoutError`, `ValidationError`가 나면 원래의 `-32020`을 `from relist_error`로 raise하고 다시 보내지 않습니다.
5. 성공하면 `send()`를 한 번 더 부릅니다. 이 결과는 try 밖이라서, 두 번째 거절은 그대로 올라갑니다.

**상황별 차이**

| 상황 | 전 | 후 |
|---|---|---|
| 목록 없이 tool 호출 (modern HTTP) | `-32020` raise | call → list → call, 성공 |
| 목록을 받은 뒤 스키마에 annotation 추가 | `-32020` raise | 복구되고 캐시된 목록도 바뀜 |
| re-list로도 못 고침 (예: 중간 장비가 헤더를 지움) | 요청 1회, raise | 요청 3회, raise |
| tool이 2페이지에 있음 | raise | 2페이지까지만 따라감 |
| cursor가 끝나지 않는 목록 | raise | list 100회, 재전송 1회, raise |
| re-list 실패 (에러, 잘못된 페이지, timeout) | raise | 원래 `-32020`을 raise, `__cause__`에 이유, 재전송 없음 |
| legacy 연결 | raise | 같음 |
| 처음부터 목록을 받아 둔 클라이언트 | 성공 | 같음 |
| tool 핸들러가 `-32020`을 직접 던짐 (modern) | 1회 실행 | **2회 실행** (본문에 명시) |

**테스트 범위**
- 확인한 것: 위 표의 modern 경우 9개와 legacy 1개입니다. 모두 SDK 클라이언트와 SDK 서버를 in-process HTTP로 잇고 wire 순서를 snapshot으로 확인합니다. 그 밖에 docs 튜토리얼 1개가 있습니다. timeout 두 개는 trio `MockClock`에서 돕니다.
- 하지 않은 것:
  - HTTP가 아닌 modern 연결
  - 동시 호출
  - input-required 2라운드 이후의 mismatch
  - re-list 중 트랜스포트 예외(`MCPError`가 아닌 것)
  - 핸들러가 직접 던진 `-32020`이 두 번 실행되는 경우
  - conformance suite. 아직 이 시나리오가 없다고 본문에 적혀 있습니다.

## 아주 자세히

**파일별 변경**

| 파일 | 왜 |
|---|---|
| `src/mcp/client/client.py` | 복구 로직 본체. `send`/`retry` 분리, `_relist_tool`, `_RELIST_PAGE_CAP = 100`, docstring의 timeout 설명 |
| `tests/interaction/transports/test_hosting_http_modern.py` | "한 번 보내고 raise"를 고정하던 테스트를 복구 테스트 10개로 교체 |
| `tests/interaction/_requirements.py` | requirement `client-transport:http:header-mismatch-recovery` 추가 (`transports=("streamable-http",)`) |
| `tests/docs_src/test_header_parameters.py` | 새 docs 문장을 튜토리얼 서버로 검증 |
| `docs/advanced/header-parameters.md` | "목록을 받지 않았으면 거절된 뒤 한 번 다시 보낸다"는 한 줄 추가 |
| `docs/migration.md` | SEP-2243 섹션(8줄) 삭제. v1→v2 이전 주제가 아니라는 이유 |
| `docs/whats-new.md` | 삭제된 섹션으로 가던 링크 제거 |

**대안과 트레이드오프**
- 버린 방법 1: 헤더 맵을 미리 채우는 공개 API. 새 공개 API이고, 배포된 spec에는 re-list와 retry만 남아 있습니다(spec #3071).
- 버린 방법 2: 목록 없이 호출할 때 경고 띄우기.
- 고른 방법: timeout을 페이지마다가 아니라 re-list 전체에 한 번 겁니다.
- 단점: 추가 요청이 생기고, 지연이 최대 3배가 되고, 핸들러가 직접 `-32020`을 던지면 tool이 두 번 실행됩니다.
- 함께 볼 PR: #3583이 같은 `client.py` 코드를 옮기므로, 나중에 머지되는 쪽은 rebase가 필요합니다.

**리뷰 포인트**

| 위치 | 질문 |
|---|---|
| `src/mcp/client/client.py:828` | 조건이 protocol version만 봅니다. requirement와 legacy 테스트는 "Mcp-Param을 검증하지 않는 서버에서 온 `-32020`은 핸들러가 던진 것이니 다시 보내면 두 번 실행된다"는 논리를 씁니다. 같은 논리가 HTTP가 아닌 modern 연결에도 맞는데, 여기서 트랜스포트를 막아야 하지 않나? |
| `src/mcp/client/client.py:839` | `retry`가 `_drive_input_required`의 라운드 콜백으로도 넘어갑니다. 라운드마다 re-list와 재전송이 일어날 수 있는데 의도한 것인가? 본문의 "한 번만"과 맞나? |
| `src/mcp/client/client.py:835` | 잡는 예외가 세 종류뿐입니다. re-list 중 연결이 끊기는 등 다른 예외가 나면 `-32020`이 아닌 예외가 caller에게 갑니다. "`call_tool`은 tools/call이 돌려준 것을 raise한다"는 원칙과 맞나? |
| `src/mcp/client/client.py:973-980` | 목록에 없는 tool 여러 개를 동시에 호출하면 re-list가 그 수만큼 병렬로 돕니다(`cache_mode="refresh"`). 서버도 tools/call마다 자기 `tools/list`를 내부에서 돌립니다(삭제된 migration 문서). 부하를 받아들일 만한가? |
| `src/mcp/client/client.py:980` | 100페이지에 닿거나 목록이 끝났는데 tool이 없어도 재전송합니다. 실패할 게 뻔한 요청을 굳이 보낼 필요가 있나? |
| `tests/interaction/transports/test_hosting_http_modern.py:60` | autouse fixture가 모듈 전체를 공유 이벤트 루프에서 빼냅니다. 기존 테스트들의 실행 시간이나 격리에 영향이 없나? |
| `docs/migration.md` (예전 2868-2875줄) | 삭제된 내용에 서버 쪽 동작(검증을 건너뛰는 조건, 엄격한 base64 처리, 공개 `mcp.shared.inbound` codec)이 들어 있었습니다. 다른 페이지에 남아 있나? 이번 diff에는 옮겨진 흔적이 없습니다. 번역 페이지는 삭제된 anchor로 가는 링크를 아직 가지고 있습니다(본문에서도 인정함). |

**본문과 diff가 다른 곳**
- 본문은 "2026-07-28 connection"이라고 씁니다. 코드는 `MODERN_PROTOCOL_VERSIONS` 집합을 보고, 트랜스포트 조건은 없습니다.
- 본문은 "same call is resent once"라고 씁니다. 코드에서는 input-required 라운드마다 한 번씩입니다.

---

`materials/pr-3627/PR.md`와 `changes.diff`를 전부 읽었습니다. 읽지 못한 것은 `client.py` 전체(diff 헝크만 봄), `_drive_input_required`와 헤더를 만드는 session 코드, 캐시 구현, spec 링크, issue #3483, PR #3583입니다. 위에서 `(추정)`이라고 쓴 곳과 리뷰 포인트 1·2번은 이 코드들을 직접 열어 확인해야 합니다.