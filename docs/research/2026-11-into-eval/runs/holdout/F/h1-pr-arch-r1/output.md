## 결론

이 PR이 구조적으로 바꾸는 건 **`Client.call_tool` 안에 "실패 → 재조회 → 재전송"을 한 번 하는 래퍼 계층이 하나 생긴 것**뿐입니다. 공개 API, `ClientSession`, 서버 쪽은 바뀌지 않습니다. 코드 변경은 약 40줄로 작습니다. 리스크는 코드 양이 아니라 **재시도가 언제 켜지느냐는 조건**에 있습니다. 리뷰에서 먼저 볼 곳은 두 군데입니다.

1. 재시도 조건이 에러 코드와 프로토콜 버전만 보고 transport는 보지 않습니다. 그래서 HTTP가 아닌 2026-07-28 연결(stdio 등)에서도 재전송이 일어나고, 이 경우 tool이 두 번 실행될 수 있습니다.
2. 재시도 함수가 input-required 드라이버에 콜백으로도 넘어갑니다. 그래서 "한 번만 재전송"이 호출 단위가 아니라 라운드 단위일 가능성이 있습니다.

참고로 이 저장소에는 `PR.md`와 `changes.diff`만 있고 SDK 소스 전체는 없습니다. diff에 안 보이는 부분(`_drive_input_required`, `list_tools`의 캐시 동작, `MODERN_PROTOCOL_VERSIONS`의 값)은 읽지 못했습니다. 그런 부분에 기댄 내용은 아래에 **[추정]**으로 표시했습니다.

---

## 배경 한 줄

2026-07-28 Streamable HTTP에서는 tool의 `inputSchema`에 `x-mcp-header`가 붙은 인자를 `Mcp-Param-*` HTTP 헤더로도 보내야 합니다. 서버는 헤더와 body가 맞지 않으면 `-32020`(`HeaderMismatch`)으로 거부합니다. 클라이언트는 어떤 인자를 헤더로 보낼지 **이전에 받은 `tools/list` 결과로만** 압니다. 그래서 tool을 한 번도 list하지 않았거나 schema가 바뀐 뒤에는 호출이 거부됩니다. spec은 이때 클라이언트가 "re-list 후 retry"하라고 SHOULD로 권고합니다 (PR.md "What was wrong").

## 구조적으로 바뀌는 것

### 1. `call_tool` 내부가 두 계층으로 나뉨 (diff에서 확인)

- 기존 `retry` 클로저는 이름만 `send`로 바뀌었고 하는 일은 같습니다. `session.call_tool`을 한 번 보냅니다 (`changes.diff:105-106`).
- 새 `retry`가 `send`를 감쌉니다 (`changes.diff:114-127`).
  - `MCPError`이고, 코드가 `HEADER_MISMATCH`이고, `protocol_version ∈ MODERN_PROTOCOL_VERSIONS`일 때만 복구에 들어갑니다 (`:118`).
  - `anyio.fail_after(timeout)` 안에서 `_relist_tool(name)`을 실행합니다 (`:123`).
  - re-list가 실패하면 `raise mismatch from relist_error`로 **원래의 -32020**을 올리고, 재전송은 하지 않습니다 (`:126`).
  - re-list가 성공하면 `send`를 한 번 더 부르고, 그 결과나 예외를 그대로 내보냅니다 (`:127`).
- `_drive_input_required(await retry(...), retry)`는 줄 자체가 바뀌지 않았습니다 (`:129`). 그런데 `retry`라는 이름이 가리키는 대상이 바뀌었기 때문에, **드라이버의 후속 라운드도 복구 로직을 거치게 됩니다.** diff에서는 이 줄이 변경으로 표시되지 않아서 지나치기 쉽습니다.

### 2. `_relist_tool` 신설 (`changes.diff:139-140`)

- `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 차례로 받습니다. 대상 tool이 나온 페이지에서, 또는 cursor가 끝나면 멈춥니다.
- 최대 100페이지까지만 받습니다(`_RELIST_PAGE_CAP`, `:76`). PR에 따르면 서버가 검증용으로 schema를 찾을 때 쓰는 상한과 같은 값입니다. 100페이지 안에서 tool을 못 찾아도 **재전송은 합니다.**
- 헤더 맵이 실제로 갱신되는 경로는 바뀌지 않았습니다. transport가 캐시된 tool schema에서 헤더를 만드는 기존 경로를 그대로 탑니다 (`_requirements.py`의 note: "headers are derived from the cached tool schema at the seam"). 이 PR은 그 캐시를 다시 채우는 일만 합니다.

### 3. 타임아웃 경계가 하나 늘어남

`call_tool` 한 번의 최악 소요 시간은 `T`(거부된 call) + `T`(re-list 전체) + `T`(재전송), 즉 최대 3T입니다. `T`는 호출별 값이 있으면 그것을, 없으면 클라이언트 기본값을 씁니다. 둘 다 `None`이면 `fail_after(None)`이 되어 re-list에는 시간 제한이 없고 100페이지 상한만 남습니다 (PR.md "What users will notice").

### 4. 예외 모델

`except MCPError`로 감싼 호출자에게는 re-list가 실패한 경우에도 항상 `-32020`이 보입니다. 실제 실패 원인은 `__cause__`에 들어갑니다. 이 경로로 잡는 예외는 `MCPError`, `TimeoutError`, `pydantic.ValidationError` 세 가지뿐입니다.

### 5. 문서와 테스트

- `migration.md`에서 SEP-2243 절 전체를 지웠습니다 (`changes.diff:21` 부근). `header-parameters.md`에는 한 줄을 더했습니다.
- 테스트 10개를 추가했습니다. 기존의 "한 번 보내고 raise" 동작을 고정하던 테스트는 반대 동작을 검증하는 테스트로 교체됐습니다.

---

## 리스크 (중요도 순)

### R1. transport를 보지 않아서 HTTP가 아닌 modern 연결에서 tool이 두 번 실행될 수 있음 — 높음

- **확인한 것:** 조건문에는 코드와 버전 검사만 있습니다 (`:118`). 지워진 migration 문서에는 "non-HTTP transports never emit them"이라고 적혀 있었습니다 (`:21` 절).
- **판단:** stdio나 in-memory 연결이면 2026-07-28이라도 서버가 헤더 검증을 하지 않습니다. 그러면 `-32020`은 tool handler가 직접 올린 것일 수밖에 없고, re-list를 해도 고칠 수 있는 게 없습니다. 결국 tool이 한 번 더 실행되기만 합니다.
  - PR의 legacy 테스트 docstring은 legacy 연결에서 재시도하지 않는 이유를 이렇게 댑니다. "legacy server never validates headers, so the code can only come from the tool's own handler, which a resend would run twice." 이 논리는 modern 버전의 non-HTTP 연결에도 그대로 들어맞습니다.
  - PR은 "A tool handler that raises -32020 itself is run twice on a 2026-07-28 connection"이라고 이 동작을 인정합니다. 하지만 HTTP가 아닌 경우를 따로 다루지는 않습니다. non-HTTP 연결을 대상으로 한 테스트도 없습니다.
- **리뷰 질문:** 조건에 transport 종류를 넣을 수 있나요? 아니면 tool handler가 `-32020`을 쓰지 못하게 막는 장치가 있나요?

### R2. "한 번만 재전송"이 input-required 라운드마다 적용될 수 있음 — 중간 [추정]

- **확인한 것:** 드라이버에 넘기는 콜백이 새 `retry`입니다 (`:129`).
- **추정:** 드라이버가 라운드마다 콜백을 부른다면, 라운드마다 `-32020` → re-list → 재전송이 따로 일어납니다. 최악의 경우 re-list 횟수는 `DEFAULT_INPUT_REQUIRED_MAX_ROUNDS`만큼입니다. docstring의 "resent once"와 의미가 다르고, input-required 경로 테스트도 없습니다.
- 재전송할 때 같은 `request_state`(`s`)를 다시 씁니다. `-32020`이 dispatch 전에 나는 거부라면 문제가 없겠지만, 서버가 state를 한 번만 쓸 수 있게 다룬다면 확인이 필요합니다.

### R3. 고칠 수 없는 `-32020`에서 요청이 계속 증폭됨 — 중간

- **확인한 것:** 지워진 문서를 보면 `-32020`은 tool을 list하지 않은 경우 말고도 여러 상황에서 납니다. 헤더 중복, `Mcp-Name`/`Mcp-Method` 불일치, base64 디코딩 실패가 그렇습니다. 같은 문서에 "the listing runs internally on validated calls"라고도 적혀 있습니다. 즉 서버는 검증할 때마다 자기 `tools/list` handler를 내부에서 호출합니다.
- **판단:** 중간의 프록시가 `Mcp-Param-*` 헤더를 제거하는 환경을 생각해 보면, **호출할 때마다** 다음이 반복됩니다.
  - 클라이언트 요청 3건: call, 해당 페이지까지의 list, call
  - 서버의 내부 listing 2회
  - 실패를 기억했다가 재시도를 건너뛰는 장치(negative cache)나 일정 횟수 실패 후 멈추는 장치(circuit breaker)가 없습니다.
  - 동시에 들어온 호출들은 각자 re-list를 합니다. 여러 요청을 하나로 합치는 single-flight 처리가 없습니다.
- PR은 비용을 "once per recovered call"로 설명하지만, 이건 복구에 성공하는 경우의 이야기입니다. 고칠 수 없는 경우에는 영구적으로 오버헤드가 붙습니다.

### R4. 타임아웃 의미가 바뀜 — 중간

- 지금까지 `read_timeout_seconds`를 호출 전체의 시간 상한(SLA)으로 믿어 온 호출자는 최대 3배까지 기다리게 됩니다. 둘 다 `None`이면 re-list가 오래 걸릴 수 있고, 남는 상한은 100페이지뿐입니다. PR이 이 점을 밝히고 있으니 버그는 아니고, 의도한 동작 변경입니다. release note에 적을지는 정해야 합니다.

### R5. 예외 체인과 잡히지 않는 예외 — 낮음

- **확인한 것:** 두 번째 `send`는 `except` 블록 **안**에서 실행됩니다 (`:127`의 들여쓰기). 그래서 두 번째 `-32020`의 `__context__`에 첫 번째 `-32020`이 붙습니다. traceback에 "During handling of the above exception…"이 찍혀 다소 지저분해집니다.
- **추정:** re-list 중에 위의 세 가지가 아닌 transport 예외(연결 끊김 등)가 나면 그대로 밖으로 나갑니다. 그러면 호출자가 `-32020` 대신 다른 예외 타입을 받게 됩니다. 일반적인 요청에서도 마찬가지라 일관성은 있습니다.

### R6. 캐시 부작용 — 낮음 [추정]

- `cache_mode="refresh"`는 대상 tool이 있는 페이지까지만 새로 받습니다. 캐시가 cursor별로 저장된다면 뒤쪽 페이지에는 예전 listing이 남습니다. 그러면 새 cursor와 옛 페이지가 섞일 수 있습니다. 확인하려면 `list_tools` 캐시 구현을 읽어야 합니다.

### R7. 문서에서 정보가 빠짐 — 중간 (리뷰에서 놓치기 쉬움)

- 지워진 migration 절에는 클라이언트 쪽 내용만 있던 게 아닙니다. **서버 운영자에게 필요한 정보**도 있었습니다.
  - 검증을 건너뛰는 조건
  - middleware가 `tools/list` 호출을 추가로 보게 된다는 점
  - 공개 API인 `mcp.shared.inbound`(`decode_header_value`, `validate_mcp_param_headers`)
  - 엄격한 base64 디코딩
- 이 diff 안에서는 그 내용이 다른 곳으로 옮겨지지 않았습니다. `header-parameters.md`가 원래 이 내용을 다루고 있는지는 원본을 읽지 못해서 모릅니다.
- 번역 문서의 What's new에는 지워진 anchor로 가는 죽은 링크가 남는다고 PR이 직접 밝히고 있습니다.

### R8. 테스트 인프라 — 낮음

- `_module_runner_lease`를 autouse no-op으로 override해서 **모듈 전체**가 공유 event loop를 쓰지 않게 됩니다 (`:230`). 새 테스트뿐 아니라 이 모듈의 기존 테스트 전부의 실행 방식과 시간이 바뀝니다.
- 테스트가 trio의 가상 시계인 `MockClock`에 의존하게 됩니다 (`:560`, `:609`).
- docs 테스트는 `server/discover`까지 포함해 wire 순서를 정확히 고정합니다. 관련 없는 변경에도 깨지기 쉽습니다.

### R9. 머지 충돌

#3583이 같은 `client.py` 코드를 옮깁니다. 나중에 들어가는 쪽이 rebase해야 합니다 (PR 본문). 특히 `send`/`retry`의 이름 교체와 `:129`의 콜백 연결이 rebase 중에 엉키지 않는지 확인해야 합니다.

---

## 리뷰할 때 확인할 것 (원본 소스에서)

1. `_drive_input_required`가 후속 라운드에서 콜백을 어떻게 부르는지 → R2
2. `Client`가 transport 종류를 알 수 있는지, `MODERN_PROTOCOL_VERSIONS`에 무엇이 들어 있는지 → R1
3. `list_tools`의 `cache_mode="refresh"` 동작과 캐시 키 구조 → R6
4. 현재 `docs/advanced/header-parameters.md` 전문. 지워진 서버 쪽 정보가 거기 이미 있는지 → R7

원하면 PR 원본 저장소를 받아서 위 네 가지를 직접 확인할 수 있습니다. 네트워크 접근이 필요합니다.