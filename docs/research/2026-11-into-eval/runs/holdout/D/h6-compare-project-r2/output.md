## 결론

**판단:** 항상 지켜야 하는 짧은 규칙인 `## Always`와 `## Code style`은 AGENTS.md에 그대로 둡니다. 특정 작업을 할 때만 필요한 긴 절차는 스킬로 옮깁니다. 릴리스 절차, DB migration 작성법, 장애 대응 런북(약 400줄)이 여기에 해당하고, 이 중 런북을 옮기는 효과가 가장 큽니다. 디자인 체크리스트는 한 줄이라 지금은 그대로 둬도 됩니다.

다만 절차를 스킬로 옮기더라도 그 안의 금지 규칙은 AGENTS.md에 한 줄씩 남겨야 합니다. "프로덕션 승인 버튼을 누르지 않는다", "기존 migration 파일을 수정하지 않는다" 같은 규칙입니다. 스킬은 불러왔을 때만 보이기 때문입니다.

## 동작 / 구조: 지금과 옮긴 뒤의 로딩 차이

1. 지금 `CLAUDE.md`는 `@AGENTS.md` 한 줄입니다(`project/CLAUDE.md:1`). **추정:** `@` import 문법은 이번 자료에 설명이 없어서, Claude Code memory 문서에 대한 제 기존 지식으로 판단했습니다. 그렇다면 Claude Code는 런북 400줄을 포함한 AGENTS.md 전체를 매 세션 항상 컨텍스트에 싣습니다.
2. 스킬은 세션 시작 시 `description`만 목록에 올라가고, 본문은 호출될 때 로드됩니다(**확인함**, `claude-code-skills.md:11`, `:606-610` 표).
3. `disable-model-invocation: true`를 켠 스킬은 description도 컨텍스트에 올라가지 않습니다. 사용자가 `/name`을 입력해야만 실행됩니다(**확인함**, `:609`, `:602`).
4. 스킬이 한 번 로드되면 본문은 이후 턴에도 남아 있습니다. compaction이 일어나면 스킬마다 앞쪽 5,000토큰만 다시 붙습니다(**확인함**, `:629`, `:633`).

```mermaid
flowchart LR
  A[세션 시작] -->|"@AGENTS.md import (추정)"| B[AGENTS.md 전체<br/>Always + Style + 릴리스 + 마이그레이션 + 런북 400줄]
  A -->|description만| C[스킬 목록<br/>db-migration, incident-runbook]
  A -.->|아무것도 안 올림| D[release 스킬<br/>disable-model-invocation]
  U[사용자: '결제 실패율 급증'] -->|description 매칭| C
  C -->|본문 로드| E[SKILL.md + 해당 런북 파일]
  U2[사용자: /release] -->|직접 호출| D
```

## 근거: 두 문서가 각각 말하는 것

| 기준 | AGENTS.md 소개 (`agents-md.txt`) | 스킬 문서 (`claude-code-skills.md`) |
| --- | --- | --- |
| 무엇을 넣나 | "deployment steps: anything you'd tell a new teammate belongs here too" (`:190`) | "a section of CLAUDE.md has grown into a procedure rather than a fact"면 스킬로 (`:11`) |
| 지연 로딩 | 없음. 디렉터리별 nested AGENTS.md만 있음 (`:193-194`) | 본문은 쓸 때만 로드 (`:11`, `:614`) |
| 호출 통제 | 없음 | `disable-model-invocation`, `user-invocable` (`:579-610`) |
| 여러 도구 호환 | Codex, Cursor, Gemini CLI 등 다수 에이전트가 읽음 (`:33-112`, 원문 주장) | Agent Skills 표준을 따름 (`:22`). 위치는 `.claude/skills/` (`:164`) |
| 반드시 지켜야 할 규칙 | 언급 없음 | 스킬이 아니라 hook으로 옮기라고 함 (`:1255`) |

두 문서가 갈리는 지점은 "배포 절차를 어디에 두느냐"입니다. AGENTS.md 쪽은 다 넣으라고 하고, 스킬 문서는 절차라면 빼라고 합니다. 이 판단에서 가장 크게 작용한 기준은 **로딩 비용**과 **부작용이 있는 작업의 호출 통제**입니다. AGENTS.md에는 이 둘을 다루는 장치가 없습니다.

## 판단: 섹션별 결정

| 섹션 (`project/AGENTS.md`) | 결정 | 이유 |
| --- | --- | --- |
| Always (`:3-7`) | **유지** | 모든 작업에 적용되는 짧은 사실입니다. migration 수정 금지와 비밀값 규칙은 hook으로 강제하는 것도 고려할 만합니다(`:1255`, 판단). |
| Code style (`:9-11`) | **유지** | 코드를 고칠 때마다 적용됩니다. 소개 문서 예시에서도 Code style은 AGENTS.md 본문에 있습니다(`agents-md.txt:21-24`). |
| Release procedure (`:13-18`) | **스킬 `release`**, `disable-model-invocation: true` | 배포와 롤백은 부작용이 있는 작업이고, 문서가 이런 작업에는 이 설정을 쓰라고 합니다(`:581`, "You don't want Claude deciding to deploy"). 4번 "에이전트는 승인 버튼을 누르지 않는다"는 AGENTS.md Always에도 남깁니다. |
| DB migration 작성법 (`:20-24`) | **스킬 `db-migration`**, 모델 호출 허용 | 마이그레이션을 쓸 때만 필요한 절차입니다. Claude가 스스로 불러올 수 있어야 하므로 기본 설정이 맞습니다. `docs/ops/gh-ost.md`는 스킬의 보조 파일로 연결합니다(`:551-571`). |
| 장애 대응 런북 (`:26-29`, 약 400줄) | **스킬 `incident-runbook`**, 장애 유형별 파일로 분리 | 크기가 가장 크고 필요한 경우는 드뭅니다. SKILL.md는 목차만 두고 `payments.md`, `search.md`처럼 나눕니다. 문서는 SKILL.md를 500줄 아래로 유지하라고 하고(`:575`), compaction 때 앞쪽 5,000토큰만 남는다는 점(`:633`)도 분리하는 이유가 됩니다. |
| 디자인 리뷰 체크리스트 (`:31-32`) | **당분간 유지** | 한 줄이라 비용이 거의 없습니다. 항목이 늘거나 "디자인 리뷰해줘"가 반복되는 요청이 되면 스킬로 옮깁니다(판단). |

**주의할 점 (판단):**
- **다른 에이전트와의 호환성.** 팀에서 Codex나 Cursor 같은 다른 에이전트도 쓴다면, AGENTS.md에서 내용을 빼는 순간 그 도구들은 해당 절차를 보지 못할 수 있습니다. `.claude/skills/`를 다른 도구가 읽는지는 이번 자료로 확인되지 않습니다. 그래서 AGENTS.md에 "릴리스 절차: `.claude/skills/release/SKILL.md`"처럼 위치를 가리키는 한 줄을 남기는 것을 권합니다.
- **런북 스킬의 호출 방식.** 모델 호출을 허용하면 "결제 실패율 급증" 같은 말에 Claude가 스킬을 자동으로 불러옵니다. 대신 노드 추가 요청이나 rollback처럼 부작용이 있는 단계는 본문에 "사람 확인 후"라고 명시해야 합니다. 정반대로 막아야 하는 것은 release 쪽입니다.
- **`allowed-tools`.** release 스킬에 `Bash(scripts/rollback.sh *)` 같은 사전 승인을 넣으면 확인 프롬프트 없이 실행됩니다(`:639-641`). 롤백 스크립트는 넣지 않는 편이 안전합니다.
- **`context: fork`는 release에 쓰지 않습니다.** fork된 스킬은 기본적으로 백그라운드 서브에이전트로 돌고 도구도 좁아집니다(`:834`, `:845`). 사람 승인이 끼어드는 절차와는 맞지 않습니다.

**자료와 실제 레포가 맞지 않는 부분 (확인함):** 스킬로 옮기기 전에 먼저 정리할 것들입니다.
- AGENTS.md는 `src/lib/api.ts`를 거치라고 하지만(`:11`), 실제 파일은 `src/api.ts`입니다.
- `package.json`에는 `test` 스크립트만 있습니다. `db:new`, `db:migrate`, `db:rollback`이 없고, changeset 의존성도 없습니다.
- `scripts/`와 `docs/ops/gh-ost.md`는 받은 자료 안에 없습니다. 원래 레포에는 있는데 자료에서 빠진 것일 수도 있습니다.

## 적용 순서

1. `.claude/skills/release/SKILL.md`를 만듭니다. frontmatter는 `description: 월간 릴리스 절차`, `disable-model-invocation: true`이고, 본문은 기존 1~5단계를 그대로 옮깁니다.
2. `.claude/skills/db-migration/SKILL.md`를 만듭니다. description에 "마이그레이션, migration, 스키마 변경, `pnpm db:new`" 같은 키워드를 넣고, gh-ost 문서로 가는 링크를 둡니다.
3. `.claude/skills/incident-runbook/`을 만듭니다. `SKILL.md`에는 증상과 파일을 연결하는 목차만 두고, `references/<장애유형>.md`로 400줄을 나눕니다. 가장 중요한 "5분 내 #incident 공유" 같은 규칙은 SKILL.md 위쪽에 둡니다.
4. AGENTS.md에는 Always, Code style, 디자인 체크리스트와 함께 "에이전트는 프로덕션 승인을 누르지 않는다" 한 줄, 그리고 각 스킬 위치를 가리키는 줄을 남깁니다.
5. 옮긴 뒤 `/doctor prompt-audit`으로 지침 간 충돌을 점검합니다. 문서상 v2.1.283 이상이 필요합니다(`:52`). `/doctor`도 항상 로드되는 지침을 스킬로 옮기자고 제안해 줍니다(`:46`).

## 읽은 범위

- **읽음:** `project/`의 파일 5개 전부, `agents-md.txt` 전체, `claude-code-skills.md`의 1–669행과 1225–1297행.
- **훑기만 함:** `claude-code-skills.md`의 670–1224행(인자 전달, `!` 주입, 서브에이전트, eval). 이 부분은 grep으로 관련 줄만 확인했습니다.
- **볼 수 없었음:** AGENTS.md에서 생략된 런북 12개 항목은 원문에 없어서 읽지 못했습니다.