**질문 정리:** 리뷰에 들어가기 전에 PR #3627이 어떤 코드 경로에 무엇을 끼워 넣는지 알고, 리뷰에서 무엇을 봐야 할지 정리합니다.

## 결론

동작이 바뀌는 곳은 `src/mcp/client/client.py` 한 파일입니다. 기존 `call_tool`은 `tools/call`을 보내는 클로저를 `retry`라는 이름으로 갖고 있었습니다. PR은 이 클로저를 `send`로 바꾸고, 그 위에 새 `retry` 래퍼를 둡니다. 새 래퍼는 `-32020`(`HEADER_MISMATCH`)을 받으면 `tools/list`를 다시 가져온 뒤 한 번 재전송합니다. 공개 API는 바뀌지 않습니다. 리뷰에서 핵심은 두 가지입니다. 하나는 재전송 여부를 가르는 조건이 "에러 코드 + 프로토콜 버전"뿐이라는 점입니다. 다른 하나는 이 래퍼가 input-required의 모든 라운드에 걸린다는 점입니다.

## 구조: 어디에 끼워 넣었나

- **클로저 분리** (`client.py:810`, `824–837`): 원래 `retry`의 본문은 `self.session.call_tool(...)`을 한 번 호출하는 것이었고, 이름만 `send`로 바뀌었습니다. 새 `retry`는 `send`를 `try/except MCPError`로 감쌉니다.
- **연결 지점** (`client.py:839`): `self._drive_input_required(await retry(...), retry)`. 첫 호출에도, 드라이버에 넘기는 콜백에도 새 `retry`가 들어갑니다. 그래서 복구 로직이 input-required 라운드마다 적용됩니다(`_drive_input_required` 본문은 diff에 없어서, 라운드마다 콜백을 호출한다는 부분은 `(추정)`입니다).
- **새 private 메서드** `_relist_tool(name)` (`client.py:973–980`): `list_tools(cursor=..., cache_mode="refresh")`를 페이지 단위로 호출합니다.
- **상수** `_RELIST_PAGE_CAP: Final = 100` (`client.py:84`): 서버가 쓰는 상한과 같은 값이라고 PR 본문은 설명합니다. 하지만 서버 상수를 가져다 쓰지 않고 값만 복사했습니다.

런타임 흐름은 다음과 같습니다(`client.py:824–837`, `973–980`).

```mermaid
flowchart TD
    A["retry(r, s) → send(r, s)<br/>session.call_tool 1회"] -->|성공| Z["결과 반환"]
    A -->|MCPError| B{"code == HEADER_MISMATCH<br/>and protocol_version in MODERN_PROTOCOL_VERSIONS"}
    B -->|아니오| R1["그대로 raise"]
    B -->|예| C["timeout = 호출 인자 read_timeout_seconds<br/>없으면 self.read_timeout_seconds (None이면 무제한)"]
    C --> D["anyio.fail_after(timeout) 안에서<br/>_relist_tool(name)"]
    D --> E["list_tools(cursor, cache_mode='refresh')<br/>최대 100페이지"]
    E -->|"next_cursor is None, 또는 페이지에 name 있음,<br/>또는 100페이지 소진"| F["send(r, s) 1회 재전송<br/>(갱신된 스키마로 Mcp-Param-* 생성)"]
    E -->|"MCPError / TimeoutError / ValidationError"| R2["raise mismatch from relist_error<br/>재전송 없음"]
    F -->|성공| Z
    F -->|"또 -32020"| R3["raise (2차 재시도 없음)"]
```

- **이전 동작:** 삭제된 테스트(diff 408–409, 684–686)를 보면, 예전에는 요청 1건이 나가고 `-32020`이 그대로 raise됐습니다. diff로 확인되는 사실입니다.
- **목록에서 툴을 못 찾은 경우:** 커서가 끝났거나 100페이지를 다 돌았어도 재전송합니다. 이때 실패 여부는 서버가 판단합니다.
- **헤더가 실제로 붙는 원리:** 재전송 때 헤더가 붙으려면 `session.call_tool`이 읽는 헤더 맵을 `cache_mode="refresh"`가 갱신해야 합니다. 이 연결은 diff에 코드로 나오지 않습니다. 근거는 두 가지뿐입니다. `_requirements.py:190`의 note("headers are derived from the cached tool schema at the seam")와, 테스트가 통과한다는 사실입니다.

## 판단: 리뷰 포인트와 리스크

1. **툴이 두 번 실행될 수 있습니다 (가장 중요).** 조건 검사(`client.py:828`)는 프로토콜 버전만 봅니다. transport는 보지 않습니다. 그런데 새 requirement는 `transports=("streamable-http",)`로 선언돼 있습니다(`_requirements.py:200`). 이 둘이 어긋납니다.
   - 핸들러가 스스로 `-32020`을 던지면 2026-07-28 연결에서 툴이 두 번 실행됩니다. PR 본문도 이 점을 인정합니다.
   - 비-HTTP transport가 2026-07-28로 협상되는 경우에는 헤더 검증 자체가 없습니다. 그러면 그 연결의 `-32020`은 항상 핸들러에서 온 것이고, 매번 재실행됩니다 `(판단)`. 다만 stdio가 이 버전을 협상하는지는 자료에 없습니다.
   - 툴 실행 뒤에 `-32020`을 돌려주는 비준수 서버나 프록시가 있어도 같은 일이 생깁니다. "a conforming server에서는 안전하다"는 PR 작성자의 주장이고, 준수하지 않는 서버는 그 범위 밖입니다.
   - 테스트는 legacy 연결의 경우만 있습니다. modern 연결 + 비-HTTP transport 경우는 없습니다.
2. **"한 번"의 단위는 라운드입니다.** `retry`가 `_drive_input_required`에 콜백으로 넘어가므로, 재시도 한 번은 `call_tool` 호출 전체가 아니라 input-required 라운드마다 적용됩니다 `(추정)`. PR 본문은 이 점을 말하지 않고, input-required와 mismatch가 겹치는 테스트도 없습니다.
3. **부하가 늘어납니다.**
   - 동시 호출을 하나로 묶는 처리(single-flight)가 없습니다. 목록을 안 받은 툴을 동시에 N번 부르면 re-list도 N번 일어납니다 `(판단)`.
   - 헤더를 지우는 프록시처럼 re-list로 고칠 수 없는 mismatch도 있습니다. 실패 결과를 캐시하지 않으므로, 이때는 모든 호출이 매번 `call → list(최대 100페이지) → call` 비용을 냅니다 `(판단)`.
   - PR은 비용을 "once per recovered call"로 설명하는데, 이 지속 비용은 설명하지 않습니다.
4. **타임아웃 의미가 바뀝니다.**
   - 같은 타임아웃이 거부된 호출, re-list 전체, 재전송에 각각 따로 적용됩니다. 그래서 최악의 경우 설정값의 약 3배가 걸립니다(PR 본문).
   - 두 타임아웃이 모두 `None`이면 re-list에 시간 제한이 없고, 100페이지 상한만 남습니다.
   - docstring의 `read_timeout_seconds` 의미도 함께 바뀌었습니다(`client.py` docstring, diff 95–97).
5. **예외가 감싸지는 범위가 좁습니다.**
   - `MCPError`, `TimeoutError`, `ValidationError` 세 가지만 원래 `-32020`으로 감쌉니다(`client.py:835`). `list_tools`가 다른 타입(transport 계열 등)을 던지면 `-32020`이 아니라 그 예외가 나옵니다. 그런 예외가 실제로 나올 수 있는지는 diff로 확인되지 않습니다.
   - 호출자가 이미 직접 `-32020`을 받아 re-list하고 재시도하고 있었다면, 이제 SDK 복구와 겹쳐 요청이 더 나갑니다 `(판단)`.
6. **캐시 결합이 보이지 않습니다.** 1페이지를 `refresh`했을 때 다른 페이지 툴의 헤더 맵이 유지되는지, 지워지는지는 diff에 나오지 않습니다.
7. **문서가 빠집니다.** `migration.md`에서 삭제된 섹션에는 클라이언트 얘기만 있지 않았습니다. 서버 쪽 내용이 함께 들어 있었습니다.
   - 검증을 건너뛰는 조건
   - 공개 API `mcp.shared.inbound`(`decode_header_value`, `validate_mcp_param_headers`)
   - base64 sentinel의 strict 디코딩
   
   이 diff는 이 내용을 다른 페이지로 옮기지 않습니다. `header-parameters.md`에 이미 있는지 확인해야 합니다. 번역 페이지에 끊긴 앵커가 남는 문제는 PR이 인정했습니다.
8. **테스트 쪽 확인할 것**
   - autouse fixture `_module_runner_lease` 오버라이드(diff 229–231)는 새 trio 테스트 두 개만이 아니라 모듈 전체에 적용됩니다.
   - "호출자를 취소하면 복구도 취소된다"는 본문의 주장은 diff에 테스트가 없습니다.
   - PR 본문에 따르면 #3583이 이 코드를 옮기므로, 둘 중 나중에 머지되는 쪽은 rebase가 필요합니다.

## 읽은 범위

`materials/pr-3627/PR.md`와 `changes.diff` 전체(docs 3개, `client.py`, 테스트 3개)를 읽었습니다. `client.py`의 diff 밖 코드(`_drive_input_required`, `list_tools`의 캐시 구현, `session.call_tool`의 헤더 생성)와 서버 쪽 검증 코드는 자료에 없어서 읽지 못했습니다.