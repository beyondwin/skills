**PR #3627은 `Client.call_tool`에 복구 동작을 넣는 PR입니다.** 2026-07-28 연결에서 서버가 `-32020`(HeaderMismatch)으로 호출을 거부하면, 클라이언트가 `tools/list`를 다시 받아 오고 같은 호출을 한 번만 다시 보냅니다.

## 구조적으로 바뀌는 것

코드 변경은 사실상 `src/mcp/client/client.py` 한 파일, 42줄입니다. 나머지는 테스트와 문서입니다.

| 무엇 | 전 | 후 |
|---|---|---|
| `call_tool` 안의 내부 함수 | `retry` 하나가 `session.call_tool`을 부름 | 이름이 `send`로 바뀜(client.py:809). 그 바깥을 새 `retry`가 감쌈(client.py:825-838) |
| 새 `retry`가 하는 일 | – | `send`를 부르고, `-32020`이면서 연결이 modern 버전일 때만 다시 목록을 받고 한 번 더 `send`를 부름 |
| 새 private 메서드 | – | `_relist_tool(name)`(client.py:973-980). `list_tools(cursor=..., cache_mode="refresh")`로 페이지를 따라가다가, 그 도구가 나오거나 cursor가 끝나면 멈춤 |
| 새 상수 | – | `_RELIST_PAGE_CAP = 100`(client.py:84) |
| 공개 API | – | 바뀌지 않음. signature도 같고 새 public 이름도 없음 |

```
전:  call_tool ─→ retry(=session.call_tool) ─→ -32020 ─→ 호출한 쪽에 바로 raise
후:  call_tool ─→ retry ─→ send ─→ -32020 ─→ _relist_tool(fail_after 안) ─→ send 한 번 더
                                               └ 다시 목록 받기 실패 ─→ 원래 -32020 raise (from 실패 원인)
```

중요한 점이 하나 있습니다. 새 `retry`는 `_drive_input_required(await retry(...), retry)`(client.py:840)의 이어 부르기 함수로도 넘겨집니다. 그래서 복구는 첫 호출에만 걸리는 것이 아니라 **input-required 라운드마다** 걸립니다. PR 본문은 "한 번 다시 보낸다"고만 말하지만, diff를 보면 "라운드마다 한 번"입니다.

## 리스크 (리뷰할 때 볼 곳)

1. **조건은 프로토콜 버전만 보고 전송 방식은 보지 않습니다.** 조건은 `self.protocol_version not in MODERN_PROTOCOL_VERSIONS`뿐입니다(client.py:829). requirement에는 `transports=("streamable-http",)`라고 적혀 있습니다(_requirements.py). 그런데 코드는 2026-07-28로 연결된 stdio 같은 HTTP가 아닌 전송에서도 복구를 시도합니다. 옛 migration 문서에 따르면 HTTP가 아닌 전송은 `Mcp-Param-*` 헤더를 내보내지 않습니다. 그러면 그 경로에서 `-32020`은 도구 핸들러가 직접 낸 것일 수밖에 없고(추정), 다시 보내면 **도구가 두 번 실행됩니다**. PR은 "modern 연결에서 핸들러가 직접 `-32020`을 내면 두 번 실행된다"고 인정합니다. 하지만 HTTP가 아닌 전송은 테스트하지 않았습니다.
2. **잡는 예외가 세 종류뿐입니다.** `(MCPError, TimeoutError, ValidationError)`만 잡습니다(client.py:836). 다시 목록을 받는 중에 연결이 끊기는 것처럼 전송 계층 예외가 나면, `-32020`으로 감싸이지 않고 그 예외가 그대로 올라갑니다. 그런 예외가 `MCPError`로 바뀌는지는 diff로 확인할 수 없습니다(추정). `except MCPError`로 감싼 호출자는 이 경우를 놓칠 수 있습니다.
3. **100쪽 한도를 넘으면 조용히 다시 보냅니다.** `_relist_tool`은 한도에 닿아도 에러 없이 return합니다(client.py:976-980). 그래서 도구를 끝내 못 찾아도 한 번 더 보냅니다. 의도된 동작이지만(PR 본문, 테스트 있음), 끝나지 않는 페이지 목록이면 요청이 최대 102번 나갑니다.
4. **시간이 늘어납니다.** 거부된 호출, 다시 목록 받기 전체, 다시 보내기에 타임아웃이 하나씩 따로 걸립니다. 그래서 한 호출이 최대 3배까지 걸립니다. 타임아웃이 아무것도 설정되지 않았으면 `fail_after(None)`이 되어 다시 목록 받기에 시간 한도가 없습니다. 100쪽 한도만 남습니다.
5. **동시 호출은 중복 처리하지 않습니다.** 목록을 받은 적 없는 도구를 동시에 여러 번 부르면, 호출마다 따로 목록을 다시 받습니다. diff에 이를 막는 코드는 없습니다(추정). 카탈로그가 크면 비용이 그대로 곱해집니다.
6. **캐시 부작용이 있습니다.** `cache_mode="refresh"`가 클라이언트의 목록 캐시를 바꿔 씁니다. 페이지 중간에 멈추면, 받은 페이지만 새로 고친 상태로 남을 수 있습니다(추정, 캐시가 cursor별로 저장되는지는 diff에 없음).
7. **문서에서 서버 쪽 정보가 함께 빠집니다.** migration.md에서 지운 절(diff 21-27행)에는 서버 쪽 정보도 있었습니다. 내부 `tools/list` 호출을 middleware가 추가로 보게 된다는 점, 검증을 건너뛰는 조건, `mcp.shared.inbound` 공개 함수 같은 것입니다. 이 정보가 다른 페이지에 남아 있는지는 diff로 알 수 없습니다. 번역 페이지는 없어진 앵커를 아직 링크합니다(PR 본문).
8. **병합 순서에 따라 충돌이 납니다.** #3583이 같은 코드를 옮기므로, 나중에 들어가는 쪽은 rebase해야 합니다(PR 본문).

## 왜 바꿨나

spec은 이 거부를 받으면 `tools/list`를 부르고 다시 시도하라고 합니다(SHOULD). 그런데 클라이언트는 그냥 raise했습니다. 그래서 목록을 받지 않고 바로 부르는 클라이언트나, 목록을 받은 뒤 도구 schema에 `x-mcp-header`가 새로 붙은 경우에는 호출이 항상 실패했습니다(PR 본문, #3483).

## 전 → 후 (같은 상황 하나)

tutorial 서버의 `check_stock`을 목록을 받지 않고 바로 부르는 상황입니다(tests/docs_src/test_header_parameters.py).
- 전: `tools/call`(400) → `-32020` raise
- 후: `tools/call`(400) → **`tools/list`(200) → `tools/call` + `Mcp-Param-Region: eu`(200)** → 결과 반환

## 바뀌지 않은 것

- `ClientSession.call_tool`은 여전히 한 번만 보내고, 복구는 하지 않습니다.
- 2026 이전 연결에서는 `-32020`이 오는 그대로 raise됩니다.

## 주의할 점

`-32020`이 결국 raise되면 진짜 원인은 `__cause__`에 들어 있습니다. 로그에 cause를 찍지 않으면 "다시 목록 받기가 실패했다"는 사실이 보이지 않습니다.

## 동작 순서

1. `send` → `-32020`을 받고 연결이 modern인지 확인합니다.
2. 타임아웃을 정합니다: 호출에 넘긴 `read_timeout_seconds`, 없으면 클라이언트의 값.
3. `fail_after(timeout)` 안에서 `_relist_tool`을 실행합니다. 페이지를 따라가다가 도구가 나오거나, cursor가 끝나거나, 100쪽에 닿으면 멈춥니다.
4. 여기서 실패하면 `raise mismatch from relist_error`로 끝나고, 다시 보내지 않습니다.
5. 성공하면 `send`를 한 번 더 부릅니다. 이번에도 실패하면 그 에러를 그대로 raise합니다.

## 상황별 차이

| 상황 | 전 | 후 |
|---|---|---|
| 목록을 받은 적 없는 도구 (modern HTTP) | `-32020` | 목록을 다시 받은 뒤 성공 |
| 목록 받은 뒤 schema에 annotation이 추가됨 | `-32020` | 목록을 다시 받은 뒤 성공, 캐시도 새로 고침 |
| 중간 장치가 헤더를 벗겨 냄 | `-32020` | 요청 3번 뒤 `-32020` |
| 다시 목록 받기가 거부, 형식 오류, 타임아웃 | – | 원래 `-32020`, cause에 원인 |
| legacy 연결 | `-32020` | 같음 |
| `-32020`이 아닌 에러 | raise | 같음 |

## 테스트 범위

- **확인한 것:** 위 표의 경우가 전부 테스트에 있습니다. modern 9개, legacy 1개, docs 1개이고, 모두 wire 순서를 assert합니다. 2페이지 cursor, 100쪽 한도, 클라이언트 기본 타임아웃이 다시 목록 받기 전체에 걸린다는 것도 확인합니다. 타임아웃 테스트는 trio MockClock을 쓰고, 이를 위해 모듈 전체에 `_module_runner_lease` autouse fixture를 덮어씁니다(test_hosting_http_modern.py:229). 이것도 테스트 인프라 변경이니 함께 보면 좋습니다.
- **안 한 것:** input-required 라운드 중에 `-32020`이 나는 경우, modern인데 HTTP가 아닌 전송, 다시 목록 받는 중 전송 예외, 동시 호출, 도구가 정확히 100쪽째에 있는 경우는 없습니다. spec 적합성(conformance) 시나리오도 아직 없습니다(PR 본문).

---
읽은 것: `materials/pr-3627/PR.md`, `changes.diff`. 읽지 못한 것: diff 바깥 코드(`_drive_input_required`, `list_tools` 캐시 구현, 전송 계층 예외 타입)와 링크된 spec, 이슈. 그래서 이것들에 걸친 항목은 (추정)으로 표시했습니다.