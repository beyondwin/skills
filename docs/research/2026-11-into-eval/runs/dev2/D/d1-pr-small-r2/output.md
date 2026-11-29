## 결론

이 PR은 `uv pip compile --universal`의 버그를 하나 고칩니다. 기존 출력 파일(`requirements.txt`)에 남아 있는 pin의 marker가 **절대 참이 될 수 없는 조건**이면, 그 pin을 무시하도록 바꿨습니다. 예를 들어 `sys_platform == 'linux' and sys_platform == 'win32'` 같은 marker입니다. 이 수정이 필요했던 이유는 yanked 버전 때문입니다. uv는 기존 출력 파일이 pin해 둔 yanked 버전을 계속 쓸 수 있게 해 주는데, 어떤 플랫폼에도 적용되지 않는 pin까지 이 허용을 켜 버리고 있었습니다.

## 동작 / 구조

배경부터 짚겠습니다. yanked 버전은 index에서 "철회" 표시가 붙은 릴리스입니다. 보통 resolver는 이런 버전을 고르지 않습니다. PR 본문에 따르면, uv는 기존 출력 파일의 pin을 **preference**(선호 버전)로 다시 읽어 들이고, 이를 통해 이미 pin된 yanked 버전을 허용합니다.

1. `uv pip compile -o requirements.txt`는 기존 `requirements.txt`의 각 줄을 requirement로 읽습니다.
2. `impl Preference` 안의 생성 로직이 requirement를 `Preference { name, version, ... }`로 바꿉니다. 이 PR이 고친 곳이 여기입니다.
3. 이 단계에는 원래부터 `return Ok(None)`으로 "preference로 쓰지 않음"을 뜻하는 조기 반환이 있었습니다. diff 문맥인 `preferences.rs:59` 근처에서 보입니다.
4. **추가된 것:** 그 바로 뒤에 `if requirement.marker.is_false() { return Ok(None); }`가 들어갔습니다. marker가 항상 거짓인 pin은 preference가 되지 않습니다.
5. preference가 없으므로 이 pin은 yanked 버전 허용으로 이어지지 않습니다. resolver는 yanked가 아닌 버전을 고릅니다.

```mermaid
flowchart LR
  A["requirements.txt<br/>a==1.0.0 ; linux and win32"] -->|"pin 한 줄 (requirement + marker)"| B["impl Preference<br/>(preferences.rs)"]
  B -->|"marker.is_false() == true"| C["Ok(None)<br/>preference 아님 (신규)"]
  B -->|"그 밖의 경우"| D["Ok(Some(Preference))"]
  D -->|"pin된 버전"| E["resolver: yanked 1.0.0 허용"]
  C -->|"pin 없음"| F["resolver: non-yanked 0.1.0 선택"]
```

**변경 전후 상황 (테스트 시나리오 기준)**
- 패키지 `a`에는 yanked인 `1.0.0`과 yanked가 아닌 `0.1.0`이 있습니다. 입력은 `requirements.in`에 적힌 `a` 한 줄입니다.
- 기존 출력에는 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`가 있습니다.
- 변경 후 결과는 `a==0.1.0`입니다. 테스트 snapshot으로 확인됩니다.
- 변경 전에는 `a==1.0.0`이 나왔을 것으로 **추정**합니다. 테스트 주석이 "We should select the non-yanked 0.1.0 instead"라고 적고 있어서 그렇게 읽힙니다. 다만 변경 전 출력은 자료에 없습니다.

## 근거

- **확인함:** `crates/uv-resolver/src/preferences.rs`에 5줄이 추가됐습니다(diff 9–12행). 주석은 "A false marker cannot select this pin, even during universal resolution."입니다.
- **확인함:** 테스트 `universal_inactive_yanked_preference`가 추가됐습니다(`crates/uv/tests/pip_compile/pip_compile.rs`, diff 25–58행).
  - `#[cfg(feature = "test-universal")]`로 게이트되어 있습니다.
  - packse 시나리오 `yanked/requires-package-yanked-and-unyanked-any.toml`을 씁니다.
  - 기대 출력은 `a==0.1.0`이고 exit code 0입니다.
- **확인함:** 테스트 doc 주석이 의도를 설명합니다. "no platform is both Linux and Windows, so the pin to the yanked 1.0.0 never applies."
- **원문 주장 (konstin, PR 본문):** "We reuse pins from the existing output file to allow yanked versions." yanked 허용이 preference를 거쳐 이루어진다는 연결은 이 주장에 기대고 있습니다. 해당 코드는 diff 밖이라 직접 보지 못했습니다.

## 판단

- **왜 "even during universal resolution"인가 (추정):** 일반 모드에서는 marker를 현재 환경에 대해 평가하는 기존 필터가 이 앞에 있을 것으로 보입니다. 그러면 false marker pin은 이미 걸러집니다. 반면 `--universal`은 모든 플랫폼을 대상으로 하므로 marker를 현재 환경으로 평가하지 않습니다. 그래서 false marker pin이 그 필터를 빠져나갔을 것입니다. 59행 위의 코드를 읽지 않았으므로 확인되지 않은 추정입니다.
- **바뀌지 않은 것:** 범위는 `is_false()`, 즉 항상 거짓인 marker뿐입니다. `sys_platform == 'win32'`처럼 특정 플랫폼에서는 참이 될 수 있는 marker의 pin은 지금처럼 preference로 남습니다. 해당 플랫폼에서 yanked 버전을 허용하는 동작도 그대로라고 봅니다. 이건 diff에서 확인했습니다.
- **한계 (추정):** `is_false()`는 uv의 marker 정규화가 "거짓"으로 증명할 수 있는 경우만 잡습니다. 테스트로 보장되는 사례는 `linux ∧ win32` 하나뿐입니다. 더 복잡한 모순, 예를 들어 버전 범위끼리 충돌하는 경우가 모두 `false`로 정리되는지는 이 자료로는 알 수 없습니다.
- **현실 빈도:** 이런 marker가 실제로 출력 파일에 어떻게 생기는지는 PR이 설명하지 않습니다. 손으로 편집했거나 다른 도구가 만든 파일 등이 가능성으로 보이지만 추정입니다. 이 문제를 겪은 사용자 이슈 링크도 자료에 없습니다.
- **테스트 커버리지:** universal 모드에서 false marker 하나만 검증합니다. 일반(non-universal) 모드의 회귀 테스트나 yanked가 아닌 패키지에서 preference가 빠졌을 때의 영향(이전 pin 유지 여부)은 이 PR이 테스트하지 않습니다. 다만 false marker pin은 원래 어떤 환경에도 적용되지 않으므로, 버리더라도 의미상 손실은 없다고 판단합니다.

## 읽은 범위

`materials/pr-23394/PR.md`와 `changes.diff`(5줄 수정과 35줄 테스트)를 전부 읽었습니다. diff 밖의 `preferences.rs` 나머지 코드, 즉 기존 조기 반환 조건과 yanked 허용 로직은 자료에 없어 읽지 못했습니다. GitHub의 PR 페이지와 관련 이슈도 열지 않았습니다.