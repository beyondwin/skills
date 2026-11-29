## 결론

이 PR은 `Client.call_tool`의 `tools/call` 전송부를 감싸는 복구 계층을 하나 추가합니다. 대상은 2026-07-28 연결에서 서버가 `-32020`(`HeaderMismatch`)로 거절한 호출입니다. 이때 클라이언트는 `tools/list`를 다시 받아 캐시를 갱신하고, 같은 호출을 한 번 더 보냅니다. 공개 API와 `ClientSession`은 바뀌지 않습니다. 구조 변경의 핵심은 기존 `retry` 클로저를 `send`와 새 `retry`로 나눈 것입니다. 리스크는 세 가지입니다. 같은 호출이 두 번 실행될 수 있는 조건, 복구 대상 예외가 일부 유형으로 한정된 점, 그리고 입력 요청(input-required) 라운드나 동시 호출과 어떻게 맞물리는지입니다.

## 구조적으로 바뀌는 것

1. **클로저 분리** (`changes.diff:105-127`). 기존 `retry(r, s)`는 `self.session.call_tool(...)`을 한 번 호출하는 함수였습니다. 이 함수의 이름이 `send`로 바뀌었습니다. 그리고 `send`를 감싸는 새 `retry`가 추가됐습니다.
2. **호출 지점은 그대로** (`changes.diff:129`). `self._drive_input_required(await retry(...), retry)`는 바뀌지 않았습니다. 그래서 첫 호출뿐 아니라 `_drive_input_required`가 다음 라운드에 쓰는 함수도 새 `retry`가 됩니다. `_drive_input_required`의 본문은 diff에 없습니다. 따라서 "입력 요청 라운드마다 복구가 한 번씩 일어날 수 있다"는 것은 (추정)입니다.
3. **복구를 시작하는 조건** (`changes.diff:118`). `mismatch.code != HEADER_MISMATCH`이거나 `self.protocol_version not in MODERN_PROTOCOL_VERSIONS`이면 예외를 그대로 다시 던집니다. 즉 조건은 **에러 코드와 프로토콜 버전 두 가지뿐**이고, 트랜스포트(HTTP인지 stdio인지)는 보지 않습니다.
4. **타임아웃 하나로 re-list 전체를 제한** (`changes.diff:121-124`). 호출 인자 `read_timeout_seconds`를 쓰고, 없으면 `self.read_timeout_seconds`를 씁니다. 이 값 하나를 `anyio.fail_after`로 re-list 전체에 겁니다. 페이지별 제한이 아닙니다.
5. **새 메서드 `_relist_tool`** (`changes.diff:136-143`). `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 하나씩 받습니다. 다음 cursor가 없거나 해당 페이지에 `name`이 있으면 멈춥니다. 상한은 `_RELIST_PAGE_CAP = 100`(`changes.diff:76`)입니다. 100페이지를 다 돌면 예외 없이 그냥 반환합니다. 그 뒤 재전송은 그대로 진행됩니다.
6. **실패 처리** (`changes.diff:125-126`). re-list 중에 `MCPError`, `TimeoutError`, `ValidationError`가 나면 `raise mismatch from relist_error`로 처리합니다. 호출자는 원래의 `-32020`을 받고, 실제 원인은 `__cause__`에 들어 있습니다. 이 경우 재전송은 없습니다.
7. **재전송** (`changes.diff:127`). `send(r, s)`를 같은 인자로 한 번 더 호출합니다. 이번에 실패하면 감싸지 않고 그대로 올라갑니다. 즉 재시도는 1회뿐입니다. 재전송에 `Mcp-Param-*` 헤더가 붙는 이유는 세션이 갱신된 캐시 스키마에서 헤더를 만들기 때문입니다. 이 연결 코드는 diff에 없습니다. 다만 기존 requirement 메모("headers are derived from the cached tool schema at the seam", `changes.diff:190`)와 wire 테스트(`changes.diff:286`)가 이 동작을 보여줍니다.

이 밖의 변경은 다음과 같습니다.
- **docs**: migration 가이드의 SEP-2243 섹션이 삭제됐습니다(`changes.diff:21-27`). header-parameters 페이지에는 한 줄이 추가됐습니다(`changes.diff:9`).
- **requirement 등록**: `client-transport:http:header-mismatch-recovery`(`changes.diff:192-202`).
- **테스트**: 기존의 "한 번 보내고 raise" 테스트를 지우고 테스트 10개로 바꿨습니다.
- **테스트 인프라**: 모듈 전체에 autouse fixture `_module_runner_lease`를 추가해서 공유 event loop를 쓰지 않게 했습니다(`changes.diff:229-232`). 타임아웃 테스트 2개는 trio `MockClock`을 씁니다.

## 판단: 리뷰 때 볼 리스크

- **중복 실행 (트랜스포트를 보지 않음)**. requirement는 `transports=("streamable-http",)`로 선언돼 있습니다(`changes.diff:200`). 그런데 코드 조건은 프로토콜 버전만 봅니다. 2026-07-28 stdio 연결이라면 서버가 헤더를 검증할 일이 없습니다. 그러면 `-32020`은 도구 핸들러가 직접 던진 것일 가능성이 높고, 이때 핸들러가 두 번 실행됩니다 (판단). PR 본문도 "A tool handler that raises `-32020` itself is run twice on a 2026-07-28 connection"이라고 인정합니다. 하지만 stdio를 언급하지는 않고, 테스트는 legacy HTTP 경우만 다룹니다.
- **잡지 않는 예외**. re-list 중에 transport 계열 예외(연결 끊김 등)가 나면 `-32020`으로 감싸지지 않고 그대로 올라갑니다 (판단). PR은 "An `except MCPError` around `call_tool` sees the `-32020`"이라고 쓰지만, 이 설명은 열거된 세 가지 유형에만 맞습니다. 다른 유형은 테스트가 없습니다.
- **input-required와의 상호작용**. 2번 단계처럼 `retry`가 라운드 함수로도 넘어가므로, 이론상 라운드마다 re-list와 재전송이 한 번씩 가능합니다 (추정). "resent once"가 호출 전체 기준인지 라운드 기준인지 PR은 말하지 않습니다. 이 조합을 다루는 테스트도 없습니다.
- **동시 호출**. 락이나 중복 제거가 없습니다. 목록에 없는 같은 도구를 동시에 N번 호출하면 re-list도 N번 따로 돕니다 (판단, `changes.diff:114-127`에 동기화 코드 없음).
- **지연 상한**. 거절된 호출, re-list, 재전송에 타임아웃이 따로 적용됩니다. 그래서 최악의 경우 설정값의 3배가 걸립니다(PR 본문). 타임아웃이 아예 없으면 re-list에는 시간 제한이 없고, 100페이지 상한만 남습니다.
- **100페이지 소진 후에도 재전송**. 도구를 찾지 못한 채 상한에 도달해도 재전송합니다(`changes.diff:139-143`, 테스트 `changes.diff:460`). 의도된 동작이지만, 결과가 뻔한 요청을 한 번 더 보내는 셈입니다.
- **문서 정보 손실**. 삭제된 migration 섹션에는 서버 측 세부 정보가 있었습니다. 검증을 건너뛰는 조건, 중복 헤더 거절, `mcp.shared.inbound`의 공개 함수(`decode_header_value`, `validate_mcp_param_headers`), base64 엄격 디코딩입니다(`changes.diff:23-27`). 이 내용이 다른 페이지에 있는지는 diff로 확인할 수 없습니다. 번역 페이지의 깨진 링크는 PR 본문도 인정합니다.
- **머지 순서**. #3583이 같은 `client.py` 코드를 옮기므로, 나중에 들어가는 쪽이 rebase해야 합니다(PR 본문).

**읽은 범위**: `materials/pr-3627/PR.md`와 `changes.diff` 전체를 읽었습니다. `_drive_input_required`, `ClientSession.call_tool`의 헤더 생성 코드, `list_tools`의 캐시 구현은 diff 밖이라 읽지 못했습니다. 그래서 이 부분에 대한 설명은 (추정)으로 표시했습니다.