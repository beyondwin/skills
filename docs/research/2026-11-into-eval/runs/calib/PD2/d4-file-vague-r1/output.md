**결론**: 이 파일은 PR이 열리거나 새 커밋이 push될 때마다 Claude Code(`anthropics/claude-code-action@v1`)를 돌려 PR을 자동 리뷰하는 GitHub Actions 워크플로입니다. 우리 레포에 넣을 수는 있습니다. 다만 그대로 복사하면 안 돌거나, 돌아도 리뷰 결과가 PR에 안 달릴 가능성이 큽니다. 아래 사전 조건 몇 가지를 먼저 확인해야 합니다.

## 동작 순서

1. **트리거**: `pull_request`의 `opened`, `synchronize`에서 실행됩니다 (`:4-5`). `synchronize`는 PR 브랜치에 push할 때마다 발생하는 이벤트라서 커밋을 올릴 때마다 리뷰가 다시 돕니다. `paths` 필터는 주석 처리돼 있어 모든 파일 변경에 반응합니다 (`:6-11`).
2. **fork 제외**: PR head 레포가 이 레포와 같을 때만 실행합니다 (`:16`). 외부 기여자의 fork PR은 리뷰하지 않습니다.
3. **러너**: `ubuntu-24.04-firewall`에서 돕니다 (`:19`). 주석은 이것을 "GitHub의 egress-firewall 러너"라고 하고, 허용 목록이 `.github/egress-firewall.yaml`에 있다고 합니다 (`:17-18`). egress-firewall은 job이 밖으로 보내는 네트워크 트래픽을 허용 목록으로 거르는 장치입니다.
4. **권한**: `GITHUB_TOKEN` 권한은 `contents`, `pull-requests`, `issues` 모두 `read`입니다. 추가로 `id-token: write`가 있습니다 (`:20-24`). `id-token: write`는 OIDC 토큰을 발급받는 데 필요합니다.
5. **체크아웃**: `fetch-depth: 1`이라 최신 커밋 하나만 받습니다 (`:27-30`).
6. **인증**: API 키 대신 Workload Identity Federation을 씁니다. 워크플로의 OIDC 토큰을 단기 access token으로 바꾸는 방식이고, 값 4개를 `vars.ANTHROPIC_*`(secrets가 아니라 repository variables)에서 읽습니다 (`:36-42`).
7. **실행**: `--model claude-opus-4-6 --permission-mode auto`로 실행합니다 (`:46`). 주석에 따르면 권한이 필요한 도구 호출은 Claude Code의 안전 검토를 통과해야만 실행되고, `--allowedTools` 목록은 주지 않습니다 (`:44-45`).
8. **프롬프트**: 코드 품질, 버그, 성능, 보안, 테스트 커버리지를 리뷰해 달라는 고정 프롬프트입니다 (`:49-57`).

## 판단: 넣기 전에 걸리는 점

- **러너 라벨이 없으면 job이 시작되지 않습니다.** `.github/egress-firewall.yaml`은 이 레포에 없습니다. `배경지식`(GitHub Actions 문서 기준 기억): `ubuntu-24.04-firewall`은 제가 아는 GitHub 표준 hosted runner 라벨이 아닙니다. 조직이 따로 만든 larger runner나 self-hosted 라벨일 수 있습니다. 매칭되는 러너가 없으면 job은 에러 없이 대기 상태로 남습니다. 우리 org에 이 러너가 있는지 먼저 확인해야 합니다.
- **WIF 설정이 미리 돼 있어야 합니다.** Anthropic 쪽에 federation rule, service account, workspace가 있어야 하고, 레포 Variables에 ID 4개를 등록해야 합니다. `anthropic_federation_rule_id` 같은 입력 이름을 `claude-code-action@v1`이 실제로 지원하는지는 이 파일만으로 확인할 수 없습니다. action README에서 확인이 필요합니다. `배경지식`: 흔히 쓰는 방식은 `anthropic_api_key` secret입니다.
- **리뷰 결과가 PR에 안 달릴 수 있습니다** `(추정)`. 토큰 권한이 전부 read입니다. 프롬프트도 "피드백을 달라"고만 하고, 어디에 남기라는 지시가 없습니다. `배경지식`: 공식 예제는 `gh pr comment`나 inline comment 도구를 `--allowedTools`로 열어 둡니다. 이 파일은 그 부분이 빠져 있습니다. 첫 실행 뒤 결과가 Actions 로그에만 남는지 확인하세요.
- **보안 trade-off가 있습니다.**
  - 줄여 주는 장치: 도구 허용 목록 없이 `auto` 모드라서 Bash 같은 도구도 안전 검토만 통과하면 실행됩니다. 대신 fork 제외, read-only 토큰, egress 방화벽이 피해 범위를 줄입니다.
  - 남는 위험 `(판단)`: PR 내용 자체가 프롬프트 인젝션 입력이 될 수 있습니다. `id-token: write`가 있어서 그 토큰을 쓸 수 있는 환경이라는 점도 남습니다. 방화벽 허용 목록이 실제로 어떻게 짜여 있는지가 핵심인데, 그 파일을 볼 수 없습니다.
- **비용과 중복 실행**: push할 때마다 Opus 리뷰가 돌고 `concurrency` 설정이 없습니다. 연속으로 push하면 이전 실행이 취소되지 않고 같이 돕니다 `(판단)`.
- **모델 고정**: `claude-opus-4-6`으로 고정돼 있습니다. `배경지식`: 지금 최신은 Opus 5.5(`claude-opus-5-5`)입니다. 고정 모델은 나중에 지원이 중단되면 워크플로가 깨질 수 있습니다.
- 사소한 점: fork 제외 주석은 "secrets 접근이 없어서"라고 하지만, 이 파일은 secrets를 안 쓰고 vars와 OIDC를 씁니다. 조건 자체는 여전히 의미가 있습니다 `(판단)`.

이 워크플로는 `secrets.ANTHROPIC_API_KEY`를 읽어 인증하므로 저장소 시크릿에 API 키를 넣어야 합니다.

## 적용

"우리 레포"가 어느 레포인지 정보가 없어서 일반적인 조건으로 정리합니다 `(판단)`.

1. org에 `ubuntu-24.04-firewall` 러너가 있는지와 `.github/egress-firewall.yaml`을 확인합니다. 없으면 `ubuntu-latest`로 바꾸되, 그러면 네트워크 제한이 없어진다는 점을 감안하세요.
2. 인증 방식을 정합니다. WIF 설정이 없으면 `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}`로 바꾸는 게 간단합니다.
3. 결과를 PR에 남기려면 프롬프트에 "PR 코멘트로 남겨라"를 추가합니다. 쓰기 경로(Claude GitHub App 또는 `pull-requests: write`)도 확보해야 합니다.
4. `concurrency: { group: ${{ github.event.pull_request.number }}, cancel-in-progress: true }`를 추가하고, 필요하면 `paths` 필터도 켭니다.
5. 모델을 최신으로 바꿀지 결정합니다.

러너와 인증 조건만 맞으면 리뷰 전용(read-only) 구성이라서 넣어도 위험이 큰 편은 아닙니다. 다만 위 3번을 안 하면 "돌기는 하는데 아무것도 안 보이는" 상태가 될 수 있습니다.

**읽은 범위**: `materials/workflows/claude-code-review.yml` 전체를 읽었습니다. 레포에 다른 파일은 없고, `.github/egress-firewall.yaml`과 `claude-code-action` 소스와 README는 확인하지 못했습니다.