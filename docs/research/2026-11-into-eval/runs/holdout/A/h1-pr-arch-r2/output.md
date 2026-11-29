PR 설명과 diff만 보고 정리했습니다. 이 저장소에는 python-sdk 소스가 없어서 diff 밖의 코드(`_drive_input_required`, `session.call_tool`의 헤더 생성, `list_tools`의 캐시)는 직접 확인하지 못했습니다. 그 부분에 기대는 항목은 "확인 필요"로 표시했습니다. 이 PR은 2026-10-02에 이미 머지됐기 때문에, 리뷰 의견은 후속 이슈나 PR로 내야 합니다.

## 한 줄 요약

2026-07-28 Streamable HTTP 연결에서 `Client.call_tool`이 `-32020`(`HeaderMismatch`)을 받으면 `tools/list`를 다시 받아오고 같은 호출을 한 번 더 보냅니다. 스펙의 SHOULD를 구현한 것이고 public API는 바뀌지 않습니다.

## 구조적으로 바뀌는 것

### 1. `call_tool` 내부 클로저가 두 겹이 됨 (`src/mcp/client/client.py`)

**Before**
```
call_tool
 └─ retry(r, s) = session.call_tool(...)       ← 첫 호출이자 input-required 루프 콜백
 └─ _drive_input_required(await retry(...), retry)
```

**After**
```
call_tool
 ├─ send(r, s)  = session.call_tool(...)       ← 예전 retry를 이름만 바꾼 것
 └─ retry(r, s)                                 ← 새 래퍼
      try send()
      except MCPError(-32020) and protocol ∈ MODERN:
          with fail_after(timeout):  _relist_tool(name)
              └─ MCPError / TimeoutError / ValidationError → raise mismatch from err
          return send()                         ← 한 번만 재전송, 두 번째 거절은 그대로 raise
 └─ _drive_input_required(await retry(...), retry)
```

`retry`는 input-required 드라이버에 콜백으로 넘어갑니다. 그래서 복구 로직은 첫 호출에만 붙는 게 아니라 input-required 루프의 매 라운드마다 붙습니다. PR 설명의 "한 번 재시도"는 call_tool 전체가 아니라 `send` 한 번 단위의 이야기입니다.

### 2. 새 private 헬퍼 `_relist_tool(name)` 추가

- `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 넘기다가, 해당 tool이 나오거나 cursor가 끝나면 멈춥니다. 최대 `_RELIST_PAGE_CAP = 100` 페이지입니다.
- tool을 끝내 찾지 못해도 예외 없이 리턴하고, 재전송은 그대로 진행합니다.
- 복구가 동작하는 원리는 부수효과입니다. 재전송에 헤더가 붙는 건 `list_tools`가 session 쪽 tool schema 캐시를 갱신해서 `session.call_tool`이 `Mcp-Param-*`를 만들 수 있게 되기 때문입니다. `_relist_tool` 자체는 아무것도 리턴하지 않습니다. 이 의존 관계가 코드에 드러나지 않는 게 구조적으로 가장 약한 고리입니다. (확인 필요: Client 응답 캐시와 session 헤더 캐시가 같은 경로로 갱신되는지)

### 3. 타임아웃 의미가 바뀜

- `read_timeout_seconds`는 원래 "tools/call 한 라운드당" 타임아웃이었습니다. 이제 re-list 전체에도 걸립니다. 페이지별이 아니라 전체 합산입니다.
- per-call 값이 없으면 client 기본값을 쓰고, 둘 다 없으면 re-list에는 시간 제한이 없습니다(100페이지 cap만 적용).
- 호출 하나가 최악의 경우 타임아웃의 3배까지 걸릴 수 있습니다: 거절된 호출 + re-list + 재전송.

### 4. 예외 계약

re-list가 실패하면 원래의 `-32020`이 raise되고, 실패 원인은 `__cause__`에 들어갑니다. 그래서 `except MCPError`로 잡는 호출자 코드는 깨지지 않습니다.

### 5. 문서와 테스트

- `migration.md`의 SEP-2243 섹션이 통째로 삭제됐고, `whats-new.md`의 링크도 빠졌습니다. `header-parameters.md`에는 한 줄만 추가됐습니다.
- `_requirements.py`에 requirement `client-transport:http:header-mismatch-recovery`가 추가됐습니다.
- `test_hosting_http_modern.py`에 테스트 10개가 들어갔습니다. 기존의 "한 번 보내고 raise" 테스트는 새 테스트로 교체됐습니다. 타임아웃 테스트는 trio `MockClock` 위에서 돕니다.

## 리스크 (높은 것부터)

**1. 트랜스포트를 체크하지 않음 → tool 이중 실행 가능**
- 조건은 `protocol_version in MODERN_PROTOCOL_VERSIONS` 하나뿐입니다. requirement에는 `transports=("streamable-http",)`라고 적혀 있지만 코드는 트랜스포트를 보지 않습니다.
- 2026-07-28 stdio나 in-memory 연결에서는 서버가 헤더를 검증하지 않습니다. 따라서 이 경로의 `-32020`은 tool 핸들러가 직접 던진 것뿐이고, 재전송하면 핸들러가 두 번 실행됩니다. 이런 연결에서는 헤더 자체가 없으니 재전송으로 해결될 가능성도 없습니다.
- PR은 "핸들러가 -32020을 던지면 두 번 실행된다"는 점을 인정하고 있습니다. 하지만 legacy 연결은 바로 이 이유로 제외해 놓고, modern 비-HTTP 연결은 제외하지 않았습니다. 일관성 문제로 짚을 만합니다.
- 서드파티 서버나 게이트웨이가 dispatch 이후에 `-32020`을 돌려주는 경우에도 같은 문제가 생깁니다.

**2. input-required 루프와의 상호작용을 테스트하지 않음**
- 복구는 매 라운드 실행되고, 재전송은 같은 `input_responses`와 `request_state`를 다시 씁니다.
- 서버가 `request_state`를 1회용으로 처리한다면 문제가 될 수 있습니다. 규격을 지키는 서버라면 pre-dispatch 거절이라 괜찮을 가능성이 큽니다.
- 테스트 10개 중 이 조합을 다루는 건 하나도 없습니다.

**3. 동시 호출 시 re-list가 몰림**
- single-flight나 coalescing이 없습니다. 목록을 받지 않은 상태에서 `call_tool` N개를 동시에 부르면 re-list도 N번 일어납니다.
- 카탈로그가 크거나 여러 페이지면 부하가 그만큼 커집니다. 서버 쪽 검증도 내부적으로 `tools/list` 핸들러를 돌리기 때문에 서버 비용도 함께 늘어납니다.
- 캐시를 `refresh`로 동시에 쓰면 마지막에 쓴 쪽이 이깁니다.

**4. 예외 처리 범위가 세 가지 타입뿐**
- `MCPError`, `TimeoutError`, `ValidationError` 외의 실패는 `-32020`으로 감싸지지 않고 그대로 나갑니다. 예를 들어 re-list 도중 연결이 끊긴 경우(httpx나 anyio 예외)입니다.
- PR이 말하는 "re-list가 실패하면 -32020"이라는 원칙과 맞지 않습니다. 의도한 동작일 수도 있지만 문서화돼 있지 않습니다.

**5. 커서 걷기의 비용과 동작**
- tool이 카탈로그에 없으면 마지막 페이지까지 전부 받아온 뒤에도 재전송합니다.
- `-32020`은 `Mcp-Name`이나 `Mcp-Method` 불일치 같은, re-list로 고칠 수 없는 원인에도 쓰입니다. 테스트들도 이 방식으로 실패를 재현합니다. 이런 경우에도 re-list와 재전송 비용은 항상 발생합니다.
- 페이지 단위로 캐시가 일부만 갱신됐을 때 이후 `list_tools()` 결과가 어떻게 되는지는 확인이 필요합니다.

**6. 문서 손실**
- 삭제된 migration 섹션에는 클라이언트 복구 얘기만 있던 게 아닙니다. 서버 동작도 담겨 있었습니다:
  - 검증을 건너뛰는 조건
  - 검증할 때마다 미들웨어에서 `tools/list`가 추가로 호출된다는 점
  - base64 sentinel을 엄격하게 디코딩한다는 점
  - public API `mcp.shared.inbound.decode_header_value`와 `validate_mcp_param_headers`
- diff상으로는 이 내용이 다른 곳으로 옮겨진 흔적이 없습니다. "v1→v2 마이그레이션 주제가 아니다"라는 삭제 이유는 맞지만, 내용 자체는 다른 페이지에 남아 있어야 할 것 같습니다.
- 번역본 whats-new에는 이제 존재하지 않는 앵커로 가는 링크가 남아 있습니다. PR이 인정한 부분이고, 번역본도 strict 빌드를 하는지 확인이 필요합니다.

**7. 테스트 인프라 변경이 모듈 전체에 영향**
- autouse fixture `_module_runner_lease`를 덮어써서 모듈 전체가 공유 event loop에서 빠졌습니다. `anyio_backend`를 parametrize하기 위해서입니다.
- 이 파일의 기존 테스트들도 실행 방식이 바뀝니다. 실행 시간이나 격리 동작에 영향이 있을 수 있습니다.

**8. 이름이 헷갈림 (사소함)**
- 원래 이름 `retry`가 이제 "복구가 붙은 send"를 뜻하고, 원래 동작은 `send`로 바뀌었습니다.
- 드라이버 쪽에서 "retry"라고 부르는 것과 의미가 섞입니다.

## 리뷰 때 던질 질문

1. 복구 조건에 트랜스포트(Streamable HTTP) 체크를 추가해야 하지 않나요? 아니면 modern stdio에서 이중 실행이 일어나는 걸 의도적으로 감수한 건가요?
2. input-required 라운드 중간에 `-32020`이 오면 같은 `request_state`로 재전송해도 안전하다는 근거가 있나요? 관련 테스트가 필요하지 않나요?
3. 같은 tool에 대한 동시 re-list를 합칠 계획이 있나요?
4. 삭제된 migration 섹션의 서버 측 내용은 어디에 남아 있나요?
5. re-list 도중 트랜스포트 예외가 나면 `-32020`으로 감싸지 않고 그대로 내보내는 게 의도인가요?

원하면 python-sdk를 클론해서, 위에서 "확인 필요"로 남긴 부분(session 헤더 캐시가 갱신되는 경로, `_drive_input_required`, `MCPError.code`)을 실제 코드로 검증해 보겠습니다.