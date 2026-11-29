PR #3627을 머지하면 `Client.call_tool`의 동작이 바뀝니다. 2026-07-28 Streamable HTTP 연결에서 서버가 `-32020`(HeaderMismatch) 거절을 보내면, 이제 바로 raise하지 않고 `tools/list`로 툴 목록을 다시 받은 뒤 같은 호출을 한 번 더 보냅니다.

## 구조적으로 바뀐 것

실제 코드는 `src/mcp/client/client.py` 한 파일만 바뀌었습니다(+39/-3). 나머지는 테스트와 문서입니다. 아래 줄 번호는 diff 헝크 헤더로 계산한 머지 후 파일 기준입니다.

- **송신 함수가 두 겹이 됐습니다.** `call_tool` 안의 기존 내부 함수 `retry`는 이름만 `send`로 바뀌었고, 여전히 `session.call_tool`을 한 번 부릅니다. 그 바깥을 새 `retry`가 감싸서 "`-32020`을 잡고, 목록을 다시 받고, 다시 보내는" 일을 합니다(`client.py:824-837`).
- **새 `retry`는 input-required 루프에도 들어갑니다.** `_drive_input_required(await retry(...), retry)`(`client.py:839`)에 그대로 넘겨지므로 후속 라운드도 같은 복구를 탑니다. 따라서 "한 번 재전송"은 `call_tool` 전체에 한 번이 아니라 라운드마다 한 번일 수 있습니다. (추정: `_drive_input_required` 본문은 diff에 없습니다. docstring의 "each underlying `tools/call` round"를 보고 판단했습니다.)
- **`_relist_tool`이 새로 생겼습니다**(`client.py:973-980`, 비공개). 공개 `list_tools(cursor=..., cache_mode="refresh")`를 그대로 재사용해서 커서를 따라가다가, 그 툴이 나온 페이지나 마지막 페이지에서 멈춥니다. 페이지 상한은 새 상수 `_RELIST_PAGE_CAP = 100`입니다(`client.py:84`).
- **헤더를 다시 계산하는 새 코드는 없습니다.** 다시 받은 목록이 캐시를 덮어쓰면, 재전송 때 `ClientSession.call_tool`이 원래 하던 대로 캐시된 스키마로 `Mcp-Param-*` 헤더를 만듭니다. 복구는 결국 캐시를 갱신하는 효과로 동작합니다.
- **복구는 `Client` 층에만 있습니다.** `ClientSession.call_tool`은 지금도 한 번만 보냅니다.

```
전:  Client.call_tool ─retry─▶ ClientSession.call_tool ─tools/call─▶ 서버
                                        ◀── -32020 ── 그대로 raise

후:  Client.call_tool ─retry─┬─▶ send ─▶ ClientSession.call_tool ─tools/call─▶ 서버
                             │      ◀── -32020 (2026-07-28 연결일 때만)
                             ├─▶ _relist_tool ─tools/list × N (캐시 갱신)─▶ 서버
                             └─▶ send 한 번 더 (갱신된 캐시로 Mcp-Param-* 붙음)
```

## 리스크

| # | 리스크 | 근거 |
|---|---|---|
| 1 | **툴이 두 번 실행될 수 있습니다.** 재시도 여부를 `code == HEADER_MISMATCH`와 프로토콜 버전만으로 판단하므로, 툴 핸들러가 직접 `-32020`을 던져도 재전송됩니다. PR 본문도 이 점을 인정합니다. | `client.py:828`, PR.md:47 |
| 2 | **전송 종류는 확인하지 않습니다.** 2026-07-28 프로토콜이지만 HTTP가 아닌 연결에서도 `-32020`이면 복구를 탑니다. 그런 연결에는 헤더 검증이 없으므로 이때의 `-32020`은 핸들러에서만 올 수 있고, 결국 1번이 그대로 일어납니다. 반면 requirement는 `transports=("streamable-http",)`로 한정돼 있습니다. (추정: HTTP가 아닌 2026-07-28 전송이 실제로 있는지는 확인하지 못했습니다.) | `client.py:828`, `_requirements.py` |
| 3 | **재목록 중 예외는 세 가지만 `-32020`으로 감쌉니다**(MCPError, TimeoutError, ValidationError). 연결 끊김 같은 다른 예외는 그대로 올라가므로, `except MCPError`로 받던 호출자는 원래의 `-32020` 대신 전송 예외를 보게 됩니다. (추정: `list_tools`가 어떤 예외를 내는지는 diff에 없습니다.) | `client.py:835` |
| 4 | **지연이 늘어납니다.** 거절된 호출, 재목록 전체, 재전송에 타임아웃이 따로 걸리므로 최대 3배가 걸릴 수 있습니다. 호출별 타임아웃과 클라이언트 기본값이 둘 다 None이면 재목록에는 시간 상한이 없고 100페이지 상한만 남습니다. input-required 라운드마다 복구하면 더 늘어납니다(추정). | PR.md:42-43, `client.py:831-833` |
| 5 | **요청 수가 늘어납니다.** 목록을 미리 받지 않는 클라이언트는 복구할 때마다 툴이 있는 페이지까지 목록을 다시 받습니다. 서버도 검증하려고 내부에서 자기 `tools/list` 핸들러를 돌립니다(삭제된 migration 문단에 적혀 있던 내용). 그래서 호출 한 번에 서버의 목록 핸들러가 여러 번 불립니다. | PR.md:38-41, `migration.md`에서 지워진 부분 |
| 6 | **소용없는 재전송이 있습니다.** 100페이지를 다 돌고도 툴을 찾지 못해도 재전송은 한 번 합니다. | `client.py:976-980`, PR.md:41 |
| 7 | **캐시가 부수적으로 바뀝니다.** 재목록이 `list_tools` 캐시를 덮어씁니다. 2페이지에서 멈췄을 때 캐시가 어떤 상태가 되는지(페이지별 캐시인지 등)는 diff만으로는 알 수 없습니다. | `client.py:977` |
| 8 | **문서 내용이 빠집니다.** 삭제된 migration 섹션에는 서버 쪽 규칙이 있었습니다. 검증을 건너뛰는 조건, 공개 함수 `mcp.shared.inbound.decode_header_value`와 `validate_mcp_param_headers`, base64 strict 디코딩입니다. 이 내용을 다른 곳으로 옮겼는지는 diff에 없습니다. 번역본 What's new 페이지는 없어진 앵커를 계속 가리킵니다. | `migration.md` 삭제분, PR.md:57 |
| 9 | **머지 충돌이 예상됩니다.** #3583이 같은 코드를 옮기므로 나중에 머지되는 쪽이 rebase해야 합니다. | PR.md:64 |

## 왜 바꿨나

`x-mcp-header` 인자가 있는 툴은 목록을 받아 둔 클라이언트만 헤더를 붙일 수 있습니다. 그래서 목록을 받지 않고 부르면 매번 400과 `-32020`으로 실패했습니다. 목록을 받은 뒤에 스키마에 annotation이 추가된 경우도 마찬가지로 실패했습니다(#3483). 스펙의 Client Behavior 절은 이 거절을 받으면 다시 목록을 받고 재시도하라고 SHOULD로 정해 두었고, TypeScript SDK는 이미 그렇게 합니다.

## 전 → 후

예: 목록을 받지 않은 상태에서 `call_tool("check_stock", …region="eu")`를 부르는 경우. 문서 튜토리얼 테스트(`test_header_parameters.py`의 새 테스트)에서 단언하는 요청 순서입니다.

- 전: `tools/call`(헤더 없음) → 400 `-32020` → **raise**
- 후: `tools/call`(헤더 없음) → 400 → **`tools/list` 200 → `tools/call` + `Mcp-Param-Region: eu` 200 → 결과 반환**

## 바뀌지 않은 것

- `call_tool` 시그니처는 그대로이고, 공개 이름도 새로 생기지 않았습니다.
- `ClientSession.call_tool`을 직접 쓰는 코드는 복구를 받지 못합니다.
- 이전 프로토콜(legacy) 연결과 `-32020`이 아닌 에러는 예전처럼 그대로 raise됩니다.

## 주의할 점

부작용이 있는(비멱등) 툴이 직접 `-32020`을 던지면 두 번 실행됩니다(리스크 1, 2).

## 동작 순서

1. `send`가 `session.call_tool`을 부릅니다.
2. `MCPError`이면서 code가 `-32020`이고 연결이 2026-07-28인지 봅니다. 아니면 그대로 raise합니다.
3. 타임아웃을 정합니다. 호출별 `read_timeout_seconds`가 있으면 그것을, 없으면 클라이언트 기본값을 씁니다. 이 타임아웃 하나가 `fail_after` 안에서 `_relist_tool` 전체를 감쌉니다.
4. 재목록이 위의 세 예외 중 하나로 실패하면 원래 `-32020`을 raise하고 그 예외를 `__cause__`로 남깁니다. 재전송은 하지 않습니다.
5. `send`를 한 번 더 부릅니다. 여기서 난 에러는 그대로 raise합니다.

## 상황별 차이

| 상황 (2026-07-28 HTTP) | 전 | 후 |
|---|---|---|
| 목록을 받지 않은 툴 | `-32020` raise | 재목록 + 재전송 후 성공 |
| 목록을 받은 뒤 스키마에 annotation 추가 | `-32020` raise | 성공, 캐시도 새 스키마로 바뀜 |
| 중간 장비가 헤더를 제거 | raise | 요청 3개 뒤 `-32020` raise |
| 툴이 2페이지에 있음 | raise | 커서를 따라 `tools/list` 2번 후 성공 |
| 커서가 끝나지 않음 | raise | `tools/list` 100번 + 재전송 1번 후 raise |
| 재목록 거절 · 깨진 페이지 · 타임아웃 | raise | 원래 `-32020` raise(`__cause__`에 원인), 재전송 없음 |
| legacy 연결 | raise | 같음 |
| `-32020`이 아닌 에러 | raise | 같음 |

## 테스트 범위

- **확인한 것:** 위 표의 2026-07-28 경우 9개와 legacy 1개(`test_hosting_http_modern.py`), 문서 튜토리얼 서버 테스트 1개입니다. 모두 실제로 오간 요청 순서를 단언합니다. 타임아웃 테스트 2개는 trio `MockClock`으로 돌리기 때문에 같은 모듈에 autouse 픽스처 `_module_runner_lease` 오버라이드가 추가됐습니다.
- **테스트하지 않은 것**(diff에서 찾지 못한 것, 리뷰에서 물어볼 만합니다):
  - 2026-07-28 연결에서 핸들러가 직접 `-32020`을 던질 때(legacy 연결만 테스트됨)
  - input-required 라운드 도중의 복구
  - 재목록 중 `MCPError`가 아닌 예외
  - 복구 도중 취소(PR 본문에 주장만 있음)
  - 여러 페이지를 다시 받은 뒤의 캐시 상태
  - HTTP가 아닌 2026-07-28 전송
  - 이 SHOULD에 해당하는 conformance 시나리오도 아직 없습니다(PR.md:84).

---
제가 읽은 자료는 `PR.md`와 `changes.diff` 전체입니다. `client.py`의 나머지 부분(`_drive_input_required`, `list_tools` 캐시, `ClientSession.call_tool`), 스펙 원문, #3483, #3583은 읽지 못했습니다. 그래서 그 부분에 기대는 주장에는 (추정)을 붙였습니다.