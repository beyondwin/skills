**결론**

`uv pip compile --universal`은 기존 출력 파일(`requirements.txt`)의 pin을 "선호 버전(preference)"으로 다시 씁니다. 이미 pin된 버전이면 yanked 릴리스도 허용합니다. 이 PR은 marker가 절대 참이 될 수 없는 pin을 preference에서 빼는 5줄짜리 수정입니다. 그런 pin 때문에 yanked 버전이 선택되는 일을 막으려는 것입니다.

**무엇이 바뀌었나**

1. **기존 동작 (PR 본문의 주장)**: 출력 파일에 이미 있는 pin은 preference로 쓰입니다. pin이 yanked 버전을 가리켜도 그 버전을 허용합니다. 이렇게 해야 한 번 고정한 yanked 버전이 다음 compile에서 갑자기 바뀌지 않습니다.
   - yanked는 PyPI 등에서 "철회됨" 표시가 붙은 릴리스입니다. 정확한 버전으로 콕 집어 요청하지 않으면 보통 선택되지 않습니다.
2. **추가된 검사** (`crates/uv-resolver/src/preferences.rs:62-65`): `impl Preference` 안에서 요구사항을 `Preference`로 바꾸는 함수에 조건이 하나 생겼습니다. `requirement.marker.is_false()`이면 `Ok(None)`을 반환합니다. 즉 그 pin은 preference가 되지 않습니다. 주석은 "A false marker cannot select this pin, even during universal resolution"입니다.
   - `--universal`은 특정 OS·Python 하나가 아니라 모든 플랫폼을 한 번에 커버하는 lock을 만드는 모드입니다. "even during universal resolution"이라는 표현을 보면, 이 모드에서는 marker를 현재 환경 기준으로 걸러내지 않아서 거짓 marker의 pin도 preference로 들어갔던 것 같습니다 (추정). 이 함수 앞부분에 있는 다른 `return Ok(None)` 조건들은 diff 문맥에 보이지 않아서 읽지 못했습니다.
3. **테스트** (`crates/uv/tests/pip_compile/pip_compile.rs:4043-4076`, `universal_inactive_yanked_preference`):
   - 패키지 인덱스는 packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any.toml`입니다. packse는 uv가 테스트용 가짜 패키지 인덱스를 만들 때 쓰는 도구입니다. 테스트 주석에 따르면 이 시나리오에서 `a`는 yanked인 1.0.0과 yanked가 아닌 0.1.0을 가집니다.
   - `requirements.in`에는 `a`만 있습니다. 기존 `requirements.txt`에는 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`가 있습니다. 한 플랫폼이 동시에 Linux이면서 Windows일 수는 없으므로 이 marker는 항상 거짓입니다.
   - `--universal`로 compile하면 결과는 `a==0.1.0`이고 exit code는 0입니다.

**왜 필요했나**

pin이 yanked 버전을 허용하는 근거는 "이 버전은 이미 쓰이고 있다"는 것입니다. 그런데 marker가 거짓인 pin은 어떤 플랫폼에도 설치되지 않습니다. 실제로 쓰인 적이 없는 pin입니다. 이런 pin이 yanked 허용 근거가 되면, 원래 피해야 할 yanked 버전이 모든 플랫폼용 결과에 들어갈 수 있습니다. PR 본문은 이렇게 말합니다: "A pin whose marker can never match should not opt us into a yanked version."

**판단**

- 테스트 snapshot은 수정 후 결과(`a==0.1.0`)만 보여 줍니다. 수정 전에 1.0.0이 선택됐다는 것은 테스트 주석("We should select the non-yanked 0.1.0 instead")과 PR 설명에서 끌어낸 추정입니다. diff로 직접 확인되지는 않습니다.
- `is_false()`는 marker 자체가 모순인 경우만 잡습니다. 테스트가 보여 주는 것도 `sys_platform` 두 값을 `and`로 묶은 경우 하나뿐입니다. marker 자체는 모순이 아니지만 프로젝트의 `requires-python` 범위와 겹치지 않는 경우가 있습니다. 예를 들어 `python_version < '3.8'` pin을 Python 3.12 이상 프로젝트에서 쓰는 경우입니다. 이런 경우까지 걸러지는지는 이 diff로 알 수 없습니다 (판단).
- pin이 어떤 경로로 거짓 marker를 갖게 되는지(손으로 편집했는지, 다른 도구가 썼는지)는 PR에 설명이 없습니다.

**읽은 범위**: `materials/pr-23394/PR.md`, `materials/pr-23394/changes.diff` 전체를 읽었습니다. diff 바깥의 `preferences.rs` 나머지 코드와 packse 시나리오 파일은 자료에 없어서 읽지 못했습니다.