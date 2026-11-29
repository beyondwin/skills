## 결론

`Always`와 `Code style`은 AGENTS.md에 그대로 둡니다. 릴리스 절차, DB 마이그레이션 작성법, 장애 대응 런북은 스킬로 옮깁니다. 디자인 체크리스트는 우선순위가 낮습니다.

## 판단 기준

- **지금 구조의 문제:** `CLAUDE.md`가 `@AGENTS.md` 한 줄이라서, 약 400줄짜리 AGENTS.md 전체가 Claude Code 세션마다 매번 로드됩니다. 스킬 문서는 CLAUDE.md의 한 섹션이 "사실"이 아니라 "절차"로 커졌다면 스킬로 빼라고 합니다. 스킬 본문은 쓸 때만 로드되므로 평소에는 거의 비용이 들지 않습니다.
- **AGENTS.md에 남길 것:** 어떤 작업에서든 항상 지켜야 하는 짧은 규칙. AGENTS.md는 Codex, Cursor 같은 다른 에이전트도 읽는 공용 파일이라 이런 규칙을 두기에 맞습니다.
- **스킬로 뺄 것:** 특정 작업을 할 때만 필요한 단계별 절차나 긴 참고 자료.
- **스킬에만 두면 안 되는 것:** 반드시 지켜야 하는 금지 규칙. 스킬이 로드되지 않으면 그 규칙도 없는 셈이 되기 때문입니다. 스킬 문서도 이런 규칙은 hook으로 강제하라고 합니다.

## 섹션별 판단

| 섹션 | 판단 | 이유 / 방법 |
|---|---|---|
| **Always** (4개) | 그대로 둠 | 모든 작업에 적용되는 짧은 규칙입니다. 마이그레이션 직접 수정 금지와 비밀 값 커밋 금지는 hook이나 permission deny로 함께 막아 두면 더 안전합니다. |
| **Code style** | 그대로 둠 | 항상 적용되는 짧은 사실입니다. 다만 아래 "확인할 점" 1번을 보세요. |
| **Release procedure** | 스킬 `release` | 월 1회, 배포라는 부작용이 있는 작업용 스킬입니다. `disable-model-invocation: true`를 붙이면 Claude가 스스로 배포를 시작하지 않고, 사람이 `/release`로 실행할 때만 돕니다. |
| ↳ 4단계 "에이전트는 승인 버튼을 누르지 않는다" | Always로 올림 | 이 금지가 지금은 릴리스 절차 안에만 있습니다. 스킬로 옮기면 스킬을 안 쓴 세션에서는 이 규칙이 사라집니다. |
| **DB migration 작성법** | 스킬 `db-migration` | 마이그레이션 작성할 때만 필요한 절차입니다. Claude가 알아서 불러도 되는 종류라서 `disable-model-invocation`은 붙이지 않습니다. `paths: src/db/migrations/**`를 붙이면 해당 파일을 다룰 때 자동으로 적용됩니다. gh-ost 절차는 스킬 폴더 안의 보조 파일로 넣으면 큰 테이블을 다룰 때만 읽힙니다. |
| **장애 대응 런북** (약 400줄) | 스킬 `incident-runbook` | 상시 로드 비용의 대부분이 여기서 나옵니다. `SKILL.md`에는 증상별 목차만 두고, 런북 12개는 각각 보조 파일로 나눕니다(문서 권장: SKILL.md 500줄 이하). description에 "결제 실패", "검색 지연" 같은 증상 키워드를 넣어야 Claude가 제때 불러옵니다. |
| **디자인 리뷰 체크리스트** | 아무 쪽이나 괜찮음 (우선순위 낮음) | 한 줄이라 옮겨도 아끼는 양이 거의 없습니다. 디자인 리뷰를 따로 하는 흐름이 생기면 그때 스킬로 만들면 됩니다. |

## 옮기기 전에 정할 것: 팀이 다른 에이전트도 쓰는지

AGENTS.md의 장점은 여러 에이전트가 같이 읽는다는 점입니다. `.claude/skills/`는 Claude Code 전용 위치입니다. Codex나 Cursor를 같이 쓴다면, 절차를 스킬로 옮긴 뒤 AGENTS.md에 위치를 알려 주는 한 줄을 남기세요.

```md
## 절차 문서
- 월간 릴리스: .claude/skills/release/SKILL.md
- DB 마이그레이션: .claude/skills/db-migration/SKILL.md
- 장애 대응: .claude/skills/incident-runbook/
```

이렇게 하면 다른 에이전트도 필요할 때 그 파일을 찾아 읽을 수 있고, Claude Code는 스킬로 불러옵니다. AGENTS.md 문서가 제안하는 중첩 AGENTS.md(예: `src/db/AGENTS.md`)도 방법이지만, Claude Code는 AGENTS.md를 직접 읽지 않습니다. 그 디렉터리에 `@AGENTS.md` 한 줄짜리 CLAUDE.md도 같이 둬야 합니다.

## 확인할 점

1. **API 파일 경로가 다릅니다.** AGENTS.md는 `src/lib/api.ts`를 거치라고 하지만, 레포에 있는 파일은 `src/api.ts`입니다. 경로가 틀린 규칙은 에이전트를 헷갈리게 하니, 둘 중 하나로 맞춰야 합니다.
2. **문서에 나온 것 중 레포에 없는 것이 많습니다.** `src/db/migrations/`, `scripts/` 폴더(`smoke.sh`, `rollback.sh`, `payments-health.sh`), `docs/ops/gh-ost.md`가 없습니다. `package.json`에도 `db:new`, `db:migrate`, `changeset` 스크립트가 없고 `test`만 있습니다. 받은 자료가 일부만 잘라 온 것일 수도 있는데, 그게 아니라면 스킬로 옮기기 전에 이 명령들이 실제로 있는지부터 확인하세요.

원하시면 위 구성대로 스킬 파일 초안과 정리된 AGENTS.md를 만들어 드릴게요.