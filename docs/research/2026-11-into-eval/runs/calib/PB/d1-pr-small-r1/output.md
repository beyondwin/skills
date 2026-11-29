**uv PR #23394 요약:** `uv pip compile --universal`을 돌릴 때, 기존 출력 파일에 있는 pin(고정 버전) 가운데 **어떤 환경에서도 참이 될 수 없는 marker**가 붙은 것은 이제 무시합니다.

**왜 바꿨나**
uv는 기존 `requirements.txt`에 이미 고정된 버전이 있으면 그 버전을 계속 쓰려고 합니다. yanked(회수된) 버전이라도 그 파일에 pin돼 있으면 선택을 허용합니다. 문제는 pin의 marker가 `sys_platform == 'linux' and sys_platform == 'win32'`처럼 절대 성립하지 않는 경우입니다. 이런 pin은 실제로 어떤 플랫폼에도 적용되지 않습니다. 그런데도 이것 때문에 yanked 버전이 선택되고 있었습니다. 작성자 설명은 이렇습니다: "A pin whose marker can never match should not opt us into a yanked version."

**전 → 후** (PR 테스트에 있는 상황)
- `requirements.in`에는 `a`가 있고, `requirements.txt`에는 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`가 있습니다. 1.0.0은 yanked이고 0.1.0은 정상 버전입니다.
- 전: 이 pin을 선호 버전으로 받아들여서 **yanked 1.0.0**이 선택될 수 있었습니다. (이 줄은 추정입니다. 수정 전 출력은 자료에 없습니다.)
- 후: 이 pin은 버리고 **`a==0.1.0`**을 선택합니다. 이건 테스트 스냅샷으로 확인됩니다.

```
전: 기존 pin(marker 항상 거짓) ──선호로 채택──▶ resolver ──▶ a==1.0.0 (yanked)
후: 기존 pin(marker 항상 거짓) ──버림──▶ resolver ──▶ a==0.1.0
```

새 검사는 현재 머신의 플랫폼을 기준으로 marker를 평가해서, 이 머신과 맞지 않는 pin을 버립니다.

**바뀌지 않은 것**
"기존 출력 파일에 pin돼 있으면 yanked 버전도 허용한다"는 규칙은 그대로입니다. marker가 정상적인 pin은 예전처럼 yanked 버전을 유지합니다. 이번에 빠지는 것은 marker가 항상 거짓인 pin뿐입니다.

**주의할 점**
걸러내는 기준은 `marker.is_false()`, 즉 marker를 단순화했을 때 거짓으로 확정되는 경우입니다. marker가 일부 플랫폼에서만 참이면 그 pin은 universal 해석에서 계속 선호 버전으로 쓰입니다. 그래서 "내 플랫폼에는 안 맞는데 왜 yanked 버전이 남지?" 같은 상황은 이번 변경과 무관합니다.

**코드 변경** (`crates/uv-resolver/src/preferences.rs`, +5줄)
기존 requirement를 `Preference`로 바꾸는 과정에 검사 하나가 추가됐습니다. `requirement.marker.is_false()`이면 `Ok(None)`을 반환해서 그 pin을 선호 목록에 넣지 않습니다. 주석에는 "even during universal resolution"이라고 적혀 있습니다. 바로 위에도 `return Ok(None)`을 하는 조건이 있는데, diff에 그 내용은 나오지 않습니다. 비universal 모드에서는 현재 환경 기준으로 marker를 평가해서 이미 걸러지고 있었을 것으로 보입니다(추정). 테스트로는 `universal_inactive_yanked_preference`(+35줄)가 추가됐습니다.

---
읽은 자료: `PR.md`(제목, 설명, 메타데이터)와 `changes.diff` 전체를 읽었습니다. diff 바깥의 `preferences.rs` 코드와 수정 전 실제 출력은 자료에 없어서 보지 못했습니다.