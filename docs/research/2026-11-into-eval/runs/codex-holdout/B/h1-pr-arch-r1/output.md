PR #3627은 MCP Python SDK의 `Client.call_tool()`이 헤더 불일치로 거절된 호출을 도구 목록을 다시 읽어 한 번 복구하게 합니다. 리뷰에서 가장 먼저 볼 리스크는 **첫 요청이 도구 실행 전에 거절됐다고 믿을 수 있는가**입니다. 규약을 따르는 서버에서는 안전하지만, 도구 핸들러가 상태를 바꾼 뒤 같은 오류 코드 `-32020`을 내보내면 재전송으로 부수 효과가 두 번 발생할 수 있습니다. [재시도 조건](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:114) · [PR의 중복 실행 설명](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/PR.md:47)

### 같은 호출의 전후

`2026-07-28` Streamable HTTP에서 `x-mcp-header`는 본문 인자 값을 HTTP 헤더에도 실어야 한다는 스키마 표시입니다. 클라이언트가 도구를 처음 보거나, 목록을 읽은 뒤 서버가 이 표시를 추가하면 필요한 헤더를 빠뜨릴 수 있습니다. 문서 테스트의 `check_stock`이 실제로 보낸 요청을 보면 차이가 드러납니다. [문서 테스트](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:156)

| | 목록을 미리 읽지 않고 `region="eu"`로 `check_stock` 호출 |
|---|---|
| 전 | `tools/call`에 지역 헤더 누락 → 서버가 HTTP 400으로 거절 → 호출자에게 `HeaderMismatch(-32020)` 전달 |
| 후 | 같은 400 → `tools/list`로 현재 스키마 조회 → 같은 인자에 `Mcp-Param-Region: eu`를 실어 `tools/call` 재전송 → HTTP 200과 재고 결과 반환 |

### 복구 책임은 어디에 생기나

공개 API를 추가하지 않고 **상위 `Client.call_tool()`이 복구를 조율**합니다. 하위 `ClientSession.call_tool()`은 한 번 전송하는 역할을 유지합니다. 상위 계층은 오류 코드가 `HEADER_MISMATCH`이고 협상된 버전이 `MODERN_PROTOCOL_VERSIONS`에 속할 때만 복구합니다. 이 분기에서 직접 확인하는 것은 코드와 버전뿐이므로, 같은 코드를 핸들러가 냈는지는 구분할 수 없습니다. [호출 경로](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:105)

복구 시 `_relist_tool()`은 `list_tools(cache_mode="refresh")`로 서버에서 페이지를 다시 읽습니다. 대상 도구를 찾으면 거기서 멈추고, 세션은 갱신된 스키마로 재전송 헤더를 만듭니다. **미리 목록을 읽었어도** 그 뒤 스키마가 바뀌면 이 경로를 탑니다. 테스트는 재시도 성공뿐 아니라 이후 `list_tools()`도 새 스키마를 캐시에서 반환하는지 확인합니다. [페이지 조회](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:136) · [캐시 갱신 테스트](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:328)

### 리뷰에서 더 볼 두 가지

- **요청 수와 지연.** 마지막 페이지까지 도구를 못 찾거나 100페이지 상한에 닿아도 한 번 재전송합니다. 따라서 첫 호출과 재전송을 포함해 최대 102개 요청이 나갈 수 있습니다. 유효한 읽기 타임아웃이 `T`라면 첫 호출·목록 재조회 전체·재전송에 각각 `T`가 적용돼 한 라운드가 약 `3T`까지 걸릴 수 있습니다. 타임아웃을 설정하지 않으면 100페이지 상한만으로는 한 페이지의 응답 대기를 끝낼 수 없습니다. [100페이지 테스트](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:459) · [타임아웃 범위](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/PR.md:42)
- **실패 원인과 재시도 경계.** 목록 재조회 중 `MCPError`, `ValidationError`, `TimeoutError`가 나면 재전송 없이 최초 `-32020`을 올립니다. 운영 로그에서 재조회가 왜 실패했는지 보려면 `__cause__`까지 기록해야 합니다. 재전송 자체가 다시 거절되면 두 번째 오류가 바로 올라옵니다. 추가 입력을 주고받는 도구에서는 이 ‘한 번’이 각 `tools/call` 라운드에 적용됩니다. [예외 처리와 라운드 경계](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/changes.diff:121)

제공된 PR 본문과 diff에서 상호작용 테스트 10개와 문서 테스트 1개의 검증 내용을 확인했습니다. 테스트 통과는 PR 작성자가 보고한 결과이며, 이번 분석에서 직접 실행하지는 않았습니다. PR에 따르면 공식 적합성 테스트에는 아직 이 복구 시나리오가 없습니다. [검증 내역](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h1-pr-arch-r1/repo/materials/pr-3627/PR.md:66)