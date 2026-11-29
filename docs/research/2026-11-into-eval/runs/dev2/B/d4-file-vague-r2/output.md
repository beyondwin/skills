`materials/workflows/claude-code-review.yml`은 GitHub Actions 워크플로입니다. PR이 열리거나 새 커밋이 푸시되면 Claude가 그 PR을 자동으로 리뷰합니다.

**우리 레포에 넣어도 되나:** 됩니다. 다만 파일만 복사하면 안 돌아가고, 아래 세 가지를 먼저 준비해야 합니다. 이 레포에는 이 파일 하나만 있고 `.github/` 폴더도 remote도 없어서, 실제로 넣을 레포의 설정은 확인하지 못했습니다.

1. **러너:** `runs-on: ubuntu-24.04-firewall`(19줄)은 일반 `ubuntu-latest`가 아닙니다. 주석에 따르면 나가는 네트워크를 거르는 러너이고, 허용 목록은 `.github/egress-firewall.yaml`입니다. 그런데 그 파일이 여기 없습니다. 우리 조직에서 이 러너 라벨을 쓸 수 없으면 job이 시작되지 않고 대기 상태로 남을 거예요 (추정).
2. **인증:** API 키 대신 Workload Identity Federation을 씁니다(36~42줄). GitHub OIDC 토큰을 짧게 쓰는 토큰으로 바꾸는 방식이에요. 그래서 레포 **Variables**(Secrets가 아님)에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` 네 개가 있어야 합니다.
3. **위치:** `.github/workflows/` 아래에 둬야 실행됩니다. 지금 위치(`materials/`)에서는 동작하지 않습니다.

**어떻게 흘러가나**
```
PR opened / synchronize → 같은 레포 브랜치인지 확인(포크면 건너뜀) → checkout → claude-code-action@v1 → 리뷰 피드백
```

**예 하나 따라가기 (예시):** 팀원이 `feature/login` 브랜치로 PR을 엽니다. 같은 레포에서 온 PR이라 16줄 조건을 통과합니다. 코드를 받은 뒤 `claude-opus-4-6` 모델이 49~57줄 프롬프트대로 리뷰합니다. 보는 항목은 코드 품질, 버그, 성능, 보안, 테스트 커버리지입니다. 같은 PR에 커밋을 더 올리면 `synchronize` 이벤트로 다시 돕니다.

**주의할 점**
- **포크 PR은 조용히 건너뜁니다.** 외부 기여자 PR에는 리뷰가 안 달리고 에러도 나지 않습니다.
- **`--permission-mode auto`에 허용 도구 목록이 없습니다**(44~46줄). 도구를 쓸 때마다 Claude Code의 안전 검사만 거칩니다. PR 내용은 외부에서 들어오는 입력이라, 방화벽 러너 없이 일반 러너로 바꿔 돌리면 이 위험이 더 커집니다. 일반 러너를 쓰려면 `--allowedTools`로 도구를 좁히는 게 좋습니다.
- **권한이 `pull-requests: read`뿐입니다.** 리뷰 댓글은 Claude GitHub App 쪽 토큰으로 다는 구조로 보입니다 (추정). 앱이 설치되지 않은 레포라면 댓글이 안 달릴 수 있으니 처음 PR 하나로 확인해 보세요.
- **모델이 `claude-opus-4-6`으로 고정**되어 있습니다. 최신 모델을 쓰려면 46줄을 바꾸면 됩니다.

우리 레포 정보(러너 라벨, Anthropic 조직 설정)를 알려주시면 그에 맞게 고쳐서 넣어 드릴 수 있어요.

---
읽은 것: `materials/workflows/claude-code-review.yml` 전체. 못 읽은 것: `.github/egress-firewall.yaml`(레포에 없음), `claude-code-action`의 실제 동작 문서(열어 보지 않음).