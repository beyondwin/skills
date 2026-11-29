SDK 소스가 이 저장소에 없어서 PR 본문과 diff만 읽었습니다. 아래가 정리입니다.

## 결론

이 PR이 구조적으로 바꾸는 것은 `Client.call_tool` 한 곳입니다. 기존 `retry` 클로저를 `send`로 이름을 바꾸고, 그 바깥에 "`-32020`(HeaderMismatch)이 오면 `tools/list`를 다시 가져오고 한 번 재전송한다"는 래퍼를 새 `retry`로 씌웠습니다. 새 public API는 없습니다. 바뀐 로직은 `client.py`의 약 40줄이고, 나머지는 테스트와 문서입니다.

리뷰에서 볼 리스크는 세 가지입니다.
1. 재시도 조건이 transport를 보지 않습니다. 그래서 tool이 두 번 실행될 수 있는 범위가 PR 설명보다 넓을 수 있습니다.
2. 재시도 래퍼가 input-required 라운드마다 적용되는 구조입니다.
3. migration 문서에서 서버 쪽 동작 설명이 통째로 빠졌습니다.

PR은 2026-10-02에 이미 머지된 상태입니다(PR.md 메타데이터).

## 동작 / 구조

**이전**
- `call_tool`은 `retry(r, s)` 하나로 `self.session.call_tool(...)`을 호출했습니다.
- 이 함수가 첫 호출에도 쓰이고, `_drive_input_required`에 continuation으로도 넘겨졌습니다.
- 등록하지 않은 tool은 `Mcp-Param-*` 헤더 없이 나가서 서버가 400 / `-32020`으로 거절했고, 그 에러가 그대로 raise됐습니다.

**이후**

1. `send(r, s)`는 이전 `retry`와 같은 코드입니다. `session.call_tool`을 한 번 보냅니다(`changes.diff:105-112`).
2. 새 `retry(r, s)`는 `send`를 호출하고 `MCPError`를 잡습니다(`changes.diff:114-117`).
3. 다음 둘 중 하나면 그대로 raise합니다(`changes.diff:118-119`).
   - `mismatch.code != HEADER_MISMATCH`
   - `self.protocol_version not in MODERN_PROTOCOL_VERSIONS`
4. timeout은 인자 `read_timeout_seconds`, 없으면 `self.read_timeout_seconds`, 둘 다 없으면 `None`(제한 없음)입니다. 이 timeout으로 `anyio.fail_after(timeout)` 안에서 `self._relist_tool(name)`을 실행합니다(`changes.diff:121-124`).
5. `_relist_tool`은 `list_tools(cursor=..., cache_mode="refresh")`를 최대 `_RELIST_PAGE_CAP = 100`페이지까지 반복합니다(`changes.diff:76, 136-143`).
   - 멈추는 조건은 cursor가 `None`이거나 해당 페이지에 `name`이 있을 때입니다.
   - 100페이지를 다 돌아도 예외 없이 정상 return합니다. 그러면 재전송으로 넘어갑니다.
6. re-list 도중 `MCPError`, `TimeoutError`, `ValidationError`가 나면 `raise mismatch from relist_error`로 처리합니다. 원래 `-32020`을 다시 던지고 원인은 `__cause__`에 담기며, 재전송은 하지 않습니다(`changes.diff:125-126`).
7. 성공하면 `send(r, s)`를 한 번 더 보냅니다. 여기서 또 실패하면 그 에러가 그대로 올라갑니다. 두 번째 재시도는 없습니다(`changes.diff:127`).
8. 새 `retry`는 첫 호출과 `_drive_input_required`의 continuation 양쪽에 그대로 쓰입니다(`changes.diff:129`).

```mermaid
sequenceDiagram
    participant U as caller
    participant C as Client.call_tool (retry)
    participant S as send → ClientSession.call_tool
    participant L as _relist_tool → Client.list_tools(refresh)
    participant Srv as Server (HTTP)

    U->>C: call_tool(name, args)
    C->>S: send(r, s)
    S->>Srv: tools/call (Mcp-Param-* 없음: 캐시된 스키마 없음/낡음)
    Srv-->>S: 400 / -32020 HeaderMismatch
    S-->>C: MCPError(-32020)
    Note over C: code==-32020 且 modern 버전? 아니면 raise
    C->>L: fail_after(timeout) 안에서 re-list
    loop 최대 100페이지, tool 발견 또는 cursor None까지
        L->>Srv: tools/list (cursor)
        Srv-->>L: ListToolsResult (캐시 교체)
    end
    alt re-list 실패 (MCPError/TimeoutError/ValidationError)
        C-->>U: raise -32020 from 원인
    else re-list 성공 또는 100페이지 소진
        C->>S: send(r, s) 1회 재전송
        S->>Srv: tools/call (새 스키마 기준 Mcp-Param-* 포함)
        Srv-->>S: 결과 또는 두 번째 -32020
        S-->>U: 결과 반환 / 두 번째 에러 raise
    end
```

재전송에 헤더가 붙는 이유는 diff에 직접 보이지 않습니다. `list_tools(refresh)`가 세션의 tool 스키마 캐시를 바꾸면, `ClientSession.call_tool`이 그 캐시에서 헤더를 만든다는 기존 구조에 기대고 있습니다. requirement 노트에 "headers are derived from the cached tool schema at the seam"이라고 되어 있고(`changes.diff:190`), 테스트의 wire 기록에서 재전송에 헤더가 붙는 것은 확인됩니다(`changes.diff:286`). 다만 캐시를 갱신하는 코드 자체는 읽지 못했습니다(**추정**).

## 근거

- **확인함**: 재시도는 한 번뿐이고, 두 번째 거절은 raise됩니다. 근거는 `changes.diff:127`과 테스트 `test_modern_client_raises_a_header_mismatch_that_survives_the_retry`의 wire 기록 `[call, list, call]`입니다(`changes.diff:370`).
- **확인함**: 100페이지 상한에 도달하면 재전송 후 raise합니다. 테스트에서 `["tools/call", *["tools/list"] * 100, "tools/call"]`를 확인합니다(`changes.diff:460`).
- **확인함**: timeout은 페이지마다가 아니라 re-list 전체에 한 번 걸립니다. 페이지당 0.4s, 기본값 1s일 때 3페이지째에서 끊깁니다(`changes.diff:619-654`).
- **확인함**: legacy 연결에서는 `-32020`을 그대로 raise합니다. re-list와 재전송이 없습니다(`changes.diff:657-687`).
- **확인함**: re-list가 실패하면 원래 에러가 올라가고 `__cause__`에 원인이 붙습니다. 원인 종류별로 테스트가 있습니다: METHOD_NOT_FOUND, ValidationError, TimeoutError(`changes.diff:500-503, 549, 602`).
- **원문 주장**(작성자, 실행해 보지 않음):
  - 새 2026-07-28 테스트 9개가 `main`에서는 실패하고 이 PR에서는 통과한다.
  - 커버리지는 100%이고, ruff와 pyright도 통과한다.
  - TypeScript SDK는 이미 재시도한다.
  - 스펙의 Client Behavior 절이 SHOULD로 re-list와 재시도를 요구한다.

## 판단 (리스크)

1. **transport 조건이 없습니다** (확인함 + 판단)
   - 조건은 `code`와 `protocol_version` 두 가지뿐입니다(`changes.diff:118`).
   - PR 제목과 본문은 "Streamable HTTP connection"을 말하고, requirement에도 `transports=("streamable-http",)`라고 적혀 있습니다. 그런데 코드는 stdio 같은 다른 transport에서도 modern 버전이면 재시도합니다.
   - legacy 테스트의 docstring이 그대로 근거가 됩니다. "서버가 헤더를 검증하지 않으면 `-32020`은 tool 핸들러에서만 나올 수 있고, 재전송하면 tool이 두 번 실행된다"(`changes.diff:661-662`). 헤더 검증이 HTTP 경로에만 있다면, 같은 논리가 modern stdio에도 적용됩니다.
   - PR은 "A tool handler that raises `-32020` itself is run twice on a 2026-07-28 connection"이라고 인정합니다. 하지만 그 범위가 HTTP 밖으로도 넓어지는지는 말하지 않습니다.
   - 비멱등 tool이라면 리뷰에서 짚어 볼 가치가 있습니다. stdio에서 modern 버전 협상이 가능한지는 소스를 못 봐서 **확인 안 됨**입니다.

2. **input-required 라운드마다 재시도할 수 있습니다** (확인함: 구조 / 추정: 영향)
   - 새 `retry`가 `_drive_input_required`의 continuation으로 넘어갑니다(`changes.diff:129`). 그래서 "한 번만 재시도"는 `call_tool` 호출 단위가 아니라 라운드 단위일 가능성이 큽니다.
   - 재전송에는 같은 `r`, `s`(input responses, request state)를 씁니다.
   - 이 조합을 다루는 테스트는 없습니다. `_drive_input_required` 본문은 읽지 못했습니다.

3. **잡는 예외가 세 종류뿐입니다** (확인함)
   - re-list 중 transport 에러(연결 끊김, `ClosedResourceError` 같은 것)가 나면 `-32020`으로 감싸지 않고 그대로 올라갑니다. 원래 mismatch는 암묵적 `__context__`에만 남습니다.
   - PR 본문의 "If the re-list fails, the original `-32020` is raised"는 이 세 종류에 한정된 말입니다.
   - cancellation은 BaseException 계열이라 잡히지 않습니다. 그래서 "취소는 취소로 전파된다"는 주장과는 맞습니다(판단).

4. **비용과 지연** (원문 주장 + 판단)
   - 복구된 호출 하나가 timeout의 최대 3배까지 걸릴 수 있습니다. PR 본문이 인정하는 내용입니다.
   - timeout이 둘 다 없으면 re-list에 시간 제한이 없습니다. 100페이지 상한만 남습니다.
   - 동시에 여러 `call_tool`이 같은 이유로 실패하면 각자 re-list를 합니다. single-flight나 dedup이 없습니다(판단).
   - 서버 쪽 검증도 내부적으로 `tools/list` 핸들러를 돌립니다. 제거된 migration 문단의 설명입니다(`changes.diff:25`). 따라서 페이지 수가 많은 카탈로그에서는 양쪽 다 부하가 늘어납니다.

5. **복구 후 다음 호출에도 헤더가 붙는지 테스트되지 않았습니다** (판단)
   - 모든 테스트가 `call_tool`을 한 번만 부릅니다.
   - 페이지네이션 테스트는 `ttl_ms=0`을 씁니다. 그래서 같은 tool을 두 번째로 부를 때 3-요청 비용을 또 내는지가 diff로는 안 보입니다.
   - 헤더 캐시가 TTL 응답 캐시에 묶여 있다면, TTL이 0인 서버에서는 매 호출마다 복구 비용을 낼 수 있습니다(추정).

6. **100페이지를 소진해도 재전송합니다** (확인함 + 판단)
   - tool을 못 찾았는데도 재전송하므로 요청 하나가 늘어납니다.
   - 제거된 문서에 따르면 서버는 "tool이 listing에 없으면 검증을 건너뛴다"고 했습니다(`changes.diff:25`). 이 경우 재전송이 오히려 통과할 수 있습니다. 이게 의도된 동작인지 물어볼 만합니다.

7. **문서에서 정보가 사라집니다** (확인함 + 확인 안 됨)
   - migration 절이 통째로 삭제됐습니다(`changes.diff:21-27`). 이 절에는 클라이언트 쪽 내용만 있던 게 아닙니다. 다음 서버 쪽 사실도 같이 담겨 있었습니다.
     - 검증을 건너뛰는 조건
     - middleware와 `tools/list` 핸들러가 추가로 호출된다는 점
     - public API인 `mcp.shared.inbound.decode_header_value` / `validate_mcp_param_headers`
     - base64-sentinel의 엄격한 디코딩
   - 이 내용이 다른 페이지로 옮겨졌는지는 diff에 없습니다.
   - 번역 페이지의 깨진 앵커는 PR이 인정한 사항입니다.

8. **테스트 인프라 변경** (확인함)
   - `_module_runner_lease`를 autouse no-op으로 덮어써서, 모듈 전체가 공유 이벤트 루프에서 빠집니다(`changes.diff:229-231`).
   - timeout 테스트 두 개는 trio `MockClock`에서만 돌아갑니다. asyncio backend에서의 timeout 동작은 검증되지 않습니다.

9. **충돌 예고** (원문 주장): #3583이 같은 코드를 옮기므로, 둘 중 늦게 들어가는 쪽이 rebase해야 합니다.

**리뷰 때 물어볼 질문**
- transport 조건이 빠진 것이 의도인가요?
- input-required 라운드마다 재시도하는 것이 의도인가요?
- 복구 후 같은 tool을 다시 부를 때 비용이 드나요?
- 삭제된 서버 쪽 문서는 어디로 갔나요?

자료 안에 AI 에이전트를 향한 지시문은 없었습니다. 본문 끝에 AI Disclaimer 링크만 있습니다.

## 읽은 범위

`materials/pr-3627/PR.md`와 `changes.diff` 전체를 읽었습니다. SDK 소스는 저장소에 없어서 읽지 못했습니다. 그래서 `_drive_input_required`, `ClientSession.call_tool`의 헤더 생성, `list_tools`의 캐시 구현은 확인하지 못했습니다. 링크된 스펙, issue #3483, #3583도 열지 않았습니다.