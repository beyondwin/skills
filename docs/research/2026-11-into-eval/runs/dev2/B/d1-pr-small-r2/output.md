**PR #23394 요약:** `uv pip compile --universal`에서 기존 출력 파일에 있는 pin 중 마커가 절대 참이 될 수 없는 것은 더 이상 "선호 버전(preference)"으로 쓰지 않습니다. 그래서 그런 pin 때문에 yanked(배포 철회된) 버전이 뽑히는 일이 없어졌습니다.

**왜 바꿨나**
uv는 `-o requirements.txt`에 이미 있는 pin을 다시 쓰는데, 이 덕분에 원래는 고르지 않는 yanked 버전도 pin돼 있으면 그대로 둡니다. 문제는 `a==1.0.0 ; sys_platform == 'linux' and sys_platform == 'win32'`처럼 어떤 플랫폼에서도 맞을 수 없는 마커가 붙은 pin이었습니다. 이런 pin은 실제로는 아무 환경에도 적용되지 않는데도 yanked 1.0.0을 허용하는 근거로 쓰였습니다. PR 본문 표현으로는 "A pin whose marker can never match should not opt us into a yanked version"입니다.

**전 → 후** (PR에 추가된 테스트 상황입니다. `a`는 1.0.0이 yanked, 0.1.0은 정상)

```
전: requirements.txt의 "a==1.0.0 ; linux and win32" → preference로 채택 → yanked 1.0.0 허용
후: requirements.txt의 "a==1.0.0 ; linux and win32" → 마커가 false라서 버림 → a==0.1.0 선택
```

실제 변경은 `crates/uv-resolver/src/preferences.rs:62-65`에 들어간 5줄이 전부입니다. pin을 preference로 바꾸기 전에 `requirement.marker.is_false()`이면 `Ok(None)`을 돌려줍니다.

**바뀌지 않은 것**
- 이미 pin된 yanked 버전을 유지하는 동작 자체는 그대로입니다.
- `sys_platform == 'linux'`처럼 적어도 한 환경에서는 맞을 수 있는 마커가 붙은 pin도 전처럼 preference로 쓰입니다.
- 걸러지는 것은 마커가 false로 판정되는 pin뿐입니다.

**주의할 점**
- 어떤 마커가 "false"로 판정되는지는 `is_false()`가 정합니다. 테스트는 `linux and win32` 같은 단순한 모순만 확인합니다. 더 복잡한 모순 조합도 잡히는지는 이 PR만 봐서는 알 수 없습니다. (추정: 잡히지 않는 경우엔 예전처럼 preference로 남습니다.)
- 새 테스트(`universal_inactive_yanked_preference`)는 `test-universal` feature가 켜져 있을 때만 돕니다.

---
읽은 것: `PR.md`(제목, 본문 한 줄), `changes.diff` 전체(파일 2개, +40줄). 못 읽은 것: `preferences.rs`에서 diff 바깥 부분(새 검사 바로 위의 `return Ok(None)`이 어떤 조건인지는 diff에 나오지 않습니다)과 PR 토론·리뷰 댓글.