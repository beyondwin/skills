# PR #3627 구조 분석: HeaderMismatch(-32020) 후 re-list → 1회 재전송

**전제:** `materials/pr-3627/`에는 `PR.md`와 `changes.diff`만 있고 python-sdk 원본 소스는 없습니다. 그래서 `ClientSession.call_tool`, `_drive_input_required`, `Client.list_tools`의 캐시 구현은 직접 보지 못했습니다. 아래에서 이 부분에 대한 내용은 테스트와 PR 서술을 근거로 한 추정이라고 따로 표시했습니다.

## 결론

1. **변경 범위는 좁습니다.** 실제 로직은 `src/mcp/client/client.py`에 약 40줄 추가된 것이 전부입니다. 고수준 `Client.call_tool`에만 복구 로직이 들어갔고, 저수준 `ClientSession.call_tool`은 그대로입니다. 그래서 "1회 전송"과 "프로토콜 수준 복구"가 두 계층으로 나뉩니다.
2. **구조의 핵심은 기존 closure를 둘로 쪼갠 것입니다.** 기존 `retry`는 `send`(순수 1회 전송)로 이름이 바뀌었습니다. 새 `retry`는 이 `send`를 감싸면서 -32020 복구를 맡습니다. 새 `retry`는 첫 호출과 input-required 후속 라운드 모두에 쓰입니다(`changes.diff:105-129`).
3. **리스크는 대부분 "같은 요청을 다시 보낸다"는 데서 나옵니다.**
   - 복구 여부를 transport가 아니라 protocol version으로만 판단합니다.
   - 복구가 input-required 라운드마다 다시 일어날 수 있습니다.
   - 위 두 가지 때문에 이중 실행과 지연 상한이 PR 설명보다 넓어질 여지가 있습니다. 둘 다 제 판단이며, 리뷰에서 확인할 질문으로 가져갈 만합니다.

## 배경: 왜 실패했나

PR 설명과 diff에서 확인한 내용입니다.

- 2026-07-28 Streamable HTTP에서는 tool의 input schema 속성에 `x-mcp-header` 어노테이션이 있으면, 클라이언트가 그 인자 값을 `Mcp-Param-<Name>` HTTP 헤더에도 복사해 보냅니다. 서버는 헤더와 body가 일치하는지 dispatch 전에 검사하고, 어긋나면 HTTP 400과 JSON-RPC `-32020`(`HeaderMismatch`)을 돌려줍니다. 삭제된 migration 문서에 이 규칙이 설명돼 있었습니다(`changes.diff:23`).
- 클라이언트는 헤더 매핑을 **캐시된 tool schema**에서 만듭니다(`_requirements.py` note, `changes.diff:190`). 따라서 tool을 한 번도 list하지 않았거나 캐시된 schema가 오래됐으면 헤더가 빠지고, 호출이 거부됩니다.
- spec은 이 경우 클라이언트가 `tools/list` 후 재시도하라고 SHOULD로 권고합니다. SDK는 이를 구현하지 않고 있었습니다(`PR.md:15-17`).

## 구조적으로 바뀌는 것

### 1. 계층 배치: 복구는 `Client`에만 있습니다

- `ClientSession.call_tool`은 변경되지 않았습니다. 이 사실은 요구사항 note에 명시돼 있습니다(`changes.diff:201`, `PR.md:50`).
- 설계 의도에 대한 제 추정: session은 "보내면 끝"인 primitive로 남깁니다. 정책(재시도, 타임아웃 합산, 캐시 갱신)은 response cache와 input-required driver를 이미 가진 `Client`에 둡니다. `Client`가 정책 계층이라는 기존 구분과 일관됩니다.
- 결과적으로 `ClientSession`을 직접 쓰는 사용자는 여전히 직접 복구해야 합니다.

### 2. `call_tool` 내부 구조 (`changes.diff:105-129`)

```
before:  retry(r, s) = session.call_tool(...)
         _drive_input_required(await retry(...), retry)

after:   send(r, s)  = session.call_tool(...)          # 순수 1회
         retry(r, s) = send → (-32020 && modern) ? relist → send : raise
         _drive_input_required(await retry(...), retry)
```

- 복구 조건은 두 가지입니다: `mismatch.code == HEADER_MISMATCH`이고 `self.protocol_version in MODERN_PROTOCOL_VERSIONS`(`:118`).
- 재전송은 구조적으로 딱 1회입니다. 두 번째 `send`는 `try` 밖에 있어서 다시 -32020이 나면 그대로 raise됩니다(`:127`).
- `_drive_input_required`에 넘기는 callback도 새 `retry`입니다. 그래서 input-required 후속 라운드에서도 복구가 동작합니다. input-required는 서버가 `InputRequiredResult`로 추가 입력을 요구하면 같은 tool call을 응답과 `request_state`를 붙여 다시 보내는 다중 라운드 흐름입니다.

### 3. `_relist_tool`: cursor walk와 캐시 갱신 (`changes.diff:136-143`)

- `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 순회하다가, 대상 tool이 나오거나 cursor가 끝나면 멈춥니다. 상한은 `_RELIST_PAGE_CAP = 100`입니다(`:76`).
- `cache_mode="refresh"`가 중요한 이유: `Client`에는 SEP-2549 TTL 기반 response cache가 있습니다. refresh 없이 호출하면 TTL 안에서는 낡은 listing이 캐시에서 그대로 나오고, 복구가 무의미해집니다. 테스트 2는 `ttl_ms=60_000`으로 이 경우를 확인합니다(`:303`).
- 구조적 의존성(추정): 재전송에 헤더가 붙으려면 `Client.list_tools` → `session.list_tools` 경로가 **session의 헤더 매핑용 schema 캐시**도 갱신해야 합니다. 이 코드는 diff 밖이라 보지 못했지만, 테스트 1·2·4의 wire 결과를 보면 그렇게 동작합니다. 즉 이 PR은 "Client response cache"와 "session schema 캐시"라는 두 캐시가 같이 갱신된다는 기존 동작에 기대고 있습니다.

### 4. 에러와 타임아웃 모델 (`changes.diff:121-126`)

- re-list 전체를 `anyio.fail_after(timeout)` 하나로 감쌉니다. `timeout`은 per-call `read_timeout_seconds`를 쓰고, 없으면 client 기본값을 씁니다. 둘 다 `None`이면 상한이 없습니다.
- `MCPError`, `TimeoutError`, `ValidationError` 세 가지는 `raise mismatch from relist_error`로 바꿔 던집니다. 호출자는 계속 -32020을 보고, 실제 원인은 `__cause__`에 들어 있습니다. "`call_tool`은 tools/call이 돌려준 에러를 raise한다"는 계약을 지키려는 설계입니다(`:467`).
- 취소는 잡지 않습니다. trio/asyncio 모두 cancel 예외는 `BaseException` 계열이라 `except` 목록에 걸리지 않습니다. PR은 "취소는 여전히 취소된다"고 말합니다(`PR.md:45`).

### 5. 문서와 테스트

- `docs/migration.md`의 SEP-2243 섹션 전체가 삭제됐고, `whats-new.md`의 해당 링크도 빠졌습니다(`changes.diff:21-27, 40-41`).
- 테스트는 `test_hosting_http_modern.py`에 10개, docs 테스트 1개가 추가됐습니다. 모두 wire 상의 요청 순서를 snapshot으로 단언합니다.
- 기존 "1회 요청 후 raise" 테스트는 새 동작 테스트로 교체됐습니다(`:247-286`).

## 리스크

중요도 순으로 정리했습니다. "PR 인정"은 PR 본문에 명시된 것이고, "판단"은 제가 diff를 보고 추론한 것입니다.

| # | 리스크 | 근거 | 성격 |
|---|---|---|---|
| 1 | **복구 판단이 transport와 무관합니다.** modern protocol의 stdio 같은 비-HTTP transport에서는 서버가 헤더를 검증하지 않고 클라이언트도 헤더를 보내지 않습니다(`changes.diff:23`). 그래서 이 경우의 -32020은 tool handler가 직접 던진 것일 가능성이 큽니다. 그런데도 re-list 후 **똑같은 요청**을 재전송하므로 handler가 두 번 실행됩니다. legacy 테스트 docstring의 논리("legacy 서버는 검증하지 않으니 -32020은 handler에서 온 것이고, 재전송하면 두 번 실행된다", `:661-662`)가 modern stdio에도 똑같이 적용되는데, 그 경우는 막지 않습니다. | `:118` | 판단 |
| 2 | **input-required 라운드마다 복구가 다시 일어날 수 있습니다.** 새 `retry`가 driver callback으로 넘어가므로(`:129`) 라운드마다 re-list와 재전송이 가능합니다. PR이 말하는 "최대 timeout×3"(`PR.md:42`)은 라운드 하나 기준이고, 전체 상한은 라운드 수만큼 곱해집니다. 같은 `request_state`를 다시 보내도 되는지(서버가 이를 일회용으로 다루는지)도 확인이 필요합니다. 다만 -32020은 dispatch 전 거부라서 문제없을 가능성이 높습니다. 이를 다루는 테스트는 없습니다. | `:114-129` | 판단 |
| 3 | **이중 실행 가능성이 남아 있습니다.** modern 연결에서도 handler가 -32020을 직접 던지면 두 번 실행됩니다. dispatch 후에 -32020을 만들어내는 gateway나 중간자가 있어도 마찬가지입니다. | `PR.md:47` | PR 인정 |
| 4 | **잡지 않는 예외에서는 계약이 깨집니다.** re-list 중 transport 오류(연결 끊김 등)가 나면 -32020 대신 그 예외가 그대로 나갑니다. mismatch는 `__context__`에만 남습니다. "re-list가 실패하면 원래 -32020"이라는 서술은 세 가지 예외에만 해당합니다. 다른 요청에서도 transport 오류는 원래 그대로 나가므로 심각하지는 않지만, `except MCPError`만 쓰는 호출자에게는 새로운 실패 경로입니다. | `:125` | 판단 |
| 5 | **페이지 단위 refresh와 캐시 일관성.** walk는 대상 tool이 있는 페이지에서 멈추므로 그 뒤 페이지 캐시는 낡은 상태로 남습니다. session의 schema 캐시가 페이지별로 병합되는지 덮어써지는지는 diff로는 알 수 없습니다. 덮어쓴다면 page 2를 refresh할 때 page 1 tool들의 헤더 매핑이 사라질 수 있습니다. 테스트 4(`:374-417`)는 대상 tool의 헤더만 확인합니다. | diff 밖 | 확인 필요 |
| 6 | **불필요한 재전송.** 100페이지 cap에 걸리거나, listing에 tool이 끝내 없어도 재전송을 한 번 합니다. 서버는 tool이 listing에 없으면 검증을 건너뛰므로(`:25`), 이 재전송이 그냥 통과할 수도 있습니다. 의도인지 물어볼 만합니다. | `:139-143`, `PR.md:41` | 판단 |
| 7 | **문서 정보 손실.** 삭제된 migration 섹션에는 서버 측 규칙이 담겨 있었습니다: 검증을 건너뛰는 조건, 검증 때마다 내부적으로 `tools/list`가 실행되어 미들웨어가 호출을 더 받는다는 점, base64 strict decoding, 공개 API `mcp.shared.inbound.decode_header_value`/`validate_mcp_param_headers`. 이 내용이 다른 페이지에 있는지는 diff로 확인할 수 없습니다. 번역본의 깨진 앵커는 PR이 인정했습니다(`PR.md:57`). | `:21-27` | 확인 필요 |
| 8 | **테스트 인프라.** autouse fixture `_module_runner_lease`를 override해서 **모듈 전체**가 공유 event loop에서 빠집니다(`:229-231`). 새 테스트뿐 아니라 기존 테스트 전체의 실행 방식이 바뀝니다. module 수준에서 `trio.testing`을 import하므로 trio가 테스트 의존성에 있어야 합니다. | `:214-215, 229` | 판단 |
| 9 | **#3583과 충돌.** 같은 `client.py` 코드를 옮기는 PR이라, 나중에 merge되는 쪽은 rebase해야 합니다. | `PR.md:64` | PR 인정 |

## 리뷰 때 물어볼 것

- 복구 조건에 "HTTP transport일 때만"을 넣지 않은 이유가 있나요? 리스크 1에 해당합니다.
- input-required 후속 라운드에서도 복구하는 것이 의도인가요? 그렇다면 같은 `request_state`를 재전송해도 안전한지, 전체 지연 상한을 어떻게 문서화할지 묻겠습니다.
- `session.list_tools`가 schema 캐시를 페이지별로 merge하나요, replace하나요? 직접 보려면 `src/mcp/client/session.py`에서 헤더 매핑을 만드는 부분을 확인하면 됩니다.
- 삭제된 migration 섹션의 서버 측 규칙은 이제 어느 문서에 있나요?

원본 python-sdk 체크아웃이나 merge commit `9afccae`를 받을 수 있으면, 위의 "diff 밖·확인 필요" 항목(5, 7과 위 질문들)을 직접 코드로 확인해 드리겠습니다.