## 결론

PR이 열리거나 새 커밋이 push될 때마다 GitHub Actions에서 Claude Code를 돌려 PR을 자동 리뷰하는 워크플로입니다. 레포에 넣을 수는 있습니다. 다만 그대로 복사하면 실행되지 않거나, 실행돼도 리뷰가 PR에 안 남을 가능성이 큽니다. 아래 전제조건 3~4개를 먼저 맞춰야 합니다.

## 동작

```mermaid
flowchart LR
  A[PR opened / synchronize] -->|event| B{head repo == 이 repo?}
  B -->|fork면 skip| X[종료]
  B -->|같은 repo| C[runner: ubuntu-24.04-firewall]
  C -->|fetch-depth 1| D[actions/checkout@v4]
  D --> E[anthropics/claude-code-action@v1]
  E -->|OIDC 토큰 → 단기 access token| F[Claude API]
  E -->|prompt + PR 컨텍스트| G[Claude Code<br/>claude-opus-4-6, permission-mode auto]
  G -->|리뷰 결과| H[PR 코멘트 또는 Action 로그]
```

1. **트리거**: `pull_request`의 `opened`, `synchronize` 이벤트입니다 (`:4-5`). PR을 처음 열 때와 커밋을 push할 때마다 돕니다.
2. **fork 차단**: `head.repo.full_name == github.repository`일 때만 실행합니다 (`:16`). fork PR에는 secret이 전달되지 않기 때문입니다.
3. **러너**: `ubuntu-24.04-firewall`에서 돕니다 (`:19`). 주석에는 "아웃바운드 트래픽을 allow list로 걸러 주는 GitHub egress-firewall 러너"라고 적혀 있습니다.
4. **권한**: `contents`, `pull-requests`, `issues`는 모두 `read`이고, `id-token`만 `write`입니다 (`:20-24`). `id-token: write`는 OIDC 토큰을 발급받는 데 필요합니다.
5. **인증**: API 키 대신 Workload Identity Federation을 씁니다. 워크플로가 받은 OIDC 토큰을 Anthropic 쪽의 단기 토큰으로 바꾸는 방식이고, 필요한 값 4개는 `vars.ANTHROPIC_*`(secret이 아닌 repo variable)에서 읽습니다 (`:39-42`).
6. **실행**: `--model claude-opus-4-6 --permission-mode auto`로 Claude Code를 띄우고, 코드 품질·버그·성능·보안·테스트 커버리지를 리뷰하라는 고정 프롬프트를 넘깁니다 (`:46-57`).

## 판단: 그대로 넣으면 걸리는 지점

**확인함 (파일에서 직접 본 것)**
- 러너 주석은 `.github/egress-firewall.yaml`에 allow list가 있다고 가정합니다 (`:18`). 그런데 이 레포에는 `.github/` 디렉터리 자체가 없습니다.
- `claude_args`에 `--allowedTools`가 없습니다 (`:45-46`). 어떤 도구를 쓸지는 auto 모드 판단에 전부 맡깁니다.
- 프롬프트는 "피드백을 달라"고만 하고, 결과를 어디에 남기라는 지시가 없습니다 (`:49-57`).
- `concurrency` 설정이 없습니다. 짧은 간격으로 여러 번 push하면 Opus 리뷰가 push 횟수만큼 따로 돕니다.

**원문 주장 (주석에만 근거가 있고 검증 못 한 것)**
- `ubuntu-24.04-firewall`이 GitHub이 제공하는 러너라는 설명 (`:17-19`). 제가 아는 GitHub-hosted 기본 라벨은 `ubuntu-24.04`, `ubuntu-latest` 같은 형태입니다. 여러분 org에 이 라벨의 러너가 없으면 job은 실패하지 않고 러너를 기다리며 queued 상태로 멈춥니다. org 설정에서 꼭 확인해 보세요.
- `anthropic_federation_rule_id` 같은 federation 입력과 `--permission-mode auto`의 동작 (`:36-46`). action 저장소의 `action.yml`을 직접 열어 확인하려 했지만 sandbox가 `raw.githubusercontent.com` 접근을 막아서 못 봤습니다. 제가 기억하는 이 action의 일반적인 인증 방식은 `anthropic_api_key`나 `claude_code_oauth_token`입니다. 쓰는 action 버전이 이 입력들을 지원하는지 확인이 필요합니다.

**판단 / 추정**
- **리뷰가 PR에 안 남을 수 있습니다.** `pull-requests: read`라서 `GITHUB_TOKEN`으로는 코멘트를 쓸 수 없습니다. 코멘트를 남기려면 보통 Claude GitHub App을 설치해서 그 토큰을 쓰고, 프롬프트에서 `gh pr comment`나 inline comment 도구를 쓰라고 지시합니다. 둘 다 없으면 결과는 Actions 로그에만 남을 가능성이 큽니다.
- **보안 경계는 넓습니다.** fork는 막혀 있어서 PR 작성자는 write 권한이 있는 내부 인원으로 한정됩니다. 하지만 PR 본문이나 코드 안에 Claude를 겨냥한 지시를 숨기면, auto 모드에서 Bash 같은 도구를 쓰게 만들 여지가 있습니다. 토큰 권한이 read 위주라 피해 범위는 제한적입니다. 그래도 `--allowedTools`로 `gh pr diff`, `gh pr view`, 코멘트 도구 정도만 허용하는 쪽이 더 안전합니다.
- **비용 / 모델**: push마다 Opus가 돕니다. `claude-opus-4-6`은 지금 기준으로 이전 세대입니다. 바꿀 때는 비용을 같이 따져 보는 게 좋습니다.
- `fetch-depth: 1`이라 로컬에서 base와 `git diff`는 안 됩니다. diff는 `gh` API로 가져와야 할 것으로 보입니다.

## 적용: 넣는다면 이 순서로

1. 파일을 `.github/workflows/claude-code-review.yml`로 옮깁니다. 지금 위치(`materials/`)에서는 GitHub이 인식하지 않습니다.
2. 인증 방식을 정합니다.
   - Anthropic 쪽에 federation rule과 service account를 만들 수 있다면, repo Variables에 `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID`를 등록합니다.
   - 그게 안 되면 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}`로 바꿉니다.
3. 러너를 정합니다. org에 `ubuntu-24.04-firewall`이 있으면 `.github/egress-firewall.yaml`도 함께 만들고, 없으면 `ubuntu-latest`로 바꿉니다. 바꾸면 egress 필터링은 없어집니다.
4. 결과를 남길 경로를 만듭니다. Claude GitHub App을 설치하고, 프롬프트에 "리뷰를 PR 코멘트로 남겨라"를 추가하고, `--allowedTools`로 필요한 도구만 열어 줍니다.
5. 선택 사항으로, `concurrency: { group: claude-review-${{ github.event.pull_request.number }}, cancel-in-progress: true }`와 `paths:` 필터(`:7-11`의 주석)를 켜서 비용을 줄입니다.

말씀하신 "우리 레포"가 이 레포가 아니라 다른 레포라면, 거기의 기존 `.github/workflows`와 러너 구성을 보여 주세요. 그 레포 기준으로 다시 맞춰 드리겠습니다.

## 읽은 범위

`materials/workflows/claude-code-review.yml` 전체와 레포 파일 목록을 읽었습니다. 레포에는 이 파일 하나뿐이고 `.github/`는 없습니다. `claude-code-action@v1`의 `action.yml`은 네트워크 차단으로 열지 못했습니다.