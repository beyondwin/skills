PR #3627 구조 정리와 리스크입니다. `materials/pr-3627/`에는 `PR.md`와 `changes.diff`만 있고 SDK 원본 소스가 없어서, diff 바깥 코드(`ClientSession.call_tool`의 헤더 생성, `Client.list_tools` 캐시, `_drive_input_required`)는 직접 확인하지 못했습니다. 그 부분은 맨 아래 "확인할 것"으로 따로 뺐습니다.

## 한 줄 요약
2026-07-28 연결에서 `Client.call_tool`이 `-32020`(HeaderMismatch)을 받으면, `tools/list`를 다시 받아온 뒤 같은 요청을 **한 번만** 다시 보냅니다. 실질적인 코드 변경은 `src/mcp/client/client.py`의 39줄이고, 나머지는 테스트와 문서입니다.

## 구조적으로 바뀌는 것

**1. `call_tool` 내부 클로저가 두 층으로 나뉨** (`changes.diff:105-127`)

```
이전:  retry(r, s) ──> session.call_tool(...)

이후:  retry(r, s) ──> send(r, s) ──> session.call_tool(...)
          │  MCPError(-32020) 이고 modern 버전일 때만
          ├─> fail_after(timeout): _relist_tool(name)
          │     실패(MCPError / TimeoutError / ValidationError)
          │       → raise 원래 mismatch from 실패 원인   (재전송 안 함)
          └─> send(r, s)  한 번 더. 또 실패하면 그대로 raise
```

- 바깥 이름이 그대로 `retry`라서, `_drive_input_required(..., retry)`에 넘기는 콜백도 자동으로 복구가 붙은 버전이 됩니다. 그래서 **복구는 call_tool 호출 단위가 아니라 input-required 라운드마다** 적용됩니다(아래 리스크 4).
- 공개 시그니처와 공개 이름은 바뀌지 않습니다. `ClientSession.call_tool`도 그대로라서, 복구는 상위 `Client`에만 있습니다.

**2. `_relist_tool` 추가** (`changes.diff:136-143`)
- `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 차례로 받고, 그 툴이 나오는 페이지에서 멈춥니다. 상한은 `_RELIST_PAGE_CAP = 100`입니다.
- 끝까지 툴을 못 찾아도(커서가 끝났거나 100페이지에 도달) 예외 없이 반환하므로 **재전송은 일어납니다**. 그 재전송은 헤더가 없어서 다시 거절됩니다.
- 이 re-list가 Client 응답 캐시를 덮어쓰는 것이 의도된 동작입니다. 테스트를 보면 세션이 헤더 맵을 다시 채우는 경로도 이 캐시 갱신에 의존합니다.

**3. 타임아웃이 세 구간에 따로 적용됨**
- 호출별 `read_timeout_seconds`, 없으면 클라이언트 기본값이 re-list 전체를 한 번에 제한합니다(페이지마다가 아님).
- 거절된 call, re-list, 재전송이 각각 그 시간을 쓰므로, 복구가 일어난 호출은 최대 3배까지 걸립니다.
- 둘 다 설정하지 않으면 `fail_after(None)`이라 시간 제한이 없고, 100페이지 상한만 남습니다.

**4. 문서**
- `migration.md`의 SEP-2243 섹션 전체를 삭제했습니다(`changes.diff:21-27`).
- `header-parameters.md`에는 한 줄만 추가했습니다.

**5. 테스트 인프라**
- `test_hosting_http_modern.py`에 모듈 전체에 적용되는 autouse fixture(`_module_runner_lease`)를 넣어 모듈 공유 이벤트 루프를 끕니다.
- trio `MockClock`을 쓰는 파라미터화 테스트 2개를 추가했습니다.

## 리스크 (중요도 순)

**1. modern 비-HTTP 전송에서 툴이 두 번 실행될 수 있음 — 가장 큰 리스크**
- 게이트 조건이 `protocol_version in MODERN_PROTOCOL_VERSIONS`뿐이고 **전송 종류(Streamable HTTP인지)는 보지 않습니다** (`changes.diff:118`).
- stdio나 in-memory 연결은 서버가 헤더를 검증하지 않으므로, 거기서 `-32020`이 나오면 툴 핸들러가 직접 던진 것일 수밖에 없습니다.
- 그런데도 re-list 후 재전송하기 때문에 **비멱등 툴이 두 번 실행됩니다.** legacy 테스트 docstring이 세운 논리("서버가 검증 안 하면 코드는 핸들러에서 온 것이고, 재전송하면 두 번 실행된다", `changes.diff:661-662`)가 modern 비-HTTP에도 그대로 들어맞는데, 코드는 legacy만 막고 있습니다.
- PR 본문은 이 동작을 인정하고 있지만, 이를 고정하는 테스트는 없습니다.
- 리뷰 질문: 전송이 HTTP일 때로 게이트를 좁힐 수 있는지, 또는 HTTP 400(검증 단계 거절)과 JSON-RPC 오류를 구분할 수 있는지.

**2. 실패할 때 나오는 예외 타입이 바뀔 수 있음**
- re-list 중 오류는 `MCPError`, `TimeoutError`, `ValidationError` 세 가지만 원래 `-32020`으로 감싸서 올립니다.
- 그 밖의 오류(연결 끊김, httpx 전송 오류, `ClosedResourceError` 등)는 **그대로 새어 나갑니다.**
- 그래서 예전에는 `except MCPError`로 잡히던 호출이 이제는 다른 타입으로 터질 수 있습니다. 동작 변경으로 볼 수 있습니다.

**3. 동시 호출 시 re-list가 몰림 (thundering herd)**
- 툴을 list하지 않은 클라이언트가 같은 툴을 N번 동시에 호출하면 re-list도 N번 일어납니다. 중복 제거(single-flight)가 없습니다.
- 페이지가 많은 카탈로그면 비용이 N × 페이지 수로 늘어납니다.
- 서버 쪽도 비용이 커집니다. 삭제된 migration 문서에 따르면 서버는 검증할 때마다 내부적으로 자기 `tools/list` 핸들러를 실행하므로, 복구 한 번에 middleware와 list 핸들러가 여러 번 불립니다.

**4. "한 번만 재시도"는 라운드 단위**
- 위 구조 1번 때문에 input-required 라운드마다 re-list와 재전송이 각각 한 번씩 가능합니다. 상한은 `DEFAULT_INPUT_REQUIRED_MAX_ROUNDS`입니다.
- 이런 경우는 드물겠지만, 문서·docstring의 "resent once"와 의미가 미묘하게 다릅니다. 이 경로에 대한 테스트도 없습니다.

**5. 재전송이 `except` 블록 안에서 실행됨** (사소)
- 재전송이 실패하면 원래 mismatch가 `__context__`에 붙어서, 로그에 "During handling of the above exception…" 형태의 체인 traceback이 남습니다.
- 툴의 실제 오류를 디버깅할 때 헷갈릴 수 있습니다. 재전송을 `except` 블록 밖으로 옮기면 해결됩니다.

**6. 100페이지 상한이 서버 상한과 암묵적으로 묶여 있음**
- "서버와 같은 값"이라는 근거가 주석에만 있고 상수를 공유하지 않습니다. 한쪽만 바뀌면 조용히 어긋납니다.

**7. 문서에서 정보가 사라짐**
- 삭제된 migration 섹션에는 클라이언트 복구 이야기만 있었던 게 아니라, 서버 쪽 사실도 들어 있었습니다.
  - 검증을 건너뛰는 조건
  - middleware에 내부 `tools/list` 호출이 보인다는 점
  - 엄격한 base64 디코딩
  - 공개 API인 `decode_header_value`, `validate_mcp_param_headers`
- diff상으로는 이 내용이 다른 페이지로 옮겨지지 않았습니다. `header-parameters.md`에 원래 있었는지 확인이 필요합니다.
- 번역 페이지에는 삭제된 앵커로 가는 링크가 남습니다. strict 빌드는 영어판만 돌렸다고 되어 있습니다.

**8. 테스트 인프라 영향**
- autouse fixture 오버라이드가 모듈의 **모든 테스트**를 공유 루프에서 빼냅니다. 실행 시간이나 격리 방식이 달라질 수 있습니다.
- trio가 dev 의존성으로 확실히 들어 있어야 합니다.

**9. #3583과 충돌 예정**
- 같은 코드를 옮기는 PR이라서, 나중에 머지되는 쪽은 rebase가 필요하다고 PR에 명시되어 있습니다.

## 리뷰 전에 실제 리포에서 확인할 것
- `ClientSession.call_tool`이 `Mcp-Param-*`을 어디 캐시에서 가져오는지, 그리고 `Client.list_tools(cache_mode="refresh")`가 그 캐시를 실제로 갱신하는지. 복구 전체가 이 연결에 의존합니다.
- `Client.list_tools` 캐시 키에 cursor가 들어가는지. 앞 페이지만 갱신되고 뒤 페이지는 stale로 남는 상황이 문제가 되는지.
- 세션 요청 타임아웃이 `TimeoutError`로 나오는지 `MCPError`로 나오는지. 어느 쪽이든 잡히긴 하지만, 의도한 cause가 붙는지 확인이 필요합니다.
- 서버 SDK가 툴 핸들러에서 나온 `-32020`을 막거나 바꿔치는지. 리스크 1이 실제로 얼마나 큰지가 여기에 달려 있습니다.
- `header-parameters.md` 본문에 삭제된 서버 쪽 설명이 이미 있는지 (리스크 7).

원하시면 이 중 리스크 1·2·4를 리뷰 코멘트 초안으로 정리해 드릴게요.