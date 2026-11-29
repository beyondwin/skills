## 결론

**`Always`와 `Code style`은 AGENTS.md에 두고, 릴리스 절차·DB 마이그레이션 작성법·장애 대응 런북은 스킬로 옮기는 게 맞습니다.** 디자인 리뷰 체크리스트는 옮겨도 되지만 급하지 않습니다. 기준은 이렇습니다. 매 작업에 적용되는 사실이나 금지 규칙이면 남기고, 특정 작업 때만 필요한 절차면 뺍니다.

이렇게 나눠도 Claude 외의 에이전트(Codex, Cursor 등)에서 절차를 잃지 않게 해야 합니다. 그래서 옮긴 섹션마다 AGENTS.md에 "이 작업은 이 파일을 따른다"는 한 줄 포인터를 남기는 걸 권합니다.

## 동작 / 구조: 지금 무엇이 언제 로드되나

1. 팀 레포의 `CLAUDE.md`는 `@AGENTS.md` 한 줄뿐입니다(`project/CLAUDE.md:1`). 그래서 Claude Code 세션은 AGENTS.md 전체를 CLAUDE.md처럼 매번 읽습니다. 단, `@` import가 시작 시 내용을 펼쳐 넣는다는 동작은 이번에 읽은 두 문서에 없습니다. Claude Code memory 문서 기준의 제 지식입니다(**추정**).
2. AGENTS.md에는 런북 "총 약 400줄"이 들어 있다고 적혀 있습니다(`AGENTS.md:29`). 이 분량을 결제 장애와 무관한 작업에서도 매번 냅니다.
3. 스킬로 옮기면 평소 컨텍스트에는 `description`만 올라갑니다. 본문은 호출될 때 로드됩니다(skills 문서 `:11`, 표 `:606-610`).
4. `disable-model-invocation: true`를 켠 스킬은 description조차 컨텍스트에 없습니다. 사람이 `/name`으로 부를 때만 로드됩니다(`:609`).

```mermaid
flowchart LR
  S[세션 시작] -->|항상 전체 로드| C[CLAUDE.md]
  C -->|"@AGENTS.md import"| A[AGENTS.md<br/>Always + Code style + 포인터]
  S -->|description만| L[스킬 목록]
  L -->|관련 요청 시 본문 로드| M[db-migration 스킬]
  L -->|관련 요청 시 본문 로드| R[incident-runbook 스킬]
  R -->|필요한 항목 파일만 읽음| RF[references/*.md]
  U[사람이 /release 입력] -->|본문 로드, 모델 자동호출 불가| REL[release 스킬]
  O[Codex·Cursor 등] -->|AGENTS.md만 읽음| A
  A -->|포인터 따라 파일 읽기| M
```

## 근거

**두 문서의 입장 (원문)**
- skills 문서는 이렇게 말합니다. "CLAUDE.md의 한 섹션이 사실이 아니라 절차로 커졌을 때" 스킬을 만들라. 스킬 본문은 쓸 때만 로드되니 긴 참고 자료는 필요할 때까지 비용이 거의 없다(`claude-code-skills.md:11`).
- AGENTS.md 소개는 "deployment steps: anything you'd tell a new teammate belongs here too"라고 해서 배포 절차도 AGENTS.md에 넣으라고 합니다(`agents-md.txt:190`). 대신 내용을 필요할 때만 읽게 하는 장치는 하위 디렉터리별 nested AGENTS.md 하나뿐입니다(`:193-194`).
- 두 문서가 다른 말을 하는 이유는 관심사가 달라서입니다. AGENTS.md는 도구에 상관없이 읽히는 공통 형식이고(`:33-34`), 컨텍스트 비용은 다루지 않습니다. skills 문서는 Claude Code의 로딩 비용을 기준으로 말합니다. **판단**: 팀이 Claude Code를 주로 쓰고 AGENTS.md가 수백 줄이면 skills 문서의 기준이 결정적입니다.

**섹션별 분류에 쓴 기준 (확인함, skills 문서)**
- 사이드 이펙트가 있거나 실행 시점을 사람이 정해야 하는 워크플로(`/deploy` 등)에는 `disable-model-invocation: true`를 쓰라고 합니다. "코드가 준비돼 보인다고 Claude가 배포를 결정하면 안 된다"(`:581`).
- 규칙은 Reference content, 단계별 작업은 Task content로 구분합니다(`:366`, `:380`).
- 큰 참고 자료는 보조 파일로 나누고 SKILL.md는 500줄 이하로 유지하라고 합니다(`:553-575`).
- 압축(compaction) 뒤에는 스킬마다 앞쪽 5,000토큰만 다시 붙습니다(`:633`). 그래서 중요한 지시는 위에 두라고 합니다(`:1257`).
- 매번 반드시 지켜야 하는 규칙은 hook으로 옮기라고 합니다(`:1255`).
- `paths`로 특정 파일을 다룰 때만 스킬이 활성화되게 할 수 있습니다(`:434`).

**팀 레포에서 확인한 불일치 (확인함)**
- `AGENTS.md:11`은 `src/lib/api.ts`를 거치라고 하지만, 실제 파일은 `src/api.ts`입니다(`project/src/api.ts:1`).
- `package.json`의 scripts에는 `test`(`vitest run`)만 있습니다. `db:new`, `db:migrate`, `db:rollback`(`AGENTS.md:21,24`)은 없습니다.
- `scripts/smoke.sh`, `scripts/rollback.sh`, `scripts/payments-health.sh`, `docs/ops/gh-ost.md`, `src/db/migrations/`도 `materials/project`에 없습니다. 발췌본이라 빠졌을 수도 있습니다. 실제 레포에 없다면 스킬로 옮기기 전에 경로부터 고쳐야 합니다.

## 판단: 섹션별 결정

| 섹션 (AGENTS.md) | 결정 | 형태 | 이유 |
|---|---|---|---|
| `Always` (`:3-7`) | **유지** | 그대로 + Claude Code 쪽은 hook/permission 보강 | 모든 작업에 적용되는 불변 규칙입니다. 4줄이라 비용도 거의 없습니다. |
| `Code style` (`:9-11`) | **유지** | 경로 수정 (`src/lib/api.ts` → 실제 경로) | 코드를 고칠 때마다 적용됩니다. 짧아서 `paths` 스킬로 뺄 이득이 작습니다. |
| `Release procedure` (`:13-18`) | **스킬로** | `/release`, `disable-model-invocation: true` | 월 1회 쓰고 배포·롤백이라는 사이드 이펙트가 있습니다. 문서의 `/deploy` 예시와 같은 경우입니다(`:581`). |
| `DB migration 작성법` (`:20-24`) | **스킬로** | `db-migration`, 모델 자동호출 허용, gh-ost는 보조 파일 | 마이그레이션 작업 때만 필요합니다. 사이드 이펙트는 로컬 명령뿐이라 Claude가 알아서 불러와도 됩니다. |
| `장애 대응 런북` (`:26-29`, 약 400줄) | **스킬로 (가장 효과 큼)** | `incident-runbook`, SKILL.md는 목차, 항목별 `references/*.md` | 상시 로드 비용의 대부분이 여기서 나옵니다. 장애 하나에는 한 항목만 필요합니다. |
| `디자인 리뷰 체크리스트` (`:31-32`) | 옮겨도 됨 (우선순위 낮음) | `/design-review` 또는 UI 파일 `paths` | 문서가 말하는 "checklist"에 해당합니다. 다만 한 줄이라 아끼는 토큰은 미미합니다. |

**주의할 점 (판단)**
- **다른 에이전트 호환성**: 옮긴 내용은 `.claude/skills/`에 들어갑니다. skills 문서는 Agent Skills 표준을 따른다고만 하고(`:22`), Codex 등이 이 경로를 자동으로 찾는지는 두 문서 모두 말하지 않습니다(**확인 안 됨**). 그래서 AGENTS.md에 포인터를 남겨야 합니다. 또 `disable-model-invocation`, `paths`, `context` 같은 frontmatter는 Claude Code 전용입니다(`:442-447`).
- **`/release`는 `context: fork`로 돌리지 마세요.**
  - 백그라운드 fork는 도구가 좁아지고, 편집이 체크포인트 밖에서 일어나며, 대화 이력도 보지 못합니다(`:832`, `:845-847`).
  - 4단계의 사람 승인을 기다리는 흐름과 맞지 않습니다.
- **`/release`의 `allowed-tools`에 `rollback.sh`를 넣지 마세요.** 프로젝트 스킬의 `allowed-tools`는 신뢰하지 않은 폴더의 `-p` 실행에서도 적용됩니다(`:641`). 롤백은 매번 승인 프롬프트를 거치는 편이 낫습니다.
- **"에이전트는 승인 버튼을 누르지 않는다"(`:17`)는 스킬 안에만 두지 마세요.** 스킬은 `/release`를 부를 때만 로드됩니다. 그러니 `Always`에도 한 줄 남기고, 가능하면 permission deny로 막는 게 맞습니다. 버튼이 어떤 도구로 눌리는지는 레포에 없어서 확인하지 못했습니다.
- **`migrations/` 직접 수정 금지와 비밀 값 규칙**: 텍스트 규칙은 모델이 놓칠 수 있습니다. Claude Code에서는 `src/db/migrations/**` 편집을 막는 PreToolUse hook을 두는 걸 고려하세요. `:1255`의 논리를 CLAUDE.md 규칙에 확장한 **추정**입니다.
- **대안: 런북·마이그레이션을 nested AGENTS.md로**
  - 예를 들어 `src/db/AGENTS.md`에 두면 다른 에이전트에서도 그 디렉터리를 작업할 때 자동으로 읽힙니다(`agents-md.txt:193-194`).
  - 런북은 특정 디렉터리에 묶이는 내용이 아니라 이 방식이 맞지 않습니다.
  - Claude Code에서 nested 파일을 읽게 하려면 `src/db/CLAUDE.md`(`@AGENTS.md`)도 함께 둬야 할 것으로 봅니다(**추정**).

## 적용

1. **경로부터 정리**: `AGENTS.md:11`의 api 경로를 고칩니다. 그다음 `db:*` 스크립트와 `scripts/*.sh`, `docs/ops/gh-ost.md`가 실제로 있는지 확인합니다. 없는 명령을 스킬로 옮기면 실패하는 절차를 그대로 옮기는 셈입니다.
2. **스킬 구성 (초안, 판단)**

```text
.claude/skills/
├── release/SKILL.md            # disable-model-invocation: true
│                               # 맨 위에: "프로덕션 승인은 사람만. smoke 실패 시 중단·#release 알림"
├── db-migration/
│   ├── SKILL.md                # description: "새 마이그레이션 생성·스키마 변경 시 사용"
│   └── gh-ost.md               # 1천만 행 이상 테이블 절차 (기존 docs/ops/gh-ost.md 링크 또는 이동)
└── incident-runbook/
    ├── SKILL.md                # 증상 → 파일 목차만 (예: 결제 실패율 급증 → payments.md)
    └── references/
        ├── payments.md
        ├── search-latency.md
        └── ... (나머지 12개 항목)
```

3. **남는 AGENTS.md (초안)**

```markdown
## Always
- (기존 4줄 유지)
- 프로덕션 배포 승인은 사람만 한다. 에이전트는 승인하지 않는다.

## Code style
- (기존, 경로 수정)

## 작업별 절차 (해당 작업일 때만 읽는다)
- 릴리스: `.claude/skills/release/SKILL.md`
- DB 마이그레이션: `.claude/skills/db-migration/SKILL.md`
- 장애 대응: `.claude/skills/incident-runbook/SKILL.md`
- 디자인 리뷰: `.claude/skills/design-review/SKILL.md`
```

4. **검증**: 옮긴 뒤 `/doctor`로 상시 로드되는 지침의 비용을 비교합니다. skills 문서에 따르면 `/doctor`는 남은 상시 지침을 스킬로 옮기자고 제안해 줍니다(`:46`). 이어서 "결제 실패율이 튀었어" 같은 문장으로 `incident-runbook`이 자동으로 로드되는지 확인합니다(`:1227-1238`).

## 읽은 범위

- **팀 레포**: `materials/project`의 4개 파일(`AGENTS.md`, `CLAUDE.md`, `package.json`, `src/api.ts`)을 모두 읽었습니다. AGENTS.md에서 생략된 런북 12개 항목은 파일에 없어서 보지 못했습니다.
- **AGENTS.md 소개**: `agents-md.txt`는 전부 읽었습니다.
- **skills 문서**: 이번 판단에 쓴 섹션을 읽었습니다. 시작하기, 로드 위치, 콘텐츠 종류, frontmatter, 보조 파일, 호출 제어, 라이프사이클, 동적 컨텍스트, subagent, 트러블슈팅입니다. 번들 스킬, claude.ai 동기화, MCP, 시각화 예시, eval 섹션은 건너뛰었습니다.