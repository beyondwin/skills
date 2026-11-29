**결론**

PR이 열리거나 새 커밋이 push될 때마다 Claude가 PR을 자동으로 리뷰하게 하는 GitHub Actions workflow입니다. 우리 레포에 넣을 수는 있습니다. 다만 파일만 복사하면 돌지 않습니다. 이 파일은 레포에 없는 runner, allow list 파일, 변수 4개, Anthropic 쪽 federation 설정을 전제로 하기 때문입니다. 지금 레포에는 `.github/` 디렉터리가 아예 없고, 이 파일 하나만 있습니다.

**동작 순서**

1. **트리거**: `pull_request`의 `opened`, `synchronize`에서 실행됩니다 (`claude-code-review.yml:3-5`). `synchronize`는 PR 브랜치에 push가 올 때마다 발생합니다. 그래서 커밋마다 리뷰가 한 번씩 돕니다. `paths` 필터는 주석 처리돼 있어서 모든 파일 변경이 대상입니다 (`:6-11`).
2. **fork PR 제외**: PR head 레포가 이 레포와 같을 때만 job이 실행됩니다 (`:16`). 외부 fork에서 온 PR은 리뷰하지 않습니다.
3. **runner**: `runs-on: ubuntu-24.04-firewall`입니다 (`:19`). 주석에 따르면 외부로 나가는 트래픽을 `.github/egress-firewall.yaml`의 allow list로 거르는 runner입니다 (`:17-18`).
4. **권한**: `contents`, `pull-requests`, `issues`는 모두 `read`이고, `id-token`만 `write`입니다 (`:20-24`). `id-token: write`는 OIDC 토큰을 발급받는 데 필요합니다.
5. **checkout**: `fetch-depth: 1`로 PR head 커밋 하나만 받습니다 (`:27-30`).
6. **Claude 실행**: `anthropics/claude-code-action@v1`을 씁니다 (`:34`).
   - 인증은 API key 대신 Workload Identity Federation 방식입니다. workflow의 OIDC 토큰을 수명이 짧은 access token으로 교환합니다 (`:36-42`). 여기에 필요한 ID 4개는 `vars.ANTHROPIC_*`, 즉 secret이 아니라 레포 변수에서 읽습니다.
   - `claude_args: --model claude-opus-4-6 --permission-mode auto`입니다 (`:46`). 주석에 따르면 권한이 필요한 tool 호출은 Claude Code의 safety review를 통과해야만 실행됩니다. `--allowedTools` 목록은 따로 주지 않았습니다 (`:44-45`).
   - `prompt`는 코드 품질, 버그, 성능, 보안, 테스트 커버리지 다섯 가지를 리뷰하라는 고정 지시문입니다 (`:49-57`). `@claude` 멘션 없이 바로 실행됩니다.

**판단**

- **그대로 복사하면 job이 안 뜰 가능성이 큽니다 (판단).** `ubuntu-24.04-firewall`은 제가 아는 표준 GitHub-hosted runner label 목록에는 없습니다 (`배경지식`, GitHub Actions 문서 기준). 조직에 이 label을 가진 runner가 없으면 job은 실패하지 않고 runner를 계속 기다립니다. 또 주석이 가리키는 `.github/egress-firewall.yaml`도 이 레포에 없습니다. 그래서 이 workflow의 네트워크 차단이 실제로 무엇을 막는지는 이 자료만으로 확인할 수 없습니다.
- **인증 입력값 4개는 제가 확인하지 못했습니다.** `anthropic_federation_rule_id` 등의 입력을 `claude-code-action@v1`이 지원하는지는 action 저장소를 열어보지 않아 모릅니다. 제가 아는 일반적인 설정은 `anthropic_api_key` secret을 쓰는 방식입니다 (`배경지식`). 쓰려면 Anthropic 콘솔에서 federation rule과 service account를 먼저 만들어야 합니다 (추정).
- **리뷰 결과가 PR에 올라오는지 미리 확인해야 합니다.** workflow 권한은 `pull-requests: read`뿐입니다. 공식 예제에서는 댓글을 Claude GitHub App 토큰으로 달고, 댓글용 tool을 `--allowedTools`로 열어 줍니다 (`배경지식`). 이 파일은 그 목록 없이 `auto` 모드에 맡깁니다. 그래서 댓글이 실제로 달리는지는 테스트 PR 하나로 확인하는 게 맞습니다 (판단).
- **보안 면은 비교적 보수적입니다.** fork PR은 제외되고, 레포 권한은 read뿐이며, egress 필터 runner를 전제합니다. 남는 위험은 PR 본문이나 diff에 심어 둔 지시문(prompt injection)입니다. 이 경우에도 막는 장치는 `auto` 모드의 safety review와 egress allow list 두 가지뿐입니다.
- **비용과 기타 사소한 점**
  - `concurrency` 설정이 없습니다. 그래서 push를 연달아 하면 리뷰가 커밋 수만큼 따로 돕니다. draft PR도 대상입니다.
  - 모델이 `claude-opus-4-6`으로 고정돼 있습니다. 현재 최신은 Opus 5.5(`claude-opus-5-5`)입니다 (`배경지식`).
  - `:15` 주석은 fork에 "secrets"가 없어서 제외한다고 설명합니다. 그런데 이 파일은 secret을 쓰지 않습니다. fork 제외가 필요한 실제 이유는 fork PR에 OIDC 토큰이 발급되지 않기 때문일 것입니다 (추정).

**적용** (우리 레포 기준, 추정)

1. 파일을 `.github/workflows/claude-code-review.yml`로 옮깁니다. `materials/` 아래에 있으면 Actions가 인식하지 않습니다.
2. 인증 방식을 둘 중 하나로 정합니다.
   - federation을 쓰려면 Anthropic 쪽에 rule을 만들고 레포 Variables에 `ANTHROPIC_*` 4개를 등록합니다.
   - 아니면 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}`로 바꿉니다.
3. runner를 정합니다. firewall runner가 없으면 `ubuntu-latest`로 바꿉니다. 그러면 egress 필터 보호가 없어진다는 점은 감수해야 합니다.
4. Claude GitHub App을 레포에 설치하고, 테스트 PR로 리뷰 댓글이 실제로 달리는지 확인합니다.
5. 필요하면 아래를 추가합니다.
   - `concurrency: { group: claude-review-${{ github.event.pull_request.number }}, cancel-in-progress: true }`
   - 모델 버전 변경
   - `paths` 필터

**읽은 범위**: `materials/workflows/claude-code-review.yml` 전체를 읽었습니다. 이 레포에는 다른 파일이 없습니다. `anthropics/claude-code-action` 저장소와 문서는 열어보지 않았고, `.github/egress-firewall.yaml`은 레포에 없습니다.