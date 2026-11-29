첫 번째 문서는 끝까지, 두 번째 문서는 스킬 로딩 방식 부분을 중심으로 읽었고, 팀 레포 파일도 모두 확인했습니다. 결과를 정리합니다.

## 결론

질문: 우리 `AGENTS.md`의 섹션마다 "항상 로드되는 곳에 둘지, 필요할 때만 로드되는 스킬로 뺄지"를 정하는 것입니다.

- **그대로 둘 것:** `Always`, `Code style`, `디자인 리뷰 체크리스트`입니다. 모두 짧고, 모든 작업에 해당하는 규칙입니다.
- **스킬로 뺄 것:** `Release procedure`, `DB migration 작성법`, `장애 대응 런북`입니다. 셋 다 특정 상황에서만 쓰는 여러 단계짜리 절차입니다. 특히 약 400줄짜리 런북은 지금 매 세션 컨텍스트를 차지하고 있습니다.
- 두 문서는 이 부분에서 입장이 갈립니다. 우리 레포는 `CLAUDE.md`가 `AGENTS.md`를 통째로 import합니다. 그래서 스킬 문서의 기준(로딩 비용, 부작용 통제)을 따르는 쪽을 권합니다.

## 두 문서가 내용을 싣는 방식

1. **AGENTS.md 문서에는 "로딩 비용"이라는 개념이 없습니다.** "deployment steps: anything you'd tell a new teammate belongs here too"라고 해서, 배포 절차까지 AGENTS.md에 넣으라고 권합니다 (`agents-md.txt:190`). 규모가 커지면 디렉터리마다 중첩 AGENTS.md를 두는 방식으로 나눕니다. 이때는 가장 가까운 파일이 우선합니다 (`:194`, `:216`).
2. **우리 레포는 Claude Code 세션마다 AGENTS.md 전체를 싣습니다.** `materials/project/CLAUDE.md:1`이 `@AGENTS.md` 한 줄뿐이기 때문입니다. `@` import가 내용을 그대로 펼쳐 넣는다는 동작은 `배경지식`(Claude Code memory 문서)입니다. 주어진 자료에는 나오지 않습니다.
3. **스킬 문서의 기준은 "사실이냐, 절차냐"입니다.** CLAUDE.md 섹션이 사실이 아니라 절차로 커졌다면 스킬로 만들라고 하고, 스킬 본문은 쓸 때만 로드된다고 설명합니다 (`claude-code-skills.md:11`).
4. **평소에 컨텍스트에 올라가는 것은 description뿐입니다.** 본문은 호출될 때 로드됩니다 (`:606-610` 표). 호출된 본문은 이후 턴에도 대화에 남지만, 파일을 다시 읽지는 않습니다 (`:629`). compaction(대화 요약) 뒤에는 스킬마다 앞부분 5,000 토큰만 다시 붙습니다 (`:633`).
5. **`disable-model-invocation: true`를 주면 Claude가 스스로 호출할 수 없습니다.** 사용자가 `/name`으로 불러야만 실행됩니다. 문서는 `/deploy`처럼 부작용이 있는 작업에 쓰라고 합니다 (`:581`, `:602`).
6. **매번 반드시 지켜야 하는 규칙은 hook으로 옮기라고 합니다** (`:1255`). 텍스트 지시는 모델이 놓칠 수 있다는 전제입니다.

## 섹션별 판단

| 섹션 (`AGENTS.md`) | 판단 | 이유 |
|---|---|---|
| `Always` (3-7행) | **유지** | 모든 작업에 해당하는 짧은 불변 규칙입니다. "마이그레이션 직접 수정 금지"는 마이그레이션 스킬이 트리거되지 않아도 지켜져야 하므로 여기에 남겨야 합니다. |
| `Code style` (9-11행) | **유지, 경로는 수정** | 사실·규칙 성격입니다. 다만 `src/lib/api.ts`는 레포에 없고, 실제 파일은 `src/api.ts`입니다. |
| `Release procedure` (13-18행) | **스킬, `disable-model-invocation: true`** | 월 1회 쓰는 절차이고, 브랜치 생성·배포·`rollback.sh` 같은 부작용이 있습니다. `:581`의 deploy 예시와 같은 경우입니다. |
| `DB migration 작성법` (20-24행) | **스킬, 모델 호출 허용** | 마이그레이션 작업 때만 필요한 절차입니다. Claude가 알아서 불러야 하므로 기본 호출 설정을 그대로 둡니다. 필요하면 `paths`(`:434`)도 씁니다. |
| `장애 대응 런북` (26-29행, 약 400줄) | **스킬 + supporting files** | 비용이 가장 큽니다. 이 400줄이 지금 매 세션 상주합니다. SKILL.md는 목차만 두고, 항목별 파일로 나눕니다 (`:551-575`, "SKILL.md 500줄 이하"). |
| `디자인 리뷰 체크리스트` (31-32행) | **유지** (판단) | 한 줄뿐입니다. 스킬로 빼도 description이 매 턴 목록에 올라가므로 (`:982`) 절약되는 양이 거의 없습니다. 길어지면 그때 분리합니다. |

## 판단

- **다른 에이전트와의 호환성이 가장 큰 트레이드오프입니다.** AGENTS.md는 Codex, Cursor 등 여러 에이전트가 읽습니다 (`agents-md.txt:33-112`). 반면 `.claude/skills/`를 다른 도구가 읽는지는 자료에 없습니다. 스킬 문서는 Agent Skills 오픈 표준을 따른다고만 합니다 (`:22`). 팀이 Claude Code 외의 에이전트도 쓴다면, 절차를 옮긴 뒤 AGENTS.md에 파일 경로 포인터를 한 줄 남기는 것이 안전합니다 (판단).
- **릴리스 4단계의 안전 규칙은 따로 남겨야 합니다.** "에이전트는 승인 버튼을 누르지 않는다"는 스킬 밖에서도 지켜져야 합니다. 누군가 스킬 없이 "배포해줘"라고 할 수 있기 때문입니다. `Always`에 한 줄로 남기기를 권합니다 (판단). 비슷하게 마이그레이션 수정 금지와 비밀 값 규칙은 hook이나 permission deny로 강제하는 것도 고려할 만합니다 (`:1255`의 권고; 구체적인 설정 문법은 `배경지식`).
- **릴리스 스킬에 `context: fork`는 맞지 않습니다** (판단). fork는 대화 이력을 보지 않습니다. 기본으로 백그라운드에서 실행되고, 사용할 수 있는 도구도 줄어듭니다 (`:828`, `:834`, `:845`). 그런데 릴리스는 사람의 승인을 받는 흐름이라 이 조건과 충돌합니다.
- **5단계("배포 후 30분 확인")는 표현을 바꿔야 합니다.** 스킬은 다시 읽히지 않으므로 (`:629`) 일회성 단계가 아니라 "작업 내내 지킬 지시"로 써야 합니다. 1% 기준과 롤백 조건처럼 가장 중요한 내용은 본문 맨 위에 둡니다 (`:1257`).
- **자료와 코드가 어긋나는 곳이 있습니다.** `package.json`에는 `test` 스크립트만 있습니다. 절차에 나오는 `db:new`, `db:migrate`, `db:rollback`, `changeset`은 없습니다. `scripts/*.sh`, `docs/ops/gh-ost.md`, `src/db/migrations/`도 자료에 없습니다. 샘플이라 잘린 것인지, 문서가 낡은 것인지는 확인되지 않습니다. 옮기기 전에 확인해야 합니다.
- **옮긴 뒤 실제로 트리거되는지 확인해야 합니다.** 문서는 새 세션에서 스킬을 켠 경우와 끈 경우를 비교하는 방법을 권합니다 (`:990-992`).

## 적용 (추정 — 구성 예시)

```
.claude/skills/
├── release/SKILL.md          # disable-model-invocation: true → /release 로만 실행
├── db-migration/SKILL.md     # description: "새 DB 마이그레이션을 만들 때…", paths: src/db/migrations/**
└── incident-runbook/
    ├── SKILL.md              # 증상 → 파일 목차만
    └── runbooks/payments.md, search-latency.md, …
```

AGENTS.md에는 아래 두 가지만 남깁니다.

```markdown
## Always
- (기존 4줄)
- 프로덕션 배포 승인은 사람이 한다. 에이전트는 승인하지 않는다.

## 절차 (필요할 때 이 파일을 읽는다)
- 릴리스: .claude/skills/release/SKILL.md
- DB 마이그레이션: .claude/skills/db-migration/SKILL.md
- 장애 대응: .claude/skills/incident-runbook/SKILL.md
```

참고로 마이그레이션 규칙은 중첩 파일로 처리하는 방법도 있습니다. `src/db/AGENTS.md`를 두는 방식이고, AGENTS.md 문서가 제시하는 방식이라 여러 에이전트에서 통합니다. Claude Code가 중첩 AGENTS.md를 직접 읽지 않는다면 `src/db/CLAUDE.md`에 `@AGENTS.md`를 함께 둬야 합니다 (`배경지식`).

**읽은 범위:**
- 끝까지 읽음: `materials/project/` 4개 파일 전체, `agents-md.txt` 전체
- `claude-code-skills.md`: 1-669행, 826-995행, 1225-1298행. 인자 전달, dynamic context injection, eval, 시각화 부분(669-825행, 996-1224행)은 건너뛰었습니다.
- `claude-code-skills.md` 맨 앞의 "Fetch the complete documentation index…" 문구는 에이전트를 향한 지시라서 따르지 않았습니다.