## 결론

`uv pip compile --universal`에서 기존 출력 파일(`requirements.txt`)에 있던 pin 중, 마커가 **절대 참이 될 수 없는** 것(예: `sys_platform == 'linux' and sys_platform == 'win32'`)은 이제 preference로 쓰지 않습니다. 이전에는 이런 pin도 preference로 남았고, 그 때문에 yanked 버전이 선택될 수 있었습니다. 코드 변경은 `preferences.rs`의 5줄이고, 나머지는 회귀 테스트 1개입니다.

## 동작 / 구조

배경부터 짚겠습니다. **yanked**는 PyPI 등에서 "철회된" 릴리스를 뜻합니다. 기본적으로 resolver는 이 버전을 고르지 않습니다. 다만 기존 출력 파일이 이미 그 버전을 pin하고 있으면 예외로 허용합니다(테스트 doc comment와 PR 본문의 설명, `changes.diff:25`, `PR.md:11`).

1. `uv pip compile requirements.in -o requirements.txt`를 실행하면, 이미 있는 `requirements.txt`의 pin을 읽어 `Preference`로 만듭니다.
2. 만들어진 `Preference`는 resolver에서 두 가지 역할을 합니다. 그 버전을 우선 고르게 하고, yanked 버전이라도 허용되게 합니다.
3. `--universal`은 특정 플랫폼이 아니라 모든 환경을 대상으로 resolve합니다. 그래서 pin의 마커를 현재 환경에 대입해 걸러낼 수 없습니다. 원래 있던 위쪽 early return(`return Ok(None);`, `changes.diff:6`)이 이런 universal 상황에서는 이 pin을 거르지 못한 것으로 보입니다(추정, 아래 판단 참고).
4. 이번 PR은 `Preference`를 만드는 `impl Preference` 블록 안에 검사를 하나 추가했습니다. `requirement.marker.is_false()`이면 `Ok(None)`을 반환합니다. 즉 그 pin은 preference가 되지 않습니다(`changes.diff:9-12`).
5. 그 결과 yanked 허용 예외가 걸리지 않습니다. resolver는 yanked가 아닌 버전을 고릅니다.

```mermaid
flowchart LR
  A["기존 requirements.txt<br/>a==1.0.0 ; linux and win32"] -->|pin 한 줄| B["impl Preference<br/>(Requirement → Preference)"]
  B -->|"marker.is_false() == true"| C["Ok(None): 버림 (신규)"]
  B -->|그 외 pin| D["Preferences"]
  D -->|"선호 버전 + yanked 허용"| E[Resolver]
  F["requirements.in: a"] -->|요구사항| E
  E -->|"pin 없음 → yanked 제외"| G["출력: a==0.1.0"]
```

**구체적인 전/후** (테스트 `universal_inactive_yanked_preference`, `changes.diff:30-58`)
- 입력은 `requirements.in`에 `a`, 기존 `requirements.txt`에 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`입니다. 패키지 index는 packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any.toml`이고, 여기서 1.0.0은 yanked, 0.1.0은 정상 버전입니다(`changes.diff:26-27`, `:32`).
- 전: 거짓 마커 pin이 preference로 쓰여 yanked `a==1.0.0`이 선택됐습니다. 이 동작은 PR 본문과 테스트 주석이 설명하는 내용이고, diff에 변경 전 snapshot은 없습니다.
- 후: `a==0.1.0`, `exit_code: 0` (`changes.diff:46-50`). 이 snapshot은 확인했습니다.

## 근거

- **확인함**: 추가된 검사는 `requirement.marker.is_false()` 하나이고, 주석은 "A false marker cannot select this pin, even during universal resolution."입니다(`changes.diff:9-12`).
- **확인함**: 테스트는 `#[cfg(feature = "test-universal")]` 아래에서만 돕니다(`changes.diff:28`).
- **확인함**: 이 테스트는 `linux and win32` 같은 모순 마커를 `is_false()`가 실제로 false로 판정한다는 것도 함께 보여줍니다. 그렇지 않았다면 snapshot이 0.1.0이 될 수 없습니다.
- **원문 주장** (konstin, PR 본문): 기존 출력 파일의 pin을 재사용하는 이유가 yanked 버전 허용이고, 마커가 절대 매치될 수 없는 pin이 yanked 버전 선택의 근거가 되면 안 된다는 설명입니다.

## 판단

- **왜 필요했나 (판단)**: 거짓 마커를 가진 pin은 어떤 환경에도 설치되지 않습니다. 그런데도 이 pin이 "사용자가 이미 이 yanked 버전을 받아들였다"는 신호로 쓰였습니다. 그 결과 실제로는 어디에도 쓰이지 않던 pin 때문에 모든 플랫폼에서 철회된 버전이 선택됐습니다. 이 수정은 그런 근거 없는 opt-in을 막습니다.
- **부작용은 거의 없음 (판단)**: 버려지는 것은 어떤 환경에서도 적용되지 않는 pin뿐입니다. 그래서 정상 pin의 선호 동작은 바뀌지 않습니다. 대신 yanked 허용만이 아니라 "이 버전을 선호"하는 효과도 같이 사라지는데, 애초에 적용될 곳이 없는 pin이라 문제가 되지 않습니다.
- **범위의 한계 (판단)**: `is_false()`는 마커가 논리적으로 항상 거짓인 경우만 잡습니다. 마커가 이론상 참이 될 수는 있지만 사용자가 지정한 대상 환경(예: `environments` 설정)과는 겹치지 않는 경우는 이 diff로 처리되지 않습니다. 실제로 그런 경로가 따로 있는지는 diff 밖이라 확인하지 못했습니다.
- **확인 안 됨**: 위쪽 early return(`changes.diff:6`)이 정확히 어떤 조건인지는 hunk에 보이지 않습니다. non-universal 모드에서 마커를 현재 환경으로 평가해 거르는 로직이 이미 있어서 그 경우는 원래 문제가 없었으리라고 추정합니다. 근거는 주석의 "even during universal resolution"이라는 표현뿐입니다.
- **확인 안 됨**: 이런 모순 마커 pin이 실제로 어떻게 생기는지(손으로 고친 경우인지, 이전 uv 출력이 마커를 합치다 생긴 것인지)는 PR에 설명이 없습니다.

## 읽은 범위

`materials/pr-23394/PR.md`와 `changes.diff`는 전부 읽었습니다. `preferences.rs`의 전체 함수와 주변 코드를 보려고 GitHub에서 원본을 받으려 했지만, 네트워크 요청이 거부되어 diff hunk 밖의 코드는 읽지 못했습니다.