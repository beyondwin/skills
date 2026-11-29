## 결론

PR이 열리거나 새 커밋이 push될 때마다 GitHub Actions에서 Claude Code를 돌려 그 PR을 자동 리뷰하는 workflow입니다. 레포에 넣을 수는 있습니다. 다만 파일만 복사해서는 동작하지 않습니다. 이 파일은 runner 라벨, Anthropic 인증, 리뷰를 PR에 올리는 권한을 미리 갖춰 둔 환경을 전제로 합니다. 이 세 가지를 먼저 확인하세요.

## 동작

1. **트리거**: `pull_request`의 `opened`, `synchronize`에서 실행됩니다 (`:3-5`). 새 커밋이 push될 때마다 리뷰가 처음부터 다시 돕니다. `reopened`와 `ready_for_review`는 빠져 있습니다.
2. **fork 제외**: head 레포가 이 레포와 같을 때만 job이 돕니다 (`:16`). 외부 기여자가 fork에서 올린 PR은 리뷰하지 않습니다.
3. **runner**: `ubuntu-24.04-firewall`에서 돕니다 (`:19`). 주석에 따르면 나가는 트래픽을 `.github/egress-firewall.yaml`의 allow list로 거르는 runner입니다.
4. **권한**: `GITHUB_TOKEN`은 `contents`, `pull-requests`, `issues` 모두 `read`입니다. `id-token: write`만 열려 있습니다 (`:20-24`).
5. **checkout**: `fetch-depth: 1`로 최신 커밋 하나만 받습니다 (`:30`).
6. **Claude 실행**: `anthropics/claude-code-action@v1`이 실행됩니다 (`:34`).
   - 인증은 API key가 아닌 Workload Identity Federation(WIF)입니다 (`:36-42`). GitHub가 발급한 OIDC 토큰을 Anthropic에 넘기고 짧게 사는 access token으로 바꿉니다. 그래서 `id-token: write`가 필요합니다. 설정값 4개는 secret이 아닌 `vars.*`(레포/조직 변수)에서 읽습니다.
   - `claude_args: --model claude-opus-4-6 --permission-mode auto` (`:46`). 허용 tool 목록(`--allowedTools`)은 주지 않았습니다. 권한이 필요한 tool 호출은 Claude Code의 safety review를 통과해야 실행됩니다.
   - `prompt`는 품질, 버그, 성능, 보안, 테스트 커버리지를 보라는 일반 리뷰 지시입니다 (`:49-57`).

```mermaid
flowchart LR
  A[PR opened / push] -->|pull_request 이벤트| B{같은 레포 PR?}
  B -->|아니오: fork| X[skip]
  B -->|예| C[ubuntu-24.04-firewall runner]
  C -->|fetch-depth 1| D[checkout]
  C -->|OIDC JWT| E[Anthropic WIF]
  E -->|단기 access token| F[claude-code-action v1]
  D -->|작업 트리| F
  F -->|prompt + 도구 호출 auto 모드| G[Claude opus-4-6]
  G -->|리뷰 결과| H[PR 코멘트?]
```

마지막 화살표에 `?`를 붙인 이유는 아래 판단 2번에 있습니다.

## 근거

- **확인함** (파일에서 직접 읽음): 위 1~6번 전부.
- **확인함** (claude-api skill의 모델 표, 2026-11-03 기준): `claude-opus-4-6`은 아직 유효한 ID이고 가격은 $5/$25 per MTok입니다. 현재 Opus는 `claude-opus-5-5`이고 $4/$20로 더 쌉니다.
- **확인함** (같은 skill의 WIF 항목): WIF는 GA입니다. `FEDERATION_RULE_ID`와 `ORGANIZATION_ID`는 필수입니다. `SERVICE_ACCOUNT_ID`는 선택입니다. `WORKSPACE_ID`는 federation rule이 여러 workspace를 덮으면 필수입니다.
- **확인 못 함**: action의 입력 이름(`anthropic_federation_rule_id` 등)이 `claude-code-action@v1`에 실제로 있는지 보려고 `action.yml`을 받으려 했습니다. 네트워크 요청이 거부돼 열지 못했습니다.

## 판단: 그대로 넣으면 걸릴 지점

1. **runner 라벨** (추정, 가장 먼저 확인할 것): 제가 아는 GitHub-hosted runner 표준 라벨에 `ubuntu-24.04-firewall`은 없습니다. 이 파일을 만든 조직이 따로 구성한 runner일 수 있습니다. 우리 조직에 그 라벨이 없으면 job은 에러 없이 "Queued" 상태로 계속 머뭅니다. 조용히 깨지는 지점입니다. 참조하는 `.github/egress-firewall.yaml`도 `materials/`에 들어 있지 않습니다.
2. **리뷰가 PR에 실제로 올라가는지** (추정): `GITHUB_TOKEN` 권한이 전부 `read`라서 이 토큰으로는 코멘트를 달 수 없습니다. action이 OIDC로 Claude GitHub App 토큰을 따로 받아 쓰는 구조라면 올라갈 수 있습니다. 그 경우 App이 레포에 설치돼 있어야 합니다. 또 제 기억으로 공식 예제는 `gh pr comment` 같은 tool을 `--allowedTools`로 명시해 둡니다. 이 파일은 그 목록 없이 auto 모드의 판단에 맡깁니다. 리뷰는 돌았는데 PR에 아무것도 안 남는 상황이 생길 수 있으니 첫 실행 로그로 확인하세요.
3. **보안면** (판단): 이 파일은 PR 내용을 프롬프트 입력으로 받는 에이전트를 tool 허용 목록 없이 돌립니다. 대신 세 가지 완화책을 같이 둡니다.
   - fork PR 제외로 쓰기 권한 있는 사람만 트리거할 수 있습니다.
   - `GITHUB_TOKEN`이 read 전용입니다.
   - egress firewall로 밖으로 새는 경로를 좁힙니다.

   firewall runner 없이 일반 `ubuntu-latest`로 바꾸면 세 번째 방어선이 사라집니다. 그때는 `--allowedTools`로 tool을 좁히는 쪽을 권합니다.
4. **비용** (판단): push마다 Opus로 전체 리뷰를 다시 돕니다. `concurrency`가 없어서 연달아 push하면 리뷰가 겹쳐 돌고, draft PR도 리뷰합니다. 주석 처리된 `paths:` 필터(`:7-11`)도 꺼져 있습니다.
5. **fork 기여자** (판단): 오픈소스처럼 외부 PR이 주 경로인 레포라면 이 workflow는 거의 돌지 않습니다.

## 적용

`materials/`에는 이 파일 하나뿐이라 "우리 레포"의 구성은 보지 못했습니다. 아래는 일반적인 순서입니다.

1. 조직에서 `ubuntu-24.04-firewall` 라벨을 쓸 수 있는지 확인합니다. 없으면 표준 라벨로 바꾸고 3번의 tool 제한을 함께 넣습니다.
2. Anthropic Console에서 GitHub OIDC issuer용 federation rule을 만듭니다. 레포 Variables에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`를 넣고, 필요하면 `ANTHROPIC_WORKSPACE_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`도 넣습니다. WIF 대신 API key를 쓰기로 하면 action이 받는 입력이 달라지니 action README를 확인하세요.
3. Claude GitHub App 설치 여부를 확인하고, 리뷰가 PR에 올라가는 경로를 테스트 PR 하나로 검증합니다.
4. 넣을 때 같이 고칠 것들:
   - 모델을 `claude-opus-5-5`로 바꿉니다. 더 싸고 최신입니다.
   - job에 `concurrency: { group: review-${{ github.event.pull_request.number }}, cancel-in-progress: true }`를 넣습니다.
   - draft PR을 건너뛰려면 `if`에 `&& !github.event.pull_request.draft`를 붙이고, 트리거 types에 `ready_for_review`를 추가합니다.

## 읽은 범위

`materials/workflows/claude-code-review.yml` 전체(65줄)를 읽었습니다. 레포에는 이 파일 말고 다른 파일이나 `.github/`가 없습니다. `claude-code-action@v1`의 `action.yml`은 네트워크 요청이 거부돼 열지 못했습니다.