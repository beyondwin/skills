## 결론

`Always`와 `Code style`은 AGENTS.md에 그대로 둡니다. `Release procedure`, `DB migration 작성법`, `장애 대응 런북`은 스킬로 옮깁니다. 런북은 약 400줄이라 옮겼을 때 효과가 가장 큽니다. 다만 Codex 같은 다른 에이전트는 `.claude/skills/`를 읽는다는 근거가 자료에 없습니다. 그래서 AGENTS.md에는 각 스킬 파일을 가리키는 한 줄과 안전 규칙을 남겨야 합니다.

## 판단 기준: 두 문서가 각각 말하는 로딩 방식

1. **AGENTS.md는 모든 에이전트가 읽는 공용 파일입니다.** 소개 문서는 Codex, Jules, Cursor, Gemini CLI 등이 이 파일을 읽는다고 합니다(`agents-md.txt:33-112`). 배포 절차 같은 내용도 여기에 넣으라고 권합니다("deployment steps: anything you'd tell a new teammate belongs here too", `agents-md.txt:190`).
2. **Claude Code에서는 AGENTS.md가 import로 항상 로드됩니다.** 팀 `CLAUDE.md`는 `@AGENTS.md` 한 줄뿐입니다(`project/CLAUDE.md:1`). 그래서 400줄 런북이 Claude Code 세션마다 컨텍스트에 들어갑니다. `배경지식`: `@` import가 파일 전체를 CLAUDE.md에 포함시킨다는 동작은 Claude Code memory 문서에 나오며, 받은 자료에는 없습니다.
3. **스킬은 호출될 때만 본문이 로드됩니다.** 스킬 문서는 "CLAUDE.md의 한 섹션이 사실이 아니라 절차로 자랐을 때" 스킬로 만들라고 합니다(`claude-code-skills.md:11`). 평소에는 description만 컨텍스트에 있습니다(`:608`). `disable-model-invocation: true`를 붙이면 description도 빠집니다. 이 경우 사용자가 `/name`으로 직접 부를 때만 로드됩니다(`:609`).
4. **부작용이 있는 절차는 사람이 직접 부르게 하라고 합니다.** 예시는 `/deploy`입니다. "코드가 준비돼 보인다고 Claude가 배포를 결정하면 안 된다"는 이유입니다(`:581`).
5. **매번 지켜야 하는 규칙은 스킬이 아니라 hook으로 강제하라고 합니다(`:1255`).** 스킬은 한 번 로드된 뒤 다시 읽히지 않습니다(`:629`). compaction 뒤에는 스킬마다 앞쪽 5,000 토큰만 다시 붙습니다(`:633`).

두 문서는 "배포 절차를 어디에 둘지"에서 갈립니다. 이 판단은 **Claude Code에서 줄어드는 상시 컨텍스트 비용과 부작용 통제**를 기준으로 삼았습니다. 다른 에이전트 호환성은 아래 포인터 한 줄로 보완합니다.

## 섹션별 판단

| AGENTS.md 섹션 | 판단 | 이유 |
|---|---|---|
| `Always` (`:3-7`) | **유지** | 짧고, 모든 작업에 항상 적용되는 규칙입니다. 다른 에이전트도 읽어야 합니다. `migrations/` 직접 수정 금지와 비밀 값 금지는 hook으로도 강제할 만합니다(`:1255`) (판단). |
| `Code style` (`:9-11`) | **유지** | 절차가 아니라 사실입니다. 소개 문서 예시에도 Code style이 있습니다(`agents-md.txt:21-24`). |
| `Release procedure` (`:13-18`) | **스킬로 이동**: `disable-model-invocation: true` | 월 1회 실행합니다. 배포와 `scripts/rollback.sh`라는 부작용이 있습니다. 문서의 `/deploy` 예시와 같은 경우입니다. 단, 4번 "에이전트는 승인 버튼을 누르지 않는다"는 `Always`에도 남깁니다. 스킬이 로드되지 않은 세션에서도 지켜져야 하기 때문입니다. |
| `DB migration 작성법` (`:20-24`) | **스킬로 이동**: 자동 호출 허용 | 마이그레이션을 만들 때만 필요한 절차입니다. 이런 상황은 Claude가 스스로 알아채야 하므로 `disable-model-invocation`은 붙이지 않습니다. description에 "새 마이그레이션 작성"을 넣습니다. gh-ost 절차는 supporting file로 둡니다(`:551-566`). `paths: src/db/migrations/**`는 보조 수단으로만 씁니다. 새 파일은 아직 존재하지 않아 매칭이 늦을 수 있습니다 (추정). |
| `장애 대응 런북` (`:26-29`, 약 400줄) | **스킬로 이동**: 항목별 supporting file | 상시 비용을 가장 많이 줄일 수 있는 섹션입니다. `SKILL.md`에는 증상별 파일 색인과 공통 규칙("5분 내 #incident 공유")만 둡니다. 항목마다 `runbooks/payments.md` 같은 파일로 나눕니다. 이렇게 하면 compaction 뒤 5,000 토큰 한도에도 걸리지 않습니다. |
| `디자인 리뷰 체크리스트` (`:31-32`) | **유지** | 한 줄짜리 사실 목록이라 옮겨도 아낄 것이 거의 없습니다. 길어지면 그때 `user-invocable` 기본값의 reference 스킬로 옮깁니다 (판단). |

한 가지 예시로, 릴리스 스킬은 이렇게 됩니다.

```markdown
# .claude/skills/release/SKILL.md
---
name: release
description: 월간 릴리스 진행. release/YYYY-MM 브랜치, changeset, 스테이징 스모크, 배포 후 30분 모니터링
disable-model-invocation: true
---
(기존 1~5단계 그대로)
```

AGENTS.md에는 다음 한 줄만 남깁니다. "릴리스는 `.claude/skills/release/SKILL.md` 절차를 따른다. 프로덕션 승인은 사람만 한다." Codex 사용자도 이 경로를 보고 파일을 열어 읽을 수 있습니다 (판단).

## 판단: 옮기기 전에 확인할 것

- **다른 에이전트 호환성.** `.claude/skills/`는 Claude Code가 로드하는 경로입니다(`:156-167`). Codex 같은 도구가 이 경로를 읽는지는 두 문서 모두 말하지 않습니다. 스킬 문서는 Agent Skills 공용 스펙 필드(`name`, `description` 등 6개)를 언급합니다(`:440-457`). 다만 다른 도구가 어느 경로에서 스킬을 찾는지는 나오지 않습니다. 팀에 Codex나 Cursor 사용자가 있다면 포인터 한 줄은 꼭 필요합니다.
- **AGENTS.md와 받은 파일이 맞지 않습니다.** 자료가 레포 일부만 담은 사본일 수 있어 단정하지는 않습니다.
  - `AGENTS.md:11`은 `src/lib/api.ts`라고 적었지만, 실제 파일은 `src/api.ts`입니다.
  - `package.json`에는 `"test": "vitest run"` 스크립트만 있습니다. `db:new`, `db:migrate`, `db:rollback`, `changeset` 스크립트는 없습니다.
  - `scripts/`와 `docs/ops/gh-ost.md`도 받은 자료에는 없습니다.

  스킬로 옮기면 이런 불일치가 덜 눈에 띄게 됩니다. 옮기기 전에 경로와 명령어부터 맞춰 두는 것을 권합니다.
- **런북 본문은 제가 보지 못했습니다.** 받은 AGENTS.md에는 런북 항목이 2개뿐이고, 나머지 12개는 "생략"으로 되어 있습니다(`:29`). 그 안에 Slack 알림이나 노드 추가 요청처럼 부작용이 있는 단계가 있다면, 해당 항목은 `disable-model-invocation: true`를 붙인 별도 스킬로 분리할지 따로 판단해야 합니다.

**읽은 범위:** `materials/docs/claude-code-skills.md`(목차 전체, 그리고 when-to-create, content types, frontmatter, supporting files, invocation control, lifecycle, troubleshooting 섹션), `materials/docs/agents-md.txt` 전체, `materials/project`의 `AGENTS.md`, `CLAUDE.md`, `package.json`, `src/api.ts`. 스킬 문서의 bundled skills, synced/MCP skills, dynamic context injection, 예제 스크립트 부분은 건너뛰었습니다.