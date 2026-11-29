## 결론

이 PR은 `Client.call_tool`에 **재시도 래퍼 하나**를 끼워 넣는 변경입니다. 2026-07-28 연결에서 `tools/call`이 `-32020`(`HeaderMismatch`)으로 거부되면, 클라이언트가 `tools/list`를 다시 받아 오고 같은 호출을 한 번만 더 보냅니다. 공개 API, 시그니처, `ClientSession`은 바뀌지 않았습니다. 실제 코드 변경은 `src/mcp/client/client.py` 약 40줄이고, 나머지는 테스트와 문서입니다.

리뷰에서 볼 리스크는 네 가지입니다.
- 재시도 조건이 transport를 확인하지 않습니다.
- 재시도가 `_drive_input_required`의 라운드마다 걸립니다.
- 동시 호출이 겹쳐도 re-list를 하나로 합치는 장치가 없습니다.
- migration 문서에서 지운 내용 중 다른 곳에 없는 정보가 있을 수 있습니다.

## 동작 / 구조

**바뀐 구조 (확인함)**

1. 기존 내부 함수 `retry`가 `send`로 이름이 바뀌었습니다 (`client.py:810`, `changes.diff:105-106`). 하는 일은 그대로이고, `self.session.call_tool(...)`을 한 번 보냅니다.
2. 새 `retry`가 `send`를 감쌉니다 (`client.py:824-837`, `changes.diff:114-127`).
   - `send`가 `MCPError`를 던지고, `code == HEADER_MISMATCH`이며, `self.protocol_version`이 `MODERN_PROTOCOL_VERSIONS`에 들어 있을 때만 복구에 들어갑니다. 그 밖의 경우는 그대로 `raise`합니다.
   - timeout은 호출별 `read_timeout_seconds`를 쓰고, 없으면 `self.read_timeout_seconds`를 씁니다. 이 값 하나로 `anyio.fail_after(timeout)`이 re-list **전체**를 감쌉니다. 둘 다 `None`이면 시간 제한이 없습니다.
   - re-list에서 `MCPError`, `TimeoutError`, `ValidationError`가 나면 `raise mismatch from relist_error`로 처리합니다. 호출자는 원래의 `-32020`을 받고, 원인은 `__cause__`에 담깁니다. 이 경우 호출은 다시 보내지 않습니다.
   - re-list가 성공하면 `send(r, s)`를 한 번 더 호출합니다. 여기서 또 실패하면 그 예외가 그대로 올라갑니다. 재시도는 두 번 하지 않습니다.
3. 새 메서드 `_relist_tool(name)`이 추가되었습니다 (`client.py:973-980`).
   - `list_tools(cursor=..., cache_mode="refresh")`를 최대 `_RELIST_PAGE_CAP = 100`페이지까지 돕니다 (`client.py:84`).
   - 페이지에 `name`이 있거나 `next_cursor is None`이면 멈춥니다.
   - 100페이지 안에 도구를 찾지 못해도 예외 없이 반환합니다. 그러면 호출을 한 번 다시 보내게 됩니다.
4. 진입점은 `self._drive_input_required(await retry(input_responses, request_state), retry)`입니다 (`client.py:839`). 첫 호출과 input-required 후속 라운드에 **같은 `retry`**가 넘어갑니다.

```mermaid
sequenceDiagram
    participant U as 호출자
    participant C as Client.call_tool / retry
    participant S as ClientSession.call_tool (send)
    participant Srv as Server
    U->>C: call_tool(name, args)
    C->>S: send(r, s)
    S->>Srv: tools/call (Mcp-Param-* 없음: 캐시에 스키마 없음)
    Srv-->>S: 400 / -32020 HeaderMismatch
    S-->>C: MCPError(-32020)
    Note over C: code==HEADER_MISMATCH 이고 modern 버전인지 확인
    loop 최대 100페이지, 전체를 fail_after(timeout) 하나로 제한
        C->>Srv: tools/list(cursor, cache_mode="refresh")
        Srv-->>C: page (tools, next_cursor)
    end
    Note over C: 실패(MCPError/Timeout/ValidationError) 시<br/>raise mismatch from err, 재전송 안 함
    C->>S: send(r, s) 한 번 더
    S->>Srv: tools/call + Mcp-Param-Region
    Srv-->>U: 결과, 또는 두 번째 -32020을 그대로 raise
```

**전과 후 비교 (확인함, 테스트 기준)**

테스트는 아직 목록을 받지 않은 도구 `run`을 `{"region": "us-west1"}` 인자로 호출합니다.
- 전: `tools/call` 하나만 나가고 `-32020`이 발생합니다. 삭제된 테스트가 이 동작을 고정하고 있었습니다 (`changes.diff:408-409`, `684-686`).
- 후: `tools/call` → `tools/list` → `tools/call`(`mcp-param-region: us-west1`) 순서로 나가고 호출이 성공합니다 (`changes.diff:286`).

## 근거

| 주장 | 종류 | 위치 |
| --- | --- | --- |
| 재시도 조건은 error code와 protocol version 두 가지뿐 | 확인함 | `changes.diff:118` |
| re-list 전체를 timeout 하나로 제한하고, 실패하면 원래 에러에 cause를 붙임 | 확인함 | `changes.diff:121-126` |
| 100페이지를 넘기면 그냥 반환하고 재전송 | 확인함 | `changes.diff:139-143`, 테스트 `460` (`["tools/call", *["tools/list"]*100, "tools/call"]`) |
| 기본 timeout이 re-list 전체를 제한함 (0.4s 페이지 × 3, 1s에서 끊김) | 확인함 | 테스트 `changes.diff:611-654`, trio `MockClock` 사용 |
| legacy 연결에서는 re-list 없이 바로 raise | 확인함 | `changes.diff:658-687` |
| re-list가 캐시된 목록을 교체해서 이후 `list_tools()`가 새 스키마를 반환함 | 확인함 (테스트 수준) | `changes.diff:329-336`. `list_tools`와 캐시 구현은 diff 밖이라 읽지 않았습니다. |
| 스펙의 Client Behavior가 re-list와 retry를 SHOULD로 정함. TypeScript SDK도 이미 재시도함 | 원문 주장 | `PR.md:17`. 스펙과 TS SDK는 확인하지 않았습니다. |
| 기존 main에서는 9개 테스트가 실패하고, 이 PR에서 통과함. 커버리지 100% | 원문 주장 | `PR.md:79-82` |

## 판단 (리스크)

1. **transport를 확인하지 않습니다 (판단, 중요도 높음).** 조건은 `protocol_version`만 봅니다 (`changes.diff:118`). 그런데 requirement는 `transports=("streamable-http",)`로 정의되어 있습니다 (`changes.diff:200`). 2026-07-28 **stdio** 연결에서는 서버가 `Mcp-Param-*`를 검증하지 않습니다. 그래서 그 연결의 `-32020`은 도구 핸들러가 직접 던진 것일 수밖에 없습니다. 이때도 re-list와 재전송이 일어나 핸들러가 두 번 실행됩니다. legacy 테스트(`changes.diff:661-662`)가 막으려는 바로 그 상황이 modern stdio에서는 열려 있습니다. PR 본문도 "handler that raises -32020 itself is run twice on a 2026-07-28 connection"이라고 인정하지만(`PR.md:47`), transport 조건을 넣는 대안은 검토하지 않았습니다. modern stdio를 다루는 테스트도 없습니다. 리뷰 질문으로 "transport가 HTTP일 때만으로 좁힐 수 있는가"를 던질 만합니다.
2. **"한 번만"이 호출 단위가 아니라 라운드 단위입니다 (판단).** 같은 `retry`가 `_drive_input_required`에 넘어갑니다 (`client.py:839`). 따라서 input-required 라운드마다 re-list와 재전송이 따로 일어날 수 있습니다. 첫 re-list 뒤에는 캐시가 갱신되므로 실제로 또 발생할 가능성은 낮아 보입니다. 다만 docstring의 "resent once"와는 의미가 다릅니다. `_drive_input_required` 본문은 읽지 않았습니다.
3. **동시 호출이 re-list를 각자 합니다 (판단).** 목록을 받지 않은 상태에서 annotated 도구 호출 N개가 동시에 나가면, 각 호출이 페이지를 처음부터 따로 돕니다. 한 번만 실행하게 묶는 장치(single-flight)가 없습니다. 카탈로그가 크고 페이지가 많은 서버라면 부하가 N배로 늘어납니다. 서버 측에서도 검증할 때마다 내부적으로 `tools/list`가 돈다는 점이 문제를 키웁니다. 이 내용은 삭제된 migration 문단 `changes.diff:25`에 있었습니다.
4. **복구에 걸리는 시간이 최대 3배입니다 (원문 주장, 코드와 일치).** 처음 호출, re-list, 재전송이 각각 timeout을 따로 씁니다. 둘 다 `None`이면 re-list에 시간 제한이 없고, 100페이지 상한만 남습니다 (`PR.md:42-43`). 지연 SLA가 있는 호출자는 알아 둘 내용입니다.
5. **wrap되지 않는 예외가 있습니다 (판단).** 잡는 예외는 `MCPError`, `TimeoutError`, `ValidationError` 세 가지뿐입니다. re-list 중 transport 계층의 다른 예외(예: 연결 끊김)가 `MCPError`로 변환되지 않는다면 원래의 `-32020` 없이 그대로 올라갑니다. 실제로 변환되는지는 diff 밖이라 확인하지 못했습니다. 취소(cancellation)는 잡지 않으므로 그대로 전파됩니다. 이 부분은 코드로 확인했습니다.
6. **100페이지를 다 돌고도 재전송합니다 (확인함, 설계 선택).** 도구를 끝내 찾지 못해도 한 번 더 보냅니다. 서버가 대칭적으로 쓰는 상한에 맞춘 것이라고 PR은 설명합니다 (`PR.md:41`). 이 경우 재전송은 거의 확실히 또 실패하므로 요청이 101개 낭비됩니다.
7. **문서 손실 가능성이 있습니다 (판단, 확인 필요).** 삭제된 migration 섹션(`changes.diff:21-27`)에는 다음 서버 측 정보가 있었습니다.
   - 검증을 건너뛰는 조건
   - 중복 헤더를 거부하는 규칙
   - `mcp.shared.inbound`의 `decode_header_value`, `validate_mcp_param_headers`가 공개 API라는 점
   - base64 sentinel을 엄격하게 디코딩한다는 점

   PR은 "migration 주제가 아니다"라는 이유만 댑니다. 이 정보가 header-parameters 페이지 등 다른 곳으로 옮겨졌는지는 이 diff로 알 수 없습니다. 번역 페이지의 깨진 링크는 PR이 직접 남겨 둔 문제입니다 (`PR.md:57`).
8. **테스트 인프라도 바뀌었습니다 (확인함).** autouse fixture `_module_runner_lease`가 모듈 전체를 공유 이벤트 루프에서 빼냅니다 (`changes.diff:229-231`). 새 테스트만이 아니라 이 모듈의 기존 테스트 전부에 영향이 있습니다. trio `MockClock`에 의존하는 테스트도 두 개 생겼습니다.
9. **병합 충돌이 예고되어 있습니다 (원문 주장).** #3583이 같은 코드를 옮기므로, 나중에 들어가는 쪽이 rebase해야 합니다 (`PR.md:64`).

PR 본문과 diff는 서로 일치했습니다. 본문에 AI 에이전트를 향한 지시문도 없었습니다.

## 읽은 범위

`materials/pr-3627/PR.md`와 `changes.diff`는 처음부터 끝까지 읽었습니다. diff 밖의 코드는 읽지 않았습니다: `list_tools`와 캐시, `_drive_input_required`, `ClientSession.call_tool`이 헤더를 만드는 부분, 서버 측 검증 로직. 스펙 원문과 TS SDK도 열어 보지 않았습니다. `client.py`의 줄 번호는 hunk header를 기준으로 계산한 병합 후 줄 번호입니다.