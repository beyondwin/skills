## 요약

`uv pip compile --universal`에서, 마커가 절대 참이 될 수 없는(unsatisfiable) 기존 핀이 yanked 버전을 끌고 들어오던 문제를 고친 PR입니다. 코드 변경은 5줄짜리 early return 하나이고, 나머지는 회귀 테스트입니다.

## 배경: 기존 출력 파일의 핀은 "선호(preference)"로 쓰인다

`uv pip compile -o requirements.txt`를 실행하면, uv는 기존 `requirements.txt`에 적힌 `==` 핀을 다시 읽어 resolver의 preference로 씁니다. 이렇게 하는 이유는 두 가지입니다.

1. 다시 컴파일해도 버전이 불필요하게 바뀌지 않게 합니다(pip-tools와 같은 동작).
2. yanked 버전을 허용합니다. 보통 yanked 릴리스는 후보에서 빠지지만, 이미 출력 파일에 정확히 핀되어 있으면 허용합니다. PEP 592의 "`==`로 명시적으로 고정된 경우 yanked 버전을 써도 된다"는 취지와 같습니다.

결국 출력 파일에 핀이 있는 것만으로 "이 yanked 버전을 써도 된다"는 허가가 생깁니다.

## 문제

핀에 붙은 마커가 어떤 환경에서도 참이 될 수 없는 경우가 있습니다. 테스트에 쓰인 예시가 이렇습니다.

```
a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
```

어떤 플랫폼도 Linux이면서 동시에 Windows일 수는 없으니, 이 마커는 논리적으로 항상 거짓입니다. 이 핀은 어떤 설치 환경에도 적용되지 않습니다.

그런데 `--universal` 모드에서는 이 핀이 preference로 그대로 등록됐습니다. 그 결과 아무 데도 적용되지 않는 핀 때문에 yanked된 `a==1.0.0`이 허용되고 선택됐습니다. "핀이 있으니 yanked를 허용한다"는 규칙이, 실제로는 의미 없는 핀에도 적용된 셈입니다.

universal 모드에서 특히 문제가 되는 이유는 다음과 같다고 봅니다. 일반 모드에서는 현재 환경을 기준으로 마커를 평가하니 거짓 마커가 걸러질 가능성이 높습니다. 반면 universal 모드는 모든 플랫폼을 대상으로 풀기 때문에 마커를 특정 환경으로 평가하지 않고 그대로 들고 갑니다. 다만 받아온 diff에는 `preferences.rs`의 나머지 부분이 없어서, 일반 모드에서 마커를 어디서 평가하는지는 확인하지 못했습니다.

## 변경 내용

### 1. `crates/uv-resolver/src/preferences.rs` (+5)

`Preference`를 만드는 함수에 체크 하나가 추가됐습니다.

```rust
// A false marker cannot select this pin, even during universal resolution.
if requirement.marker.is_false() {
    return Ok(None);
}
```

- 요구사항의 마커가 항상 거짓으로 판정되면(`is_false()`) preference를 만들지 않고 `None`을 돌려줍니다.
- 바로 위에 이미 `return Ok(None)`으로 끝나는 조기 반환 조건이 하나 있습니다. 이번 체크는 그 뒤, 정상적으로 `Preference`를 만들기 직전에 들어갑니다.
- `is_false()`는 uv가 마커를 정규화하고 단순화한 뒤 판단합니다. 그래서 `linux and win32`처럼 서로 모순되는 조건의 결합도 거짓으로 잡아냅니다.

결과적으로 거짓 마커가 붙은 핀은 preference에서 아예 빠지고, yanked 허용 근거로도 쓰이지 않습니다.

### 2. `crates/uv/tests/pip_compile/pip_compile.rs` (+35)

`universal_inactive_yanked_preference` 테스트가 추가됐습니다. `test-universal` feature가 켜졌을 때만 돕니다.

- **패키지 구성:** packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any.toml`을 씁니다. 패키지 `a`에 정상 버전 `0.1.0`과 yanked 버전 `1.0.0`이 있습니다.
- **입력:** `requirements.in`에는 `a`만 있습니다. 기존 `requirements.txt`에는 위의 모순 마커가 붙은 `a==1.0.0` 핀을 넣어둡니다.
- **기대 결과:** `--universal`로 컴파일하면 yanked가 아닌 `a==0.1.0`이 선택됩니다.

수정 전에는 이 테스트에서 `a==1.0.0`이 나왔을 것이고, 수정 후에는 `0.1.0`이 나옵니다.

## 왜 필요했나

- **잘못된 yanked 허용:** yanked는 보통 심각한 버그나 보안 문제 때문에 철회된 릴리스입니다. 사용자가 실제로 그 버전을 고정한 게 아닌데 의미 없는 핀 하나로 그 버전이 선택되면 안 됩니다.
- **의미상의 일관성:** 마커가 항상 거짓인 요구사항은 "존재하지 않는 요구사항"과 같습니다. 그런 요구사항이 resolver의 선택에 영향을 주면 안 됩니다.
- **현실에서 생기는 경로:** 사람이 직접 이런 마커를 쓸 일은 드뭅니다. 하지만 마커를 조합하거나 단순화하는 과정, 또는 이전 버전의 도구가 만든 출력 파일에서 이런 핀이 생길 수 있습니다. 테스트는 그런 상황을 가장 단순한 형태로 재현한 것입니다.

## 영향 범위

변경 폭이 좁고 위험이 낮습니다. 항상 거짓인 마커가 붙은 핀만 preference에서 빠지고, 정상 마커나 부분적으로 참일 수 있는 마커가 붙은 핀의 동작은 그대로입니다.