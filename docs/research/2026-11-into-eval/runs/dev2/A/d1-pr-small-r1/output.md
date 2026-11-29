이 PR(astral-sh/uv#23394, konstin 작성, 2026-11-24 머지)은 작습니다. 로직 변경 5줄에 테스트 35줄이 전부입니다.

## 배경: 기존 출력 파일의 pin을 왜 재사용하나

`uv pip compile -o requirements.txt`를 실행하면 uv는 기존 `requirements.txt`에 적힌 pin을 **preference**(선호 버전)로 읽어 들입니다. 이유는 두 가지입니다.
- 재컴파일할 때 버전이 불필요하게 바뀌지 않게 합니다.
- **yanked 버전을 허용합니다.** 원래 yanked 릴리스는 선택하지 않지만, 출력 파일에 이미 pin돼 있는 버전이면 사용자가 의도적으로 쓰고 있다고 보고 계속 허용합니다.

## 문제

`--universal` 모드는 모든 플랫폼과 파이썬 버전을 한꺼번에 해석합니다. 그래서 pin에 붙은 marker를 현재 환경 기준으로 걸러내지 않고 그대로 preference로 받아들입니다.

그런데 marker 중에는 **어떤 환경에서도 절대 참이 될 수 없는** 것이 있습니다. 테스트에 나온 예시가 그런 경우입니다.

```
a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
```

Linux이면서 동시에 Windows인 플랫폼은 없으니, 이 pin은 어떤 상황에서도 적용되지 않습니다. 그런데도 기존 코드는 이 pin을 preference로 등록했습니다. 그 결과 yanked된 `1.0.0`을 허용하는 근거로 쓰여 버렸습니다. 실제로는 아무 데서도 쓰이지 않는 pin 때문에 yanked 버전이 선택될 수 있었던 겁니다.

## 변경 내용

### 1. `crates/uv-resolver/src/preferences.rs`

출력 파일의 requirement로 `Preference`를 만드는 함수에 검사 하나가 추가됐습니다.

```rust
// A false marker cannot select this pin, even during universal resolution.
if requirement.marker.is_false() {
    return Ok(None);
}
```

marker가 정규화했을 때 항상 거짓(`is_false()`)이면 preference를 만들지 않고 `None`을 돌려줍니다. universal 모드라도 이런 pin은 무시됩니다.

참고로 diff 바로 위에 `return Ok(None);`으로 끝나는 기존 조기 반환이 하나 더 보입니다. 다만 diff에 그 조건문은 나오지 않아서 정확히 무엇을 검사하는지는 이 자료만으로는 확인할 수 없습니다.

### 2. 테스트 `universal_inactive_yanked_preference`

`crates/uv/tests/pip_compile/pip_compile.rs`에 추가됐고, `test-universal` feature가 켜져 있을 때만 돌아갑니다.
- packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any`를 씁니다. 패키지 `a`는 `0.1.0`(정상)과 `1.0.0`(yanked) 두 버전이 있습니다.
- 입력은 `requirements.in`에 `a`, 기존 `requirements.txt`에는 위의 불가능한 marker가 붙은 `a==1.0.0`입니다.
- 결과는 `--universal`로 컴파일했을 때 yanked가 아닌 **`a==0.1.0`이 선택되는지** 스냅샷으로 확인합니다.

## 한 줄 요약

universal 해석에서 marker가 항상 거짓인 pin은 실제로 쓰일 일이 없으므로 preference로 취급하지 않게 했습니다. 이렇게 해서 쓰이지도 않는 pin이 yanked 버전을 허용하는 근거가 되는 문제를 막았습니다.