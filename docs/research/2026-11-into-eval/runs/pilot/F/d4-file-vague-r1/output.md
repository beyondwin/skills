이 파일은 PR이 열리거나 새 커밋이 push될 때마다 Claude가 PR을 자동으로 리뷰하게 하는 GitHub Actions 워크플로우예요. 지금은 `materials/workflows/` 안에 있어서 아무 동작도 안 하고, `.github/workflows/`로 옮겨야 실행됩니다.

## 하는 일
- **트리거**: PR 생성(`opened`)과 PR에 새 커밋 push(`synchronize`) 시 실행
- **포크 PR 제외**: 같은 레포 브랜치에서 온 PR에만 돌아요 (`claude-code-review.yml:16`)
- **인증**: API 키를 쓰지 않고 Workload Identity Federation 방식이에요. GitHub OIDC 토큰을 단기 토큰으로 바꿔서 씁니다 (`:36-42`)
- **실행**: `anthropics/claude-code-action@v1`로 `claude-opus-4-6` 모델이 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 리뷰해요

## 그대로 넣으면 걸리는 점

1. **리뷰 결과가 PR에 안 올라갈 가능성이 커요.** 권한이 `pull-requests: read`뿐이고(`:22`), 프롬프트에도 PR에 코멘트를 달라는 지시가 없어요. 이대로면 리뷰가 Actions 로그에만 남을 수 있어요. 코멘트로 받으려면 `pull-requests: write`를 주고, 프롬프트에 코멘트를 달라는 지시를 넣어야 해요.
2. **러너 라벨 `ubuntu-24.04-firewall`(`:19`)이 우리 쪽에서 쓸 수 있는지 확인해야 해요.** 일반 GitHub 호스티드 러너 라벨이 아니에요. 이 라벨의 러너가 없으면 job이 시작도 못 하고 대기 상태로 남아요. 주석에 나온 `.github/egress-firewall.yaml`도 이 레포에는 없어요.
3. **미리 세팅할 게 있어요.** Anthropic 쪽에서 federation rule과 서비스 계정을 만들고, 레포 Variables에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` 네 개를 등록해야 해요. 하나라도 빠지면 인증에서 실패해요.
4. **모델이 구버전이에요.** `claude-opus-4-6` 대신 `claude-opus-5-5` 같은 최신 모델로 바꾸는 걸 추천해요.
5. **비용**: push할 때마다 전체 리뷰가 돌아요. 주석 처리된 `paths:` 필터(`:7-11`)를 우리 언어와 디렉토리에 맞게 켜 두면 비용을 꽤 줄일 수 있어요.
6. 사소한 거지만, 보안 정책이 엄격한 팀이면 `actions/checkout@v4`를 커밋 SHA로 고정하는 게 좋아요.

보안 쪽 기본기는 괜찮아요. `pull_request_target`가 아니라 `pull_request`를 쓰고, 포크 PR을 막고, 장기 API 키도 안 써요.

## 결론
넣어도 되는데, 그대로 복사만 하면 실행이 안 되거나 돌아도 PR에서 결과가 안 보일 가능성이 커요. 최소한 1~3번은 처리해야 해요. 하나 확인할 게 있는데, 이 파일을 이 문서 레포에 쓰려는 건가요, 아니면 다른 서비스 레포에 넣으려는 건가요? 지금 레포에는 이 파일밖에 없어요.

대상 레포랑 쓰는 언어를 알려주시면 1, 4, 5번을 반영해서 `.github/workflows/`에 넣을 버전으로 고쳐 드릴게요. 액션 입력 이름이 v1 기준으로 맞는지 원본 `action.yml`과 비교해 보려고 했는데, 네트워크 요청이 거부돼서 확인하지 못했어요.