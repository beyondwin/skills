## 요약

`uv pip compile --universal`에서 기존 출력 파일(`requirements.txt`)에 있는 pin의 marker가 **어떤 환경에서도 참이 될 수 없는 경우**, 그 pin을 preference로 쓰지 않게 막은 PR입니다. 그런 pin 때문에 yanked 버전이 선택되는 문제가 있었습니다.

## 배경: preference와 yanked 버전

- `uv pip compile -o requirements.txt`를 실행하면 uv는 기존 출력 파일의 pin을 **preference**로 읽습니다. 이전 결과를 최대한 유지하려는 목적입니다.
- 원래 yanked 버전은 후보에서 빠집니다. 다만 **기존 출력 파일이 이미 그 버전을 pin하고 있으면 예외로 허용**합니다. PR 설명의 "reuse pins ... to allow yanked versions"가 이 부분입니다.

## 문제

`--universal`은 모든 플랫폼을 대상으로 한 번에 resolve하는 모드입니다. 그래서 pin의 marker를 현재 환경 기준으로 평가해서 걸러내지 않습니다. 그 결과 아래 같은 pin도 preference로 등록됐습니다.

```
a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
```

Linux이면서 동시에 Windows인 플랫폼은 없으니 이 marker는 항상 거짓입니다. uv의 marker 대수에서는 이런 식이 `false`로 정규화됩니다. 실제로는 어디에도 적용되지 않는 pin인데도, 이 pin이 있다는 이유만으로 yanked `1.0.0`이 허용돼 선택될 수 있었습니다.

## 변경 내용

**1. `crates/uv-resolver/src/preferences.rs` (+5)**

```rust
// A false marker cannot select this pin, even during universal resolution.
if requirement.marker.is_false() {
    return Ok(None);
}
```

`Preference`를 만드는 단계에서 marker가 `false`이면 preference를 만들지 않습니다. 바로 위에도 `return Ok(None)`으로 끝나는 기존 필터가 있지만, diff 문맥에는 그 조건이 보이지 않습니다. 이번 체크는 그 뒤에 universal 모드에서도 적용되는 조건 하나를 더한 것입니다.

**2. 테스트 `universal_inactive_yanked_preference` (+35)**

- packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any`를 씁니다. 여기서 `a`는 `0.1.0`(정상)과 `1.0.0`(yanked) 버전이 있습니다.
- 기존 `requirements.txt`에 위의 모순 marker가 붙은 `a==1.0.0` pin을 넣어 둡니다.
- `--universal`로 compile하면 yanked가 아닌 `a==0.1.0`이 선택되는지 snapshot으로 확인합니다.

## 의의

변경은 작지만, "기존 pin이 있으면 yanked도 허용"이라는 예외가 **실제로 적용될 수 있는 pin에만** 동작하도록 범위를 좁혔습니다. 결과적으로 의미 없는 pin 때문에 yanked 패키지가 lock 결과에 들어오는 일을 막습니다.

참고로 `is_false()`는 정규화했을 때 완전히 `false`가 되는 marker만 걸러냅니다. 일부 플랫폼에서만 참인 marker의 pin은 지금처럼 preference로 남습니다. 이 동작은 PR에 있는 5줄로 판단한 것이고, 주변 코드는 받아온 자료에 없어서 직접 확인하지 못했습니다.