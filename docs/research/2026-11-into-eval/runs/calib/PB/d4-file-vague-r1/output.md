**PR이 열리거나 새 커밋이 올라올 때마다 Claude가 그 PR을 자동으로 리뷰하게 하는 GitHub Actions 워크플로 파일입니다.**

**우리 레포에 넣어도 되나:** 넣을 수는 있습니다. 다만 그대로 복사해서는 안 돌아갑니다. 이 파일이 기대하는 준비물이 지금 레포에는 하나도 없습니다. 레포에 `.github/` 폴더 자체가 없고, 커밋된 파일은 이 yml 하나뿐입니다. 아래 "넣기 전에 할 일" 세 가지를 먼저 해야 합니다.

### 쓰임
팀원이 PR을 올리면 사람이 리뷰하기 전에 Claude가 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 먼저 봅니다. `@claude`라고 부르지 않아도 알아서 돕니다(48줄).

### 입력과 출력
```
PR 열림/커밋 push ──▶ 포크 PR이면 건너뜀 ──▶ 레포 체크아웃 ──▶ Claude가 리뷰 프롬프트대로 PR 검토 ──▶ 리뷰 결과
   (4-5줄)              (16줄)              (27-30줄)          (32-57줄)
```

이 워크플로는 `secrets.ANTHROPIC_API_KEY`를 읽어 인증하므로 저장소 시크릿에 API 키를 넣어야 합니다.

### 하나 따라가기 (예시)
1. 팀원이 같은 레포 안의 브랜치에서 PR을 엽니다. `opened` 이벤트로 실행됩니다.
2. 포크가 아니니 16줄 조건을 통과합니다. 외부 포크 PR은 secret에 접근할 수 없어서 건너뜁니다.
3. `ubuntu-24.04-firewall` 러너가 레포를 얕게(`fetch-depth: 1`) 받습니다. 이 러너는 밖으로 나가는 네트워크를 허용 목록으로 걸러 줍니다.
4. API 키 대신 OIDC 토큰을 짧게 쓰는 토큰으로 바꿔 Claude API에 로그인합니다(36-42줄). 이 교환 때문에 `id-token: write` 권한이 필요합니다.
5. `claude-opus-4-6` 모델이 `--permission-mode auto`로 리뷰합니다.
6. 팀원이 커밋을 더 push하면 `synchronize` 이벤트로 처음부터 다시 돕니다.

### 넣기 전에 할 일
| 필요한 것 | 파일 위치 | 지금 레포 |
|---|---|---|
| `ubuntu-24.04-firewall` 러너, `.github/egress-firewall.yaml` 허용 목록 | 17-19줄 | 없음. 이 러너를 못 쓰면 `ubuntu-latest`로 바꿔야 합니다 |
| 레포 변수 `ANTHROPIC_FEDERATION_RULE_ID`, `ORGANIZATION_ID`, `SERVICE_ACCOUNT_ID`, `WORKSPACE_ID`와 Anthropic 쪽 Workload Identity Federation 설정 | 39-42줄 | 없음. API 키로 인증하려면 이 네 줄을 바꿔야 합니다 |
| 파일을 `.github/workflows/`로 옮기기 | 없음 | 지금은 `materials/` 아래에 있어서 GitHub가 실행하지 않습니다 |

### 주의할 점
- **에러 없이 리뷰가 아무 데도 안 남을 수 있습니다(추정).** 권한이 `pull-requests: read`뿐이고(22줄), 프롬프트도 "피드백을 달라"고만 하지 PR에 댓글을 남기라고 하지 않습니다(49-57줄). 그래서 결과가 Actions 로그에만 남을 수 있습니다. 처음 넣으면 테스트 PR 하나로 꼭 확인해 보세요. 댓글이 안 달리면 댓글 쓰기 권한과 "댓글로 남겨라"는 지시를 더해야 합니다.
- **커밋을 push할 때마다 다시 돕니다.** Opus 모델이라 비용이 쌓입니다. 비용을 줄이려면 주석 처리된 `paths:` 필터(7-11줄)를 켜면 됩니다.
- **`--permission-mode auto`에 `--allowedTools` 목록이 없습니다**(44-46줄). 도구 호출은 Claude Code의 안전 검토만 거칩니다. 포크 PR을 막고 있고 `contents: read`라 피해 범위는 좁지만, 같은 레포 사람이 올린 PR 내용이 Claude에게 그대로 입력된다는 점은 알아 두세요.

---
읽은 것: `materials/workflows/claude-code-review.yml` 전체, 그리고 레포 파일 목록(`.github/`나 `egress-firewall.yaml`이 있는지 확인). claude-code-action 공식 문서는 열어 보지 않았습니다. 그래서 댓글이 안 달릴 수 있다는 부분은 이 파일만 보고 한 추정입니다.

원하면 이 레포에 맞게 `ubuntu-latest`로 바꾸고, API 키 인증과 댓글 권한을 넣은 버전으로 고쳐 드릴게요.