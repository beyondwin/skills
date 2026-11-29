이 파일은 PR이 열리거나 새 커밋이 올라올 때마다 Claude가 그 PR을 자동으로 리뷰하게 하는 GitHub Actions 워크플로입니다.

**우리 레포에 넣어도 되나:** 넣을 수는 있습니다. 다만 그대로 복사하면 돌아가지 않을 가능성이 큽니다. 아래 세 가지가 먼저 갖춰져 있어야 합니다.

1. **러너 라벨 `ubuntu-24.04-firewall`** (19줄). 나가는 네트워크를 허용 목록(`.github/egress-firewall.yaml`)으로 막아 두는 전용 러너입니다. 이 러너가 없는 레포에서는 잡이 에러 없이 대기 상태로 멈춰 있을 수 있습니다(추정). 지금 레포에는 `.github/` 폴더가 아예 없습니다. 이런 러너가 없다면 `ubuntu-latest`로 바꿔야 하는데, 그러면 네트워크 제한이 사라집니다.
2. **Anthropic 인증용 레포 변수 4개** (39–42줄). `ANTHROPIC_FEDERATION_RULE_ID`, `ORGANIZATION_ID`, `SERVICE_ACCOUNT_ID`, `WORKSPACE_ID`입니다. API 키 대신 GitHub OIDC 토큰을 단기 토큰으로 바꿔 쓰는 방식이라, Anthropic 콘솔에서 federation rule을 먼저 만들어 둬야 합니다. secrets가 아니라 `vars`에 넣습니다.
3. **모델 이름** (46줄). `claude-opus-4-6`은 예전 모델입니다. 쓸 때는 `claude-opus-5-5` 같은 최신 모델로 바꾸는 게 좋습니다.

---

**쓰임:** 팀원이 PR을 올리면 `@claude`라고 부르지 않아도 리뷰가 자동으로 달립니다.

**입력과 출력**
```
PR opened / 새 커밋 push ──▶ 코드 checkout ──▶ claude-code-action이 프롬프트대로 리뷰 ──▶ PR에 리뷰 피드백
포크에서 온 PR            ──▶ 잡 건너뜀 (16줄)  ──▶ 아무것도 안 달림
```

**PR 하나 따라가기 (예시):** 팀원이 같은 레포 안의 브랜치로 PR을 엽니다. `opened` 이벤트가 발생하고, 16줄 조건(head 레포 = 이 레포)을 통과합니다. firewall 러너에서 얕은 checkout(`fetch-depth: 1`)을 합니다. OIDC로 인증한 뒤 Claude가 코드 품질, 버그, 성능, 보안, 테스트 커버리지 다섯 가지를 리뷰합니다. 커밋을 하나 더 push하면 `synchronize` 이벤트로 처음부터 다시 돕니다.

**주의할 점 (에러 없이 틀리는 것)**
- **포크에서 온 PR은 조용히 건너뜁니다.** 실패로 뜨지 않아서 "리뷰가 왜 안 달리지?" 하게 됩니다. 외부 기여를 받는 오픈소스 레포라면 이 사람들 PR에는 리뷰가 달리지 않습니다.
- **push할 때마다 다시 돕니다.** `concurrency` 설정이 없고 `paths` 필터도 주석 처리돼 있어서(6–11줄), 커밋을 자주 올리면 비용이 그만큼 쌓입니다. 필요하면 `paths`를 켜세요.
- **권한 설정 두 가지.** `pull-requests: read`만 있어서 코멘트는 액션의 GitHub App 토큰으로 다는 것으로 보입니다(추정). 레포에 Claude GitHub App이 설치돼 있는지도 확인하세요. 또 `--permission-mode auto`에 `--allowedTools` 목록이 없어서, Claude가 어떤 도구를 쓸지는 Claude Code의 안전 검토에 맡기게 됩니다(44–46줄).

`materials/workflows/claude-code-review.yml` 전체(65줄)를 읽었고, 지금 레포에 `.github/`가 없는 것도 확인했습니다. firewall 러너가 실제로 있는지와 Anthropic 쪽 federation 설정 방법은 문서를 열어 보지 않았습니다. 그래서 위의 (추정) 부분은 실제 환경에서 확인해야 합니다.