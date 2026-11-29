## 이 파일이 하는 일

GitHub Actions 워크플로입니다. **PR이 열리거나 새 커밋이 푸시될 때마다 Claude가 자동으로 코드 리뷰를 합니다.**

- **트리거**: `pull_request`의 `opened`, `synchronize` (11~16줄). 포크에서 온 PR은 시크릿 접근이 안 되기 때문에 건너뜁니다.
- **실행**: `anthropics/claude-code-action@v1`이 PR을 읽고 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 리뷰합니다.
- **인증**: API 키를 쓰지 않고 Workload Identity Federation을 씁니다(39~42줄). GitHub OIDC 토큰을 짧게 유효한 토큰으로 바꾸는 방식이고, 그래서 `id-token: write` 권한이 들어가 있습니다.

## 넣어도 되나? → 됩니다. 다만 그대로 복사하면 안 돌아갈 수 있습니다

**꼭 확인할 것**

1. **러너 라벨** `runs-on: ubuntu-24.04-firewall` (19줄): 일반 `ubuntu-latest`가 아닙니다. 주석에는 GitHub의 egress-firewall 러너라고 되어 있고, 허용 목록 파일 `.github/egress-firewall.yaml`을 참조합니다. 그런데 이 파일은 지금 레포에 없습니다. 우리 org에서 이 러너를 쓸 수 없으면 job이 시작되지 못하고 대기 상태로 남습니다. 이 러너를 쓸 수 있는지, 허용 목록 파일도 같이 만들어야 하는지 먼저 확인해야 합니다.
2. **Repository variables 4개**: `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID`. Anthropic 콘솔에서 federation rule과 서비스 계정을 만든 다음 GitHub repo 설정의 Variables에 등록해야 합니다. 시크릿이 아니라 `vars`입니다.
3. **파일 위치**: 지금은 `materials/workflows/`에 있어서 동작하지 않습니다. `.github/workflows/`로 옮겨야 실행됩니다.

**고치면 좋은 것**

4. **모델이 구버전입니다** (46줄): `claude-opus-4-6`을 최신인 `claude-opus-5-5`로 바꾸는 걸 추천합니다.
5. **리뷰 결과를 어디에 남길지 정해져 있지 않습니다**: 권한이 `pull-requests: read`뿐이고, 프롬프트에도 "PR에 코메트를 남겨라"는 지시가 없습니다. 리뷰가 Actions 로그에만 남고 PR에는 아무것도 안 뜰 수 있습니다. 첫 PR에서 직접 확인해보고, 안 뜨면 프롬프트에 코메트 작성 지시를 추가하고 그에 맞게 권한을 조정해야 합니다.
6. **비용**: 모든 PR의 모든 푸시마다 Opus가 돕니다. 커밋이 잦은 팀이라면 주석 처리된 `paths:` 필터(7~11줄)를 켜거나 트리거를 `opened`만 남기는 걸 고려해보세요.
7. **`--permission-mode auto`에 `--allowedTools` 제한이 없습니다**: PR 내용은 신뢰할 수 없는 입력입니다. `contents: read`라서 피해 범위는 제한적이지만, 허용 도구 목록을 명시하면 더 안전합니다.

원하시면 `.github/workflows/`로 옮기고 모델 버전, 코메트 작성 지시 같은 부분을 수정해서 정리해 드릴게요. 우리 org에서 firewall 러너를 쓸 수 있는지만 알려주세요.