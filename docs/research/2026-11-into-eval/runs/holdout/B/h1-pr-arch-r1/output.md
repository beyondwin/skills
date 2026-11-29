# PR #3627 구조와 리스크 정리

**한 줄 요약:** 2026-07-28 프로토콜 연결에서 `Client.call_tool`이 서버로부터 `-32020`(HeaderMismatch)을 받으면, 이제 바로 에러를 던지지 않고 `tools/list`로 툴 목록을 다시 받은 뒤 같은 호출을 한 번 더 보냅니다.

**물어보신 것 (구조와 리스크)**
- **구조:** 실제 코드 변경은 `src/mcp/client/client.py` 한 파일, 약 40줄입니다. 원래 `retry`였던 함수 이름을 `send`로 바꿨고, 복구 로직을 넣은 새 `retry`가 그것을 감쌉니다. 목록 재조회용 private 메서드 `_relist_tool`도 추가됐습니다. 나머지는 테스트와 문서입니다. public API는 바뀌지 않았습니다.
- **큰 리스크 세 가지:**
  1. "한 번만 재시도"는 `call_tool` 한 번이 아니라 라운드마다 적용됩니다.
  2. 연결 방식(transport)은 확인하지 않고 프로토콜 버전만 봅니다.
  3. 목록 재조회 중 나는 일부 예외는 `-32020`으로 감싸지지 않습니다.

  자세한 내용은 아래 "주의할 점"과 "리뷰 포인트"에 있습니다.

---

## 왜 바꿨나
툴 목록을 먼저 받지 않은 클라이언트는 `Mcp-Param-*` 헤더를 보낼 수 없습니다. 그러면 서버는 그 호출을 `-32020`으로 거절하고, 클라이언트는 그 에러를 그대로 던지고 끝났습니다. 툴 스키마에 `x-mcp-header`가 나중에 추가된 경우에도 같은 일이 생겼습니다. 스펙(Client Behavior)은 이때 클라이언트가 "re-list 후 재시도"를 SHOULD로 권하고 있고, TypeScript SDK는 이미 이렇게 동작합니다. 관련 이슈는 #3483입니다.

## 전 → 후 (툴 목록을 받은 적 없는 상태에서 `call_tool("run", {"region": "us-west1"})`을 부를 때)
```
전: tools/call (헤더 없음) → 400 / -32020 → MCPError raise
후: tools/call (헤더 없음) → 400 / -32020 → tools/list → tools/call (mcp-param-region: us-west1) → 성공
```

## 바뀌지 않은 것
- **`ClientSession.call_tool`:** 지금도 한 번만 보내고 복구는 하지 않습니다. 복구는 상위의 `Client` 계층에만 들어갔습니다.
- **legacy(2026 이전) 연결:** `-32020`을 받으면 예전처럼 바로 던집니다.

## 주의할 점
`call_tool` 안의 `except MCPError`가 보는 에러는 여전히 `-32020`입니다. 하지만 목록 재조회가 실패한 경우에는 진짜 원인이 `__cause__`에 들어 있습니다. 또 지연 시간은 최대 3배까지 늘 수 있습니다. 타임아웃이 첫 호출, 재조회 전체, 재전송에 각각 따로 걸리기 때문입니다.

---

## 동작 순서 (`client.py`의 새 `retry`, 824–837행)
1. `send(r, s)`로 `session.call_tool`을 보냅니다.
2. `MCPError`가 나면 계속 진행할지 봅니다. 코드가 `HEADER_MISMATCH`가 아니거나 `protocol_version`이 MODERN이 아니면 에러를 그대로 다시 던집니다(828행).
3. `anyio.fail_after(timeout)` 안에서 `_relist_tool(name)`을 실행합니다. timeout은 호출할 때 준 값을 쓰고, 없으면 클라이언트의 기본값을 씁니다(831–834행).
   - `_relist_tool`은 `list_tools(cursor, cache_mode="refresh")`를 페이지마다 부릅니다. 해당 툴이 나오거나, cursor가 없거나, 100페이지에 닿으면 멈춥니다(973–980행).
4. 재조회 중 `MCPError`, `TimeoutError`, `ValidationError`가 나면 원래의 `-32020`을 그 에러를 원인으로 붙여 던집니다(`raise mismatch from relist_error`). 이 경우 재전송은 하지 않습니다(835–836행).
5. 재조회가 성공하면 `send(r, s)`를 한 번 더 보냅니다. 여기서 또 `-32020`이 나면 그대로 던집니다(837행).

## 상황별 차이
| 상황 | 전 | 후 |
|---|---|---|
| 목록을 받은 적 없는 툴 호출 | `-32020` raise | list 후 재전송, 성공 |
| 목록을 받은 뒤 스키마에 헤더 annotation이 생김 | `-32020` raise | list 후 재전송, 성공. 캐시도 새 스키마로 교체 |
| 중간 프록시가 헤더를 지움 (재조회로 해결 안 됨) | `-32020` raise | list + 재전송 한 번 뒤 `-32020` raise |
| cursor가 끝나지 않는 목록 | `-32020` raise | list 100번 + 재전송 한 번 뒤 raise |
| 재조회가 거절됨, 형식이 깨짐, 타임아웃 | `-32020` raise | `-32020` raise (`__cause__`에 원인), 재전송 없음 |
| legacy 연결 | raise | 같음 |
| `-32020`이 아닌 에러 | raise | 같음 |

## 테스트 범위
- **확인한 것:** 위 표의 상황들입니다. 2026 연결 9개와 legacy 1개 테스트가 실제로 오가는 요청 순서를 snapshot으로 검증합니다. 문서 튜토리얼 서버로 400 → 200 → 200 흐름도 확인합니다. 타임아웃 두 건은 trio `MockClock`으로 가상 시간에서 돌립니다.
- **테스트가 없는 것 (diff 기준):**
  - input-required가 여러 라운드인 호출에서 `-32020`이 나는 경우
  - 2026 프로토콜이지만 HTTP가 아닌 연결(stdio 등)
  - 재조회 중 transport나 네트워크 예외가 나는 경우
  - `call_tool` 여러 개가 동시에 재조회하면서 캐시를 함께 갱신하는 경우
  - 공식 conformance suite에는 이 상황의 시나리오가 아직 없다고 PR 본문에 적혀 있습니다.

---

## 파일별 변경
| 파일 | 왜 건드렸나 |
|---|---|
| `src/mcp/client/client.py` | 복구 로직 추가: `send`/`retry`로 분리, `_relist_tool`, `_RELIST_PAGE_CAP = 100` |
| `tests/interaction/transports/test_hosting_http_modern.py` | "한 번 보내고 raise"를 고정하던 테스트를 복구 테스트 10개로 교체. 모듈 전체가 공유 event loop를 쓰지 않도록 하는 autouse fixture 추가(229–232행) |
| `tests/interaction/_requirements.py` | `client-transport:http:header-mismatch-recovery` 요구사항 등록 |
| `tests/docs_src/test_header_parameters.py` | 새 문서 문장을 검증하는 테스트 하나 |
| `docs/advanced/header-parameters.md` | "목록을 안 받았으면 거절되고, Client가 목록을 받은 뒤 한 번 다시 보낸다" 한 줄 추가 |
| `docs/migration.md` | `Mcp-Param-*` 검증 섹션 삭제 (v1→v2 마이그레이션 주제가 아니라는 이유) |
| `docs/whats-new.md` | 삭제된 섹션으로 가는 링크 제거 |

## 대안과 트레이드오프
- **버린 방법:** 헤더 맵을 미리 채워 두는 public API. 스펙 #3071에서 해당 내용이 빠졌고 새 public API가 필요해서 범위 밖으로 뺐습니다. 툴 목록 없이 호출할 때 경고를 띄우는 것도 넣지 않았습니다.
- **이 방법의 단점:**
  - 복구 한 번마다 목록 재조회 비용이 듭니다. 페이지가 하나뿐이면 매번 전체 목록을 받습니다.
  - 지연이 최대 3배까지 늘 수 있습니다.
  - 툴 핸들러가 직접 `-32020`을 던지면 그 툴이 두 번 실행됩니다.

## 리뷰 포인트
| 위치 | 던질 질문 |
|---|---|
| `client.py:839` | `retry`가 첫 호출과 `_drive_input_required`의 콜백 양쪽에 들어갑니다. 그래서 input-required 라운드마다 재조회와 재전송이 따로 일어날 수 있습니다. 문서의 "한 번만 재시도"가 라운드 단위라는 뜻이 맞나요? 테스트가 없습니다. |
| `client.py:828` | 프로토콜 버전만 보고 transport는 확인하지 않습니다. 2026 프로토콜의 stdio 연결에서는 서버가 헤더를 검증하지 않으므로, `-32020`은 툴 핸들러가 던진 것뿐입니다. legacy 테스트가 재시도하지 않는 근거로 든 "그러면 툴이 두 번 실행된다"는 이유가 여기에도 똑같이 해당하지 않나요? |
| `client.py:835` | 잡는 예외가 `MCPError`, `TimeoutError`, `ValidationError` 세 가지뿐입니다. 재조회 중 연결 끊김 같은 다른 예외는 `-32020`으로 감싸지지 않고 그대로 나갑니다. 의도한 건가요? (`session`이 transport 에러를 `MCPError`로 바꿔 주는지는 diff에서 확인할 수 없음) |
| `client.py:979` | 목록이 끝났는데(cursor None) 툴이 없거나 100페이지에 닿으면, 실패할 것이 거의 확실한 재전송을 그래도 한 번 보냅니다. 바로 raise하는 것보다 나은가요? |
| `client.py:977` | 페이지마다 `cache_mode="refresh"`를 씁니다. 캐시가 cursor별로 따로 저장되나요, 아니면 페이지가 서로를 덮어쓰나요? 동시 호출에서는 캐시가 어떻게 되나요? (추정 영역, diff 밖) |
| `docs/migration.md:2868–2875` (삭제된 줄) | 서버 쪽 검증을 건너뛰는 조건, `mcp.shared.inbound`의 public 함수 `decode_header_value`·`validate_mcp_param_headers`, base64 strict 규칙 설명이 다른 곳으로 옮겨지지 않고 삭제만 됐습니다. 다른 페이지에 이미 있나요? |
| `docs/whats-new.md` 번역본 | 다음 번역 실행 전까지 번역 페이지에는 삭제된 anchor로 가는 링크가 남습니다. strict 빌드에서 깨지지 않나요? |
| 머지 순서 | 같은 코드를 옮기는 #3583과 충돌합니다. 나중에 들어가는 쪽이 rebase해야 합니다. |

`client.py` 줄 번호는 diff hunk에서 계산한, 머지된 버전 기준 번호입니다.

---
읽은 자료: `materials/pr-3627/PR.md`, `changes.diff` 전체. 못 읽은 것: diff 바깥의 `client.py` 코드(`_drive_input_required`, 캐시 구현, `session.call_tool`), 링크된 스펙 문서와 이슈.