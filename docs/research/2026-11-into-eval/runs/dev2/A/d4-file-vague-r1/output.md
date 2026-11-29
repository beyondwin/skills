## 이 파일이 하는 일

PR이 열리거나 새 커밋이 push될 때마다 Claude가 자동으로 코드 리뷰를 돌리는 **GitHub Actions 워크플로우**예요. 공식 `anthropics/claude-code-action@v1`을 씁니다.

- **트리거:** PR `opened`, `synchronize` (`claude-code-review.yml:3-5`)
- **포크 PR은 건너뜀:** 포크에서는 secret/OIDC를 쓸 수 없어서요 (`:16`)
- **인증:** API 키 대신 OIDC 토큰을 단기 토큰으로 교환하는 Workload Identity Federation 방식 (`:36-42`)
- **리뷰 내용:** 코드 품질, 버그, 성능, 보안, 테스트 커버리지 (`:49-57`)

## 레포에 넣어도 되냐

넣는 것 자체는 괜찮아요. 다만 지금 그대로 복사하면 동작하지 않거나 기대와 다르게 돌 수 있는 부분이 있어요.

1. **위치를 옮겨야 해요.** GitHub은 `.github/workflows/` 아래 파일만 실행해요. 지금은 `materials/`에 있어서 아무 효과가 없어요.
2. **리뷰 코멘트를 못 달 가능성이 커요.** `pull-requests: read`만 줬기 때문에 (`:22`) Claude가 PR에 코멘트를 쓸 수 없어요. 리뷰는 Actions 로그에만 남을 거예요. PR에 결과를 남기려면 `pull-requests: write`가 필요하고, 프롬프트에 "PR에 코멘트로 남겨라" 같은 지시도 넣는 게 좋아요.
3. **runner 라벨 확인이 필요해요.** `ubuntu-24.04-firewall` (`:19`)은 기본 `ubuntu-latest`가 아니에요. 우리 org에 이 라벨이 없으면 job이 대기 상태로 계속 멈춰 있어요. 주석에 나오는 `.github/egress-firewall.yaml` 허용목록 파일도 레포에 없어요.
4. **사전 설정이 필요해요.** Anthropic 콘솔에서 federation rule과 service account를 만든 다음, 레포 Variables에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` 4개를 등록해야 해요. 더 간단하게 하려면 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}` 방식으로 바꿔도 돼요.
5. **모델이 예전 버전이에요.** `claude-opus-4-6` (`:46`) 대신 최신 `claude-opus-5-5`나, 비용을 줄이려면 `claude-sonnet-5-5`를 고려해보세요.
6. **비용이 들어요.** PR에 push할 때마다 실행돼요. 커밋이 잦으면 주석 처리된 `paths:` 필터를 켜거나 `opened`에서만 돌게 줄이는 걸 추천해요.
7. **권한 모드:** `--permission-mode auto`에 `--allowedTools`가 없어서, Claude가 안전성 검토를 통과한 도구는 다 쓸 수 있어요. `contents: read`이고 포크 PR은 제외돼서 위험은 제한적이에요. 그래도 꼭 필요한 도구만 허용하는 쪽이 더 안전해요.

원하시면 `.github/workflows/claude-code-review.yml`로 옮기면서 2번(코멘트 권한)과 5번(모델)을 고친 버전을 만들어 드릴게요. runner 라벨이랑 인증 방식(WIF와 API 키 중 어느 쪽인지)만 알려주세요.