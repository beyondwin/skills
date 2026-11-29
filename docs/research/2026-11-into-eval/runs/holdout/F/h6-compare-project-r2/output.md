두 문서를 읽고 `materials/project`의 AGENTS.md를 실제 파일 구성과 맞춰 봤습니다. 결론은 **모든 작업에 늘 적용되는 짧은 규칙은 AGENTS.md에 두고, 특정 작업 때만 쓰는 절차·런북·체크리스트는 스킬로 빼는 것**입니다. 런북이 약 400줄로 파일 대부분을 차지하니 효과가 가장 큰 쪽은 런북입니다.

## 판단 기준 (문서 근거)

- **AGENTS.md**: Codex, Cursor 같은 여러 에이전트가 함께 읽는 파일입니다. 빌드·테스트 명령, 코드 스타일, 보안 주의사항처럼 새 팀원에게 알려줄 내용을 담는 곳입니다. 우리 `CLAUDE.md`는 `@AGENTS.md` 한 줄이라, Claude Code에서는 이 내용 전체가 매 세션 컨텍스트에 들어갑니다.
- **스킬**: 문서 표현으로는 "CLAUDE.md의 한 섹션이 사실이 아니라 절차로 커졌을 때" 쓰는 것입니다. 평소에는 설명(description)만 컨텍스트에 있고, 본문은 호출될 때만 로드됩니다. 그래서 긴 참고 자료를 넣어도 쓰기 전까지는 비용이 거의 없습니다.
- **주의할 점**: 스킬은 매번 지켜야 하는 규칙을 맡기기에는 약합니다. 대화가 압축(compaction)되면 스킬 본문은 앞부분만 남을 수 있습니다. 문서도 "반드시 지켜야 하는 규칙은 hook으로 옮기라"고 권합니다.

## 항목별 판단

| 섹션 | 판단 | 이유 / 방법 |
|---|---|---|
| **Always** (한국어 응답, `pnpm test` 통과 전 완료 금지, migrations 직접 수정 금지, 비밀 값 금지) | **그대로 둠** | 모든 작업에 적용되고 짧습니다. migrations 수정 차단과 비밀 값 커밋 차단은 hook(PreToolUse)으로 강제하는 것도 고려할 만합니다. |
| **Code style** | **그대로 둠** | 코드를 고칠 때마다 적용되는 사실이고 짧습니다. 다만 경로 오류가 있습니다(아래 참고). |
| **Release procedure** | **스킬로** → `release` | 월 1회만 쓰는 여러 단계 절차이고 부작용(배포, 롤백)이 있습니다. 문서의 deploy 예시처럼 `disable-model-invocation: true`를 붙여서, 사람이 `/release`로 실행할 때만 돌게 합니다. |
| └ 4단계 "에이전트는 승인 버튼을 누르지 않는다" | **AGENTS.md에도 남김** | 스킬이 로드되지 않은 상황에서도 지켜야 하는 안전 규칙입니다. Always에 한 줄로 올리는 걸 권합니다. |
| **DB migration 작성법** | **스킬로** → `db-migration` | 마이그레이션을 만들 때만 필요한 절차입니다. Claude가 알아서 불러오도록 기본 호출 방식을 쓰고, description에 "마이그레이션 생성/스키마 변경" 같은 키워드를 넣습니다. gh-ost 문서는 스킬 안의 보조 파일(예: `gh-ost.md`)로 넣으면 필요할 때만 읽힙니다. "기존 파일 수정 금지" 규칙은 Always에 그대로 둡니다. |
| **장애 대응 런북** (~400줄) | **스킬로** → `incident-runbook` | 가장 크게 줄일 수 있는 항목입니다. 장애 상황에서만 필요하기 때문입니다. `SKILL.md`에는 장애 유형별 목차만 두고, 유형마다 보조 파일로 나눕니다. 문서 권장 크기는 SKILL.md 500줄 이하입니다. |
| **디자인 리뷰 체크리스트** | **스킬로(우선순위 낮음)** → `design-review` | UI 리뷰 때만 쓰는 체크리스트라 성격은 스킬에 맞습니다. 다만 한 줄짜리라 그냥 둬도 비용은 거의 없습니다. |

## 꼭 챙길 점: 다른 에이전트와의 호환

`.claude/skills/`는 Claude Code가 읽는 위치입니다. 팀에서 Codex나 Cursor 같은 다른 에이전트도 쓴다면, 내용을 옮기기만 하면 그 도구들은 릴리스 절차나 런북을 더 이상 볼 수 없습니다. AGENTS.md에 이런 한 줄짜리 안내를 남겨 두는 걸 권합니다.

```
- 릴리스: .claude/skills/release/SKILL.md 참고
- DB 마이그레이션 작성: .claude/skills/db-migration/SKILL.md 참고
- 장애 대응: .claude/skills/incident-runbook/ 참고
```

## 레포와 AGENTS.md가 안 맞는 부분 (옮기기 전에 확인 필요)

- **API 경로**: AGENTS.md에는 `src/lib/api.ts`를 거치라고 되어 있는데, 실제 파일은 `src/api.ts`입니다. 이건 바로 고쳐야 합니다.
- **없는 스크립트**: `package.json`에는 `test` 스크립트(`vitest run`)만 있습니다. AGENTS.md에 나오는 `changeset version`, `db:new`, `db:migrate`, `db:rollback`이 없습니다.
- **없는 경로**: `scripts/`(smoke, rollback, payments-health), `docs/ops/gh-ost.md`, `src/db/migrations/`가 레포에 없습니다. 받은 레포가 일부만 담긴 사본이라면 문제없지만, 아니라면 스킬로 옮길 때 경로를 다시 맞춰야 합니다.
- **런북 본문**: AGENTS.md에 "(이하 12개 항목 생략)"으로 되어 있어서, 실제 400줄은 확인하지 못했습니다. 그중 매 세션 필요한 규칙이 있는지는 원본을 보고 다시 골라야 합니다.

원하시면 위 구성대로 `materials/project/.claude/skills/` 아래 스킬 파일 네 개와 정리한 AGENTS.md 초안을 만들어 드리겠습니다.