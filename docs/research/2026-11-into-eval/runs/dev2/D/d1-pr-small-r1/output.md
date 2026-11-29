## 결론

`uv pip compile --universal -o requirements.txt`가 기존 출력 파일의 핀을 "선호 버전(preference)"으로 다시 읽을 때, **marker가 항상 거짓인 핀은 preference로 만들지 않도록** 5줄을 추가한 PR입니다. 이유는 uv가 "기존 출력 파일에 이미 핀된 버전이면 yanked 버전이라도 허용"하기 때문입니다. 어떤 플랫폼에서도 적용될 수 없는 핀이 이 예외를 열어 yanked 버전이 선택되는 일을 막으려는 것입니다.

## 동작 / 구조

```mermaid
flowchart LR
    A["requirements.txt<br/>기존 출력 파일"] -->|"핀 한 줄씩<br/>(name, ==version, marker)"| B["Preference 생성<br/>preferences.rs"]
    B -->|"marker.is_false() → Ok(None)<br/>(이번 PR)"| X["버림"]
    B -->|"Some(Preference)"| C["resolver의 preference 목록"]
    C -->|"핀된 버전이면<br/>yanked여도 허용"| D["버전 선택"]
```

1. `-o requirements.txt`로 기존 파일이 있으면 uv는 그 안의 핀을 읽어 `Preference`로 바꿉니다. 이렇게 하면 재컴파일해도 버전이 이유 없이 바뀌지 않습니다.
2. 바뀐 곳은 `Preference`를 만드는 함수 끝부분입니다. 이 함수에는 원래 `return Ok(None)`으로 끝나는 조기 반환이 있었습니다(`changes.diff:6`). 그 뒤, `Ok(Some(Self { ... }))` 직전에 새 검사가 하나 들어갔습니다(`changes.diff:9-12`).
   ```rust
   // A false marker cannot select this pin, even during universal resolution.
   if requirement.marker.is_false() {
       return Ok(None);
   }
   ```
3. 그래서 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`처럼 동시에 만족할 수 없는 marker가 붙은 핀은 preference가 되지 않습니다. preference가 없으니 yanked 1.0.0을 허용할 근거도 없어집니다. 결과적으로 yanked가 아닌 0.1.0이 선택됩니다.

**전후 비교 (테스트 시나리오 기준)**
- 입력: `requirements.in`에는 `a`, 기존 `requirements.txt`에는 위의 거짓 marker 핀이 있습니다. 패키지 `a`는 0.1.0(정상)과 1.0.0(yanked)이 있는 packse 시나리오입니다.
- 이후: 출력은 `a==0.1.0`입니다(`changes.diff:50`). **확인함**
- 이전: 패치 전 출력은 diff에 없습니다. 테스트 docstring의 "We should select the non-yanked 0.1.0 instead"(`changes.diff:27`)로 보면 원래는 `a==1.0.0`(yanked)이 나왔던 것으로 보입니다. **추정**

## 근거

- **확인함**: 변경 파일은 두 개입니다. 로직 +5줄은 `crates/uv-resolver/src/preferences.rs`, 테스트 +35줄은 `crates/uv/tests/pip_compile/pip_compile.rs`입니다(`PR.md:7`, diff와 일치).
- **확인함**: 코드 주석이 "even during universal resolution"이라고 강조합니다(`changes.diff:9`).
- **확인함**: 테스트 docstring에 의도가 적혀 있습니다. 출력 파일에 이미 핀된 yanked 릴리스는 보통 허용하지만, Linux이면서 동시에 Windows인 플랫폼은 없으므로 이 핀은 절대 적용되지 않는다는 내용입니다(`changes.diff:25-27`).
- **원문 주장 (작성자 konstin)**: 기존 출력 파일의 핀은 yanked 버전을 허용하려고 재사용하며, 절대 매칭될 수 없는 핀이 yanked 버전을 끌어들여서는 안 된다고 설명합니다(`PR.md:11`). 핀이 있으면 yanked를 허용하는 resolver 쪽 코드는 diff 밖이라 직접 보지 못했습니다.

## 판단

- **왜 universal에서만 문제였나 (추정)**: 일반 `pip compile`은 현재 환경 하나를 기준으로 marker를 평가합니다. 그래서 거짓 marker 핀은 원래 적용되지 않았을 것입니다. `--universal`은 모든 플랫폼을 한꺼번에 풀기 때문에 marker를 현재 환경으로 평가해 걸러내지 않습니다. 주석의 "even during universal resolution"도 이 구멍을 가리키는 것으로 읽힙니다. 다만 함수 앞부분을 못 봐서 확인하지는 못했습니다.
- **커버 범위가 좁습니다 (추정)**: `is_false()`는 marker 자체가 대수적으로 거짓으로 정규화될 때만 참일 것입니다. 거짓이라는 사실이 프로젝트 맥락에서만 드러나는 경우는 이번 검사로 걸러지지 않을 가능성이 큽니다. 예를 들어 `requires-python`이 `>=3.12`인데 핀 marker가 `python_version < '3.8'`인 경우, 또는 universal 대상 환경 밖의 marker가 그렇습니다. 테스트도 `linux and win32`라는 자명한 모순 하나만 다룹니다.
- **바뀌지 않은 것**: 만족 가능한 marker가 붙은 핀은 지금도 yanked 버전을 허용합니다. 이건 의도된 기존 동작입니다. 비-universal 경로에 대한 테스트는 추가되지 않았습니다.
- **테스트 실행 조건 (확인함)**: 새 테스트에는 `#[cfg(feature = "test-universal")]`이 붙어 있습니다(`changes.diff:28`). 이 feature가 켜진 빌드에서만 돕니다.
- **실제 발생 경로는 불명**: 거짓 marker 핀이 실제 출력 파일에 어떻게 생기는지는 PR에 설명이 없습니다. 손으로 편집했거나 다른 도구가 생성한 경우 등을 생각해볼 수 있지만 **추정**입니다.

## 읽은 범위

`PR.md`와 `changes.diff` 전체를 읽었습니다. 머지 커밋의 `preferences.rs` 원본도 확인하려고 `raw.githubusercontent.com`에 접근했지만 sandbox에서 거부됐습니다. 그래서 diff 밖의 함수 앞부분과, 핀이 있으면 yanked를 허용하는 resolver 코드는 보지 못했습니다. 이 부분에 대한 설명은 PR 본문, 주석, 테스트 docstring과 추정에 기댄 것입니다.