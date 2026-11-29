두 파일(`PR.md`, `changes.diff`)만 보고 정리했습니다. uv 소스 전체는 없어서, diff 바깥 코드에 대한 부분은 추측이라고 따로 표시했어요.

## 요약

`uv pip compile --universal`에서 기존 출력 파일에 **절대 참이 될 수 없는 마커**가 붙은 pin이 있으면, 이제 그 pin을 "선호 버전(preference)"으로 쓰지 않습니다. 그래서 그런 pin 때문에 yanked 버전이 뽑히는 일이 없어집니다.

## 배경: 왜 필요했나

1. **기존 출력 파일을 preference로 재사용합니다.** `uv pip compile -o requirements.txt`를 하면 uv는 이미 있는 `requirements.txt`의 pin(`a==1.0.0` 같은 것)을 읽어서 되도록 그 버전을 유지하려고 합니다.
2. **이미 pin된 yanked 버전은 허용합니다.** 원래 yanked 버전은 선택에서 빠지지만, 출력 파일에 이미 정확히 pin되어 있으면 허용합니다. 이미 쓰고 있는 버전을 갑자기 바꾸지 않으려는 거예요. PR 설명의 "We reuse pins from the existing output file to allow yanked versions"가 이 얘기입니다.
3. **문제는 pin 마커가 항상 거짓일 때였습니다.**
   ```
   a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
   ```
   동시에 Linux이면서 Windows인 플랫폼은 없으니 이 pin은 어떤 환경에도 적용되지 않습니다. 그런데도 universal 모드에서는 이 pin이 preference로 등록됐고, 그 결과 yanked인 `1.0.0`을 허용하는 근거가 되어 버렸습니다.

## 변경 내용

### 1. `crates/uv-resolver/src/preferences.rs` (+5)

```rust
// A false marker cannot select this pin, even during universal resolution.
if requirement.marker.is_false() {
    return Ok(None);
}
```

requirement에서 `Preference`를 만드는 함수(`impl Preference` 안)에 검사가 하나 추가됐습니다. 마커가 정규화 후 `false`(항상 거짓)이면 preference를 만들지 않고 `None`을 돌려줍니다.

- **추측:** 바로 위에 이미 `return Ok(None);`으로 끝나는 검사가 있는데, diff에서는 그 내용이 안 보입니다. 주석의 "even during universal resolution"으로 보면, 그 검사는 아마 일반(비-universal) 모드에서 현재 환경과 맞지 않는 마커를 걸러내는 것 같습니다. universal 모드는 특정 환경 하나를 기준으로 마커를 평가하지 않으니 그 검사를 통과했고, 그래서 이번에 "어떤 환경에서도 거짓인 마커"를 따로 막은 것으로 보입니다.

### 2. `crates/uv/tests/pip_compile/pip_compile.rs` (+35)

회귀 테스트 `universal_inactive_yanked_preference`가 추가됐습니다.

- packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any`를 씁니다. 테스트 주석에 따르면 `a`에는 yanked인 `1.0.0`과 정상인 `0.1.0`이 있습니다.
- 입력: `requirements.in`에 `a`, 기존 `requirements.txt`에 위의 항상 거짓인 마커가 붙은 `a==1.0.0`
- `--universal`로 compile하면 `a==0.1.0`이 나와야 합니다.
- 이 테스트는 `test-universal` feature가 켜져 있을 때만 돌아갑니다.

수정 전에는 이 상황에서 yanked `a==1.0.0`이 선택됐을 겁니다. diff에 수정 전 출력이 없어서, 이 부분은 PR 설명을 보고 추론한 것입니다.

## 의미

범위가 좁은 버그 수정입니다. 효력이 없는 pin이 yanked 버전 허용을 열어 주던 구멍을 막은 거라, 일반적인 해석(resolution) 동작에는 영향이 거의 없습니다. 다만 이번 검사는 마커가 `false`로 정규화될 때만 잡습니다. 거짓이 아닌 마커는 예전처럼 preference로 남습니다. 예를 들어 universal 해석에서 다른 이유로 실제로는 안 쓰이는 분기라도, 마커 자체가 거짓이 아니면 걸러지지 않습니다.