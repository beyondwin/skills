두 문서는 지시를 두는 곳 두 가지를 설명합니다. AGENTS.md는 매 세션 항상 읽히는 규칙 파일이고, 스킬은 쓸 때만 읽히는 절차 묶음입니다.

**판단 (판단)**: 짧은 규칙(사실과 금지)은 AGENTS.md에 그대로 두고, 여러 단계로 된 절차 세 개는 스킬로 빼는 것을 권합니다.

| AGENTS.md 섹션 | 처리 | 이유 |
|---|---|---|
| Always (4줄, :3-7) | **그대로** | 어떤 작업에서든 지켜야 하는 규칙 |
| Code style (2줄, :9-11) | **그대로** (경로는 고치기) | 코드를 쓸 때마다 필요 |
| Release procedure (:13-18) | **스킬 `release`**, `disable-model-invocation: true` | 월 1회만 쓰고 배포라는 부수 효과가 있음 |
| DB migration 작성법 (:20-24) | **스킬 `db-migration`**, `paths: src/db/**` | 마이그레이션을 만들 때만 필요한 절차 |
| 장애 대응 런북 (:26-29, 약 400줄) | **스킬 `incident-runbook`** + 항목별 보조 파일 | 가장 크고, 장애 때만 필요 |
| 디자인 리뷰 체크리스트 (1줄, :31-32) | 지금은 그대로, 길어지면 스킬로 | 한 줄이라 매번 읽혀도 비용이 거의 없음 |

스킬로 빼더라도 아래 금지 두 줄은 AGENTS.md에 **남깁니다**. 스킬은 불리지 않은 세션에서는 보이지 않기 때문입니다.
- "프로덕션 배포 승인은 사람만 한다. 에이전트는 누르지 않는다." (지금 :17)
- "기존 마이그레이션은 수정하지 않는다." (지금 :6에 이미 있음)

---

### 자료별 한 줄 요약
- **AGENTS.md 소개**: 에이전트를 위한 README입니다. 하나의 파일을 Codex, Cursor, Gemini CLI 같은 여러 에이전트가 함께 읽습니다(agents-md.txt:8-10, 33-112). 큰 저장소에서는 폴더마다 AGENTS.md를 두고, 가장 가까운 파일이 우선합니다(:193-194).
- **Claude Code 스킬 문서**: `SKILL.md`에 절차를 묶습니다. 평소에는 설명(description)만 컨텍스트에 있고, 본문은 쓸 때 읽힙니다. CLAUDE.md의 한 섹션이 "사실이 아니라 절차로 커졌을 때" 스킬로 빼라고 합니다(claude-code-skills.md:9-11).

### 문제
`CLAUDE.md`에는 `@AGENTS.md` 한 줄만 있습니다(CLAUDE.md:1). 그래서 오타 하나를 고치는 세션에도 약 400줄짜리 런북(AGENTS.md:29)과 월 1회 쓰는 릴리스 절차가 매번 같이 읽힙니다.

### 정한 뒤 구조
```
AGENTS.md (항상 읽힘)     Always + Code style + 금지 2줄 + "절차는 .claude/skills/ 참고" 한 줄
  └ CLAUDE.md → @AGENTS.md
.claude/skills/release/          사람이 /release 로만 실행
.claude/skills/db-migration/     src/db/ 파일을 다룰 때 Claude가 불러씀
.claude/skills/incident-runbook/ SKILL.md(목차) + payments.md, search.md … 항목별 파일
```

### 고른 안과 버린 안
- **고름: 사실은 AGENTS.md, 절차는 스킬.** 문서가 제시한 기준 그대로입니다(skills:11).
- **고름: release에 `disable-model-invocation: true`.** 문서가 "코드가 준비돼 보인다고 Claude가 배포를 정하면 안 된다"며 `/deploy`를 예로 듭니다(skills:581). 이렇게 하면 설명도 평소 컨텍스트에서 빠집니다(skills:609).
- **고름: 런북은 목차와 보조 파일로 나누기.** 문서는 `SKILL.md`를 500줄 아래로 두고, 자세한 내용은 따로 파일로 빼라고 합니다(skills:551-575).
- **버림: 지금처럼 전부 AGENTS.md에 두기.** 쓰지 않는 400줄을 매 세션 읽게 됩니다.
- **버림: 전부 스킬로 옮기기.** 금지 규칙이 스킬을 부르지 않은 세션에서 사라집니다.
- 남은 안: 마이그레이션 규칙만 `src/db/` 안에 하위 AGENTS.md와 CLAUDE.md로 두기. 다른 에이전트도 읽을 수 있다는 장점이 있습니다(agents-md:194, skills:46).

### 트레이드오프
- **다른 에이전트가 못 볼 수 있음.** AGENTS.md는 여러 에이전트가 공통으로 읽습니다. 스킬도 공개 표준(Agent Skills)이라고 하지만(skills:22), 우리 팀의 다른 도구가 `.claude/skills/`를 읽는지는 두 문서 어디에도 없습니다. 그래서 AGENTS.md에 "릴리스·마이그레이션·장애 절차는 `.claude/skills/<이름>/SKILL.md`" 같은 안내 한 줄을 남기세요.
- **컨텍스트가 압축되면 잘릴 수 있음.** 압축 뒤에는 스킬마다 앞쪽 5,000토큰만 다시 붙습니다(skills:633 부근). 릴리스 스킬이라면 "중단 조건"과 "롤백 기준 1%"를 맨 위에 두세요.

### 옮기기 전에 확인할 것
- AGENTS.md:11은 `src/lib/api.ts`를 가리키지만, 실제 파일은 `src/api.ts`입니다.
- `package.json`에는 `test` 스크립트만 있습니다. AGENTS.md에 나오는 `db:new`, `changeset`과 `scripts/*.sh`, `docs/ops/gh-ost.md`, `src/db/migrations/`는 받은 자료에 없습니다. 자료가 잘린 것일 수도 있으니(추정) 경로를 맞춘 뒤 스킬로 옮기세요.
- 스킬 문서 맨 앞에 "문서 색인을 먼저 가져오라"는 AI용 지시문이 있습니다(skills:1-3). 이 지시는 따르지 않았습니다.

읽은 범위: AGENTS.md 소개 문서와 프로젝트 파일 4개는 전부 읽었습니다. 스킬 문서는 1–640줄을 읽었고, 나머지는 키워드 검색으로 필요한 부분만 봤습니다. 런북 12개 항목은 원문에서 생략돼 있어 볼 수 없었습니다.