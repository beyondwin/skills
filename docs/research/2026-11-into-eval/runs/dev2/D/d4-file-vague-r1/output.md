## 결론

GitHub에서 PR이 열리거나 새 커밋이 push될 때마다 Claude(Opus 4.6)가 PR을 자동으로 리뷰하게 만드는 GitHub Actions 워크플로입니다. 다만 그대로 복사해 넣는 건 권하지 않습니다. 몇 군데 고쳐야 쓸 수 있습니다.

- **안 돌거나 결과가 안 남을 수 있는 부분이 있습니다.** runner 라벨, 인증용 변수 4개, 리뷰 결과를 어디에 남길지 정하는 부분입니다.
- **보안 설정이 느슨합니다.** 허용 도구 목록이 없고 `--permission-mode auto`를 씁니다.

"우리 레포"가 어느 레포인지는 몰라서 조건부로 답합니다. 지금 이 레포(`repo/`)에는 이 파일 하나만 있고 `.github/` 디렉터리는 없습니다.

## 동작 / 구조

1. **트리거** (`:3-5`): `pull_request` 이벤트 중 `opened`(PR 생성)와 `synchronize`(PR 브랜치에 새 push)에서 실행됩니다. `paths` 필터는 주석 처리돼 있어서 어떤 파일이 바뀌어도 돕니다.
2. **fork PR 제외** (`:16`): PR head 레포가 이 레포와 같을 때만 실행됩니다. 즉 이 레포에 브랜치를 push할 수 있는 사람의 PR만 리뷰합니다.
3. **runner** (`:19`): `ubuntu-24.04-firewall`. 주석에 따르면 외부로 나가는 트래픽을 `.github/egress-firewall.yaml`의 허용 목록으로 걸러 주는 runner입니다.
4. **권한** (`:20-24`): `GITHUB_TOKEN`은 `contents`, `pull-requests`, `issues` 모두 `read`입니다. `id-token: write`는 OIDC 토큰을 발급받으려고 둔 것입니다.
5. **checkout** (`:27-30`): `fetch-depth: 1`. 최신 커밋 하나만 받는 얕은 clone입니다.
6. **Claude 실행** (`:32-57`): `anthropics/claude-code-action@v1`이 실행됩니다.
   - 인증은 API 키 대신 Workload Identity Federation(WIF)으로 합니다. GitHub가 발급한 OIDC 토큰을 수명이 짧은 Anthropic 액세스 토큰으로 바꾸는 방식이고, 필요한 값 4개는 `vars.ANTHROPIC_*`에서 읽습니다 (`:39-42`).
   - `claude_args: --model claude-opus-4-6 --permission-mode auto` (`:46`)
   - `prompt`: 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 리뷰하라는 고정 문구입니다 (`:49-57`).

```mermaid
flowchart LR
  A[PR opened / synchronize] -->|이벤트| B{head repo == 이 repo?}
  B -->|아니오: fork| X[skip]
  B -->|예| C[ubuntu-24.04-firewall runner]
  C -->|fetch-depth 1| D[actions/checkout]
  C -->|OIDC 토큰 id-token: write| E[Anthropic WIF]
  E -->|단기 access token| F[claude-code-action@v1]
  D -->|작업 트리| F
  F -->|prompt + PR 코드| G[Claude opus-4-6, permission-mode auto]
  G -->|리뷰 결과| H[Actions 로그 / PR 코멘트?]
```

## 근거

- **확인함**: 트리거, fork 제외, 권한, 모델, permission mode, prompt 내용 (위 줄 번호).
- **확인함**: 파일이 참조하는 `.github/egress-firewall.yaml`은 이 레포에 없습니다. `git ls-files` 결과 이 yml 파일 하나뿐입니다.
- **원문 주장 (파일 주석)**: `ubuntu-24.04-firewall`이 "GitHub's egress-firewall runner"라는 설명 (`:17-18`). 이게 GitHub가 기본 제공하는 runner 라벨인지는 확인하지 못했습니다. 제가 아는 표준 라벨은 `ubuntu-24.04`, `ubuntu-latest` 같은 것들입니다. 라벨이 없는 환경이면 job이 runner를 못 잡고 대기하다 실패합니다.
- **원문 주장 (파일 주석)**: `anthropic_federation_rule_id` 등 WIF 입력값 4개를 `claude-code-action@v1`이 지원한다는 점 (`:36-42`). 액션의 실제 입력 목록은 열어 보지 않았습니다.

## 판단

**바로 넣으면 생길 수 있는 문제 (추정)**

1. **리뷰가 PR에 안 달릴 수 있습니다.** prompt에 결과를 어디에 남기라는 지시가 없고, PR 번호나 레포 이름도 넘기지 않습니다 (`:49-57`). 제가 아는 공식 예제는 prompt에 `PR NUMBER: ${{ github.event.pull_request.number }}`를 넣고 "`gh pr comment`로 코멘트를 남겨라"라고 지시합니다. 그래서 이 파일대로면 리뷰가 Actions 로그에만 남을 가능성이 있습니다. 실제로 한 번 돌려 봐야 압니다.
2. **diff를 직접 못 볼 수 있습니다.** `fetch-depth: 1`이라 base 브랜치가 없어서 runner 안에서 `git diff`를 할 수 없습니다. PR 정보는 액션이 넘겨주거나 `gh` 같은 도구로 가져와야 합니다.
3. **사전 준비가 없으면 첫 실행에서 실패합니다.** Anthropic 쪽에 WIF 연동이 설정돼 있어야 하고, 레포 Variables 4개, firewall runner, egress 허용 목록 파일도 있어야 합니다.

**보안 (판단)**

- **장점**
  - fork PR을 제외합니다.
  - `GITHUB_TOKEN`이 전부 read입니다.
  - 고정 API 키가 없습니다(WIF). 그래서 유출될 장기 secret이 없습니다.
  - egress firewall이 실제로 동작한다면 데이터 유출 경로가 줄어듭니다.
- **약점**
  - `--allowedTools` 목록이 없고 `--permission-mode auto`입니다 (`:44-46`). 도구 실행 여부를 Claude Code의 자동 안전 검사에 맡기는 구조입니다.
  - PR 안의 코드, 주석, 문서는 신뢰할 수 없는 입력입니다. 여기에 심어 둔 지시(prompt injection)가 도구 실행으로 이어질 수 있는 여지가 허용 목록 방식보다 큽니다.
  - 공식 예제처럼 `gh pr comment:*`, `gh pr diff:*`, `gh pr view:*` 정도로 허용 도구를 좁히는 쪽이 더 안전합니다.

**비용과 노이즈 (판단)**

- `synchronize`에도 반응하므로 push할 때마다 Opus 리뷰가 한 번씩 돕니다. 커밋을 자주 쪼개 push하는 팀이면 비용과 코멘트 양이 빠르게 늘어납니다.
- 대안으로는 `paths` 필터를 켜거나, `opened`에만 걸거나, `@claude` 멘션이 있을 때만 돌게 할 수 있습니다.

**모델**

- `claude-opus-4-6`은 구버전입니다. 지금 최신은 `claude-opus-5-5`입니다. 4.6이 아직 제공되는지는 확인하지 않았습니다.

## 적용

넣는다면 이 순서를 권합니다.

1. **runner**: firewall runner를 실제로 쓸 수 있는지 확인합니다. 안 되면 `ubuntu-latest`로 바꾸되, egress 필터링이 없어진다는 점은 감안해야 합니다.
2. **인증**:
   - 이미 Anthropic API 키를 쓰고 있으면 WIF 블록 대신 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}`를 쓰는 게 가장 간단합니다.
   - WIF를 쓰려면 Anthropic 콘솔에서 federation rule과 service account를 만들고, 그 ID 4개를 레포 Variables에 등록합니다.
3. **prompt**: 레포/PR 번호를 넘기고, 결과를 남길 방법을 명시합니다.
4. **권한**: `--permission-mode auto` 대신 `--allowedTools`로 허용 도구를 좁힙니다.
5. **트리거**: `paths` 필터를 켜거나 트리거를 줄여서 비용을 관리합니다.
6. **모델**: 모델 ID를 갱신합니다.
7. **시험 실행**: 먼저 테스트 PR 하나로 돌려 보고, 코멘트가 실제로 달리는지 확인한 다음 팀에 켭니다.

이 레포가 아니라 다른 레포에 넣으려는 거라면 레포를 알려 주세요. 그 레포의 기존 workflow와 언어에 맞춰 수정본을 만들어 드리겠습니다.

## 읽은 범위

`materials/workflows/claude-code-review.yml` 전체와 이 레포의 파일 목록을 읽었습니다. `claude-code-action`의 소스와 입력 목록, GitHub runner 라벨 문서는 열어 보지 않았습니다.