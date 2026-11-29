**PR #23394는 `uv pip compile --universal`의 동작을 고칩니다. 기존 출력 파일에 든 고정 버전(pin) 가운데 marker가 절대 참이 될 수 없는 것은 이제 무시합니다.** 그래서 그런 pin 때문에 yanked 버전이 골라지는 일이 없어집니다.

- **yanked**: 레지스트리에서 철회된 버전입니다. 보통은 고르지 않지만, 출력 파일이 이미 그 버전을 고정해 두었다면 uv가 예외로 허용합니다.
- **marker**: `; sys_platform == 'linux'`처럼 줄 끝에 붙는 적용 조건입니다.
- **--universal**: 모든 플랫폼에 맞는 결과를 한 번에 푸는 모드입니다.

### 왜 바꿨나
uv는 기존 `requirements.txt`의 pin을 "선호 버전"으로 다시 씁니다. yanked 버전을 계속 쓸 수 있게 하려는 장치입니다. 그런데 아래 줄처럼 조건이 서로 어긋나는 pin도 똑같이 선호 버전이 되었습니다. 리눅스이면서 동시에 윈도우인 플랫폼은 없는데도요.

```
a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'
```

PR 본문에 따르면, 어디에도 적용되지 않는 이런 pin이 yanked 버전을 허용하는 근거가 되어서는 안 됩니다.

### 전 → 후 (테스트와 같은 상황)
`requirements.in`에는 `a`, 기존 `requirements.txt`에는 위의 어긋난 pin이 있고, `a`는 1.0.0(yanked)과 0.1.0(정상) 두 버전이 있습니다.

```
전: 어긋난 pin도 선호 버전으로 쓰임 → yanked 허용 → a==1.0.0   (추정: diff에 이전 출력은 없음)
후: marker가 false인 pin은 버림     → yanked 막힘 → a==0.1.0   (테스트로 확인)
```

실제 변경은 `crates/uv-resolver/src/preferences.rs`에 넣은 다섯 줄입니다. `requirement.marker.is_false()`이면 `Ok(None)`을 돌려주어 그 pin을 선호 버전으로 만들지 않습니다. 확인용 테스트 `universal_inactive_yanked_preference`도 하나 더했습니다.

### 바뀌지 않은 것
걸러지는 건 **항상 false인 marker**뿐입니다. `a==1.0.0 ; sys_platform == 'linux'`처럼 어느 한 플랫폼에서라도 맞을 수 있는 pin은 전과 같이 선호 버전이 되고, yanked 버전도 계속 허용됩니다. marker가 없는 평범한 pin도 마찬가지입니다.

### 주의할 점
출력 파일에 이런 어긋난 marker가 들어 있는데 yanked 버전에 의존하고 있었다면, 다음 `uv pip compile --universal` 때 결과가 다른 버전(예에서는 0.1.0)으로 바뀔 수 있습니다.

---
`PR.md`와 `changes.diff`를 모두 읽었습니다. diff에는 바뀐 부분 주변만 있어서 `preferences.rs`의 59번째 줄 위(바로 앞의 `return Ok(None)` 조건 등)는 보지 못했습니다.