**요약:** PR이 열리거나 새 커밋이 push될 때마다 Claude가 자동으로 코드 리뷰를 하는 GitHub Actions 워크플로우예요. 넣을 수는 있는데, 지금 상태로 복사만 하면 제대로 돌지 않을 가능성이 높아요.

## 동작 방식
- **트리거:** PR `opened` / `synchronize` 이벤트. fork에서 온 PR은 시크릿에 접근할 수 없어서 건너뜁니다(16번째 줄).
- **실행:** `anthropics/claude-code-action@v1`이 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 리뷰합니다.
- **인증:** API 키 대신 Workload Identity Federation을 씁니다. GitHub OIDC 토큰을 단기 토큰으로 교환하는 방식이라 `id-token: write`가 필요해요.

## 그대로 넣으면 걸리는 부분
1. **`runs-on: ubuntu-24.04-firewall`** (19번째 줄): GitHub 기본 러너가 아니라 egress 방화벽이 붙은 커스텀 러너 라벨이에요. 우리 org에 이 러너가 없으면 job이 시작되지 않고 대기 상태로 남습니다. 주석에 나오는 `.github/egress-firewall.yaml`도 이 레포에는 없어요. 러너가 없다면 `ubuntu-latest`로 바꿔야 합니다.
2. **WIF 설정이 미리 필요해요:** Anthropic 콘솔에서 federation rule과 서비스 계정을 만들고, 레포 Variables에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` 4개를 넣어야 합니다. 이게 번거로우면 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}` 방식으로 바꿀 수도 있어요.
3. **`pull-requests: read`만 있어요:** 쓰기 권한이 없으면 리뷰 결과가 PR 코멘트로 달리지 않고 Actions 로그에만 남을 가능성이 커요. PR에 코멘트로 받으려면 `pull-requests: write`가 필요합니다.
4. **모델이 `claude-opus-4-6`으로 고정돼 있어요** (46번째 줄): 구버전이라 최신 모델로 바꾸는 게 좋아요.
5. **`--permission-mode auto`인데 `--allowedTools`가 없어요:** Claude가 실행하는 도구에 제한이 따로 없고, 막는 건 안전성 검사뿐이에요. PR 내용으로 프롬프트 인젝션이 들어올 여지가 있어서, 리뷰 용도라면 읽기 위주 도구로 범위를 좁히는 편이 안전합니다.

참고로 지금 이 레포에는 `.github/` 폴더도 없고 remote도 연결돼 있지 않아요. 파일을 실제로 동작시키려면 `.github/workflows/` 아래에 있어야 합니다.

원하시면 `.github/workflows/claude-code-review.yml`로 옮기면서 위 항목들(러너, 권한, 모델, 인증 방식)을 우리 환경에 맞게 고쳐드릴게요. 러너와 인증을 어떤 방식으로 갈지만 알려주세요.