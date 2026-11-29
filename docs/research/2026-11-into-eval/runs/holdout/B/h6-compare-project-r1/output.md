**판단: 항상 지켜야 하는 짧은 규칙(`Always`, `Code style`)은 AGENTS.md에 남기세요. 가끔만 쓰는 여러 단계 절차(릴리스, 마이그레이션 작성, 런북, 디자인 체크리스트)는 스킬로 빼는 게 맞습니다.**

| AGENTS.md 섹션 | 판단 | 스킬로 뺄 때 설정 |
|---|---|---|
| `Always` (4–7행) | **그대로** | – |
| `Code style` (10–11행) | **그대로**. 단, 경로를 고쳐야 함 (아래 3번) | – |
| `Release procedure` (13–18행) | **스킬** `release` | `disable-model-invocation: true`. 사람이 `/release`로만 부름 |
| `DB migration 작성법` (20–24행) | **스킬** `db-migration` | 기본값(Claude가 알아서 부름). `paths: src/db/migrations/**`도 고려. gh-ost 문서는 보조 파일로 |
| `장애 대응 런북` (26–29행, 약 400줄) | **스킬** `incident-runbook`. 효과가 가장 큼 | SKILL.md에는 목차만 두고 런북 하나당 파일 하나 (SKILL.md는 500줄 이하 권장) |
| `디자인 리뷰 체크리스트` (31–32행) | 스킬 `design-review` (우선순위 낮음) | 기본값. 한 줄짜리라 남겨 둬도 비용은 작음 |

**왜 중요한가.** `CLAUDE.md`에는 `@AGENTS.md` 한 줄만 있습니다. 그래서 오타 하나를 고치는 세션에서도 런북 400줄이 매번 함께 로드됩니다. 스킬은 평소에 설명만 올라가 있고, 본문은 쓸 때만 로드됩니다(skills 문서 11행, 608행).

**두 문서가 어긋나는 곳.** AGENTS.md 소개 글은 "deployment steps … anything you'd tell a new teammate belongs here"라고 합니다(agents-md.txt 190행). 스킬 문서는 "CLAUDE.md의 한 섹션이 사실이 아니라 절차로 커지면 스킬로 빼라"고 합니다(11행). 둘 다 살리는 방법은 이렇습니다. AGENTS.md에는 사실과 금지 규칙, 그리고 한 줄 포인터만 두고, 절차 본문은 스킬에 둡니다.

```
AGENTS.md (항상 로드) ── 규칙 + "릴리스: .claude/skills/release/ 참고"
      │ @import
CLAUDE.md ──> 모든 Claude Code 세션
.claude/skills/*/SKILL.md ── 설명만 상시, 본문은 부를 때만
```

**예시: 릴리스를 끝까지 따라가기**
1. 사람이 `/release`를 칩니다.
2. 스킬 본문이 로드되고, 브랜치 생성 → `changeset version` → 스테이징 배포와 smoke 테스트를 진행합니다.
3. 4단계(프로덕션 승인)에서 멈추고 사람의 승인을 기다립니다.

`disable-model-invocation: true`가 있으면, Claude가 "코드가 준비됐다"고 보고 스스로 릴리스를 시작하는 일이 막힙니다(skills 문서 581행, 602행).

**놓치기 쉬운 점**
1. **안전 규칙은 스킬 안에만 두면 안 됩니다.** "에이전트는 승인 버튼을 누르지 않는다"(18행)는 AGENTS.md의 `Always`로 옮기세요. 스킬에도 맨 위에 다시 적으세요. 스킬은 불렀을 때만 로드되고, 대화가 압축되면 스킬마다 앞쪽 5,000토큰만 남을 수 있습니다(skills 문서 633행). 롤백 기준(1%)도 스킬 맨 위에 두는 게 좋습니다.
2. **AGENTS.md는 Codex, Cursor 같은 다른 에이전트도 읽는 파일입니다**(agents-md.txt 33행 이후). 다른 도구들이 `.claude/skills/`를 읽는지는 두 문서 모두 말하지 않습니다. 그래서 절차를 통째로 지우면 다른 에이전트는 그 절차를 못 볼 수 있습니다(추정). AGENTS.md에 스킬 파일 경로를 가리키는 포인터를 남기세요.
3. **남기는 칸도 틀려 있습니다.** 11행은 `src/lib/api.ts`를 거치라고 하지만, 레포에 있는 파일은 `src/api.ts`입니다.

읽은 것: `project/` 전체(AGENTS.md, CLAUDE.md, package.json, src/api.ts), agents-md.txt 전체, claude-code-skills.md 1–640행과 나머지 부분의 제목들.

못 확인한 것: AGENTS.md에 나오는 다음 항목들은 이 레포 사본에 없습니다.
- `scripts/*.sh`
- `docs/ops/gh-ost.md`
- `db:new`, `db:migrate`, `changeset` 스크립트 (package.json에는 `test`만 있음)
- 생략된 런북 12개 항목의 본문