**질문 정리:** 이 PR이 resolver의 어떤 동작을 바꿨는지, 그리고 왜 바꿔야 했는지 이해하고 싶으신 걸로 보고 답합니다.

## 결론

`uv pip compile`은 기존 출력 파일(`requirements.txt`)에 있는 pin을 "선호 버전(preference)"으로 다시 씁니다. 이 경로에서는 yanked 버전도 허용됩니다. 이 PR은 marker가 항상 거짓인 pin을 preference로 등록하지 않게 막습니다. 그래서 어느 플랫폼에도 적용될 수 없는 pin 때문에 yanked 버전이 선택되는 일이 없어집니다. 코드 변경은 `preferences.rs`에 추가된 5줄이 전부입니다.

## 어떻게 동작하나

용어 두 개를 먼저 정리합니다.
- **yanked**: 인덱스에서 "쓰지 말라"고 표시된 릴리스입니다. 보통 resolver는 이 버전을 고르지 않지만, `==`로 명시하면 허용합니다(배경지식, PEP 592).
- **marker**: `; sys_platform == 'linux'` 처럼 pin이 어떤 환경에 적용되는지 정하는 조건입니다.

새 검사는 현재 머신의 플랫폼을 기준으로 marker를 평가해서, 이 머신과 맞지 않는 pin을 버립니다.

1. **기존 pin 재사용.** `-o requirements.txt`로 기존 출력 파일을 주면, 그 안의 pin이 `Preference`로 변환됩니다. PR 본문은 이 재사용의 목적을 "yanked 버전을 허용하기 위해서"라고 설명합니다(`PR.md:11`). 이미 yanked 버전으로 고정해 둔 프로젝트가 다시 compile할 때 그 버전이 갑자기 빠지지 않게 하려는 것입니다.
2. **문제 상황.** 테스트가 만드는 입력은 다음과 같습니다(`changes.diff:37`).
   ```
   a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
   ```
   Linux이면서 동시에 Windows인 플랫폼은 없습니다. 그러니 이 pin은 어떤 환경에도 적용되지 않습니다. 그런데도 이 pin이 preference로 들어가면, `a` 1.0.0이 yanked여도 선택될 수 있는 근거가 됩니다.
3. **왜 `--universal`에서 문제가 되나.** 추가된 주석은 "A false marker cannot select this pin, even during universal resolution"입니다(`changes.diff:9`). universal resolution은 현재 머신이 아니라 모든 플랫폼을 대상으로 resolve합니다. 그래서 pin의 marker를 현재 환경에서 평가해 걸러내는 일이 일어나지 않는 것으로 보입니다(추정, 해당 분기 코드는 diff에 없습니다). "even"이라는 단어가 이 모드에서는 원래 marker로 걸러지지 않았다는 점을 시사합니다.
4. **수정.** `Preference` 생성 함수 안에, 기존 early-return 바로 뒤에 아래 체크가 추가됐습니다(`preferences.rs`, `changes.diff:10-12`).
   ```rust
   if requirement.marker.is_false() {
       return Ok(None);
   }
   ```
   marker가 항상 거짓이면 `Ok(None)`을 반환합니다. 즉 preference를 만들지 않습니다. 모순된 조건이 `is_false()`로 잡히는 이유는 uv가 marker를 정규화된 형태로 다루면서 `A and not-A` 같은 식을 false로 줄이기 때문입니다(배경지식, uv의 `MarkerTree` 설계). 테스트가 통과한다는 사실이 이 예시에서 그렇게 동작한다는 증거입니다.
5. **결과.** 새 테스트 `universal_inactive_yanked_preference`가 고정한 출력은 `a==0.1.0`입니다(`changes.diff:30, 50`). packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any`에서 1.0.0은 yanked이고 0.1.0은 yanked가 아닙니다. 그래서 preference가 없으면 정상 후보인 0.1.0이 선택됩니다.

**변경 전 동작은 추정입니다.** 테스트 snapshot은 변경 후 결과만 보여줍니다. 변경 전에는 같은 입력에서 yanked인 `a==1.0.0`이 선택됐을 것으로 보입니다. 근거는 PR 설명과 테스트 docstring의 "We should select the non-yanked 0.1.0 instead"입니다(`changes.diff:27`).

## 판단

리뷰어라면 하나는 짚을 것 같습니다(판단). `is_false()`는 **논리적으로 항상 거짓인** marker만 잡습니다. 예를 들어 `sys_platform == 'win32'` pin은 그 자체로는 참이 될 수 있습니다. 그런데 프로젝트가 Linux만 대상으로 하면 실제로는 적용되지 않습니다. 이런 pin은 여전히 preference로 남습니다. 테스트도 `--universal` 모드와 직접 의존성 한 개만 다룹니다. 또 이런 모순된 marker가 출력 파일에 어떻게 들어가게 되는지(수동 편집인지, 다른 도구가 만든 것인지)는 PR에 나와 있지 않습니다.

## 읽은 범위

`materials/pr-23394/PR.md`와 `changes.diff`를 전부 읽었습니다. diff 밖의 `preferences.rs` 코드(추가된 체크 앞에 있는 early-return 조건 포함)와 packse 시나리오 파일은 받은 자료에 없어서 읽지 못했습니다.