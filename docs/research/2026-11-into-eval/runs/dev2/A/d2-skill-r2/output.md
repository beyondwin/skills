## 결론: 설치해도 됩니다

악성 코드는 없습니다. 파일을 전부 읽었고 숨겨진 부분도 확인했습니다. 다만 동작상 결함이 몇 가지 있어서 아래에 정리했습니다. 코드는 읽기만 했고 실행해 보지는 않았습니다.

## 구성

| 파일 | 역할 |
|---|---|
| `SKILL.md` (95줄) | Claude에게 주는 지침: 웹앱을 Playwright 파이썬 스크립트로 테스트하는 방법 |
| `scripts/with_server.py` (105줄) | 실행 가능한 유일한 코드. 서버를 띄우고 → 포트가 열릴 때까지 기다리고 → 명령 실행 → 서버 종료 |
| `examples/*.py` (3개) | 참고용 예시(요소 탐색, 로컬 HTML, 콘솔 로그 수집). 자동으로 실행되지 않음 |
| `LICENSE.txt` | Apache 2.0, "Copyright 2026 Anthropic, PBC" |

Anthropic 공개 저장소(`anthropics/skills`)의 `webapp-testing` 스킬과 같은 구성입니다. 다만 저작권 문구는 누구나 넣을 수 있고 원본과 직접 대조하지는 않았으니, 출처를 확실히 하려면 GitHub 원본과 diff 해보세요.

## 보안 점검 결과

- **외부 통신 없음:** 네트워크 호출, 텔레메트리, 다운로드 코드가 없습니다. 소켓은 `localhost` 포트 확인용으로만 씁니다.
- **자동 실행 요소 없음:** hooks, 설치 스크립트, 설정 파일 변경이 없습니다.
- **숨겨진 문자 없음:** SKILL.md에 있는 ASCII 밖 문자는 `→ ─ │ └ ├ ✅ ❌`(트리 그림과 이모지)뿐입니다. 제로폭 문자나 숨겨진 프롬프트 인젝션은 없습니다.
- **난독화 없음:** 모든 코드가 평문이고 짧습니다.
- 폴더에 `.claude/.cc-writes/`라는 빈 디렉터리가 있는데, 제가 그 폴더로 이동할 때 Claude Code가 만든 것입니다(16:11 생성, 다른 파일은 15:38). 스킬에 원래 들어 있던 파일이 아닙니다.

## 동작 방식

1. **로딩:** 평소에는 frontmatter의 `description` 한 줄만 Claude 컨텍스트에 올라갑니다. "웹앱 테스트해줘", "스크린샷 찍어줘" 같은 요청이 오면 SKILL.md 본문이 로드됩니다.
2. **판단:** 본문에 있는 결정 트리를 따릅니다.
   - 정적 HTML이면 → 파일을 직접 읽어 선택자를 찾음
   - 서버가 꺼져 있으면 → `with_server.py`로 띄움
   - 서버가 켜져 있으면 → 먼저 정찰(`networkidle`까지 기다린 뒤 스크린샷이나 DOM 확인), 그다음 조작
3. **실행:** Claude가 Playwright 스크립트를 직접 작성한 뒤 Bash로 이렇게 실행합니다.
   ```
   python scripts/with_server.py --server "npm run dev" --port 5173 -- python test.py
   ```
4. **`with_server.py` 내부 동작:**
   - 각 `--server` 문자열을 `subprocess.Popen(shell=True)`로 실행
   - 0.5초 간격으로 TCP 연결을 시도해 포트가 열릴 때까지 대기(기본 30초)
   - `--` 뒤의 명령을 실행
   - `finally` 블록에서 서버마다 `terminate()`, 5초 안에 안 끝나면 `kill()`

## 주의할 점과 결함

**1. 서버 명령을 셸로 그대로 실행합니다(`shell=True`)**
의도된 설계이고, 받은 문자열을 셸 명령으로 실행하는 게 이 스크립트의 역할입니다. 결국 Claude가 어떤 명령을 넘기느냐에 달려 있으니, Bash 권한 프롬프트에서 `--server` 값을 확인하세요.

**2. 서버가 완전히 종료되지 않을 수 있습니다** (`with_server.py:96`)
`shell=True`라서 `terminate()`는 `/bin/sh`에만 신호를 보냅니다. 그 셸이 띄운 `npm` → `node`/`vite` 자식 프로세스는 남아서 포트를 계속 점유할 수 있습니다. 쓰다가 "포트가 이미 사용 중"이 뜨면 이 문제입니다. 고치려면 `start_new_session=True`로 띄우고 `os.killpg`로 프로세스 그룹 전체를 종료하면 됩니다.

**3. 서버 출력을 읽지 않아 멈출 수 있습니다** (`with_server.py:72-73`)
stdout/stderr를 `PIPE`로 연결해 놓고 읽지 않습니다. 개발 서버 로그가 많아 파이프 버퍼(약 64KB)가 차면 서버가 멈춥니다. 서버 에러 메시지도 보이지 않습니다. `subprocess.DEVNULL`로 바꾸거나 로그 파일로 보내는 게 낫습니다.

**4. 준비 확인이 허술합니다** (`with_server.py:28`)
포트가 열렸는지만 봅니다. 해당 포트에 이미 다른 프로세스가 떠 있으면, 새로 띄운 서버가 실패해도 즉시 "ready"로 판단합니다.

**5. 예시 파일의 경로가 Mac에 없습니다**
`console_logging.py`와 `static_html_automation.py`가 `/mnt/user-data/outputs/`에 저장하는데, 이건 claude.ai 환경의 경로라 로컬에서는 `FileNotFoundError`가 납니다. Claude가 이 경로를 그대로 따라 쓸 수 있으니 `/tmp` 같은 경로로 바꿔두면 좋습니다.

**6. "소스를 읽지 말라"는 지침** (`SKILL.md:14`)
스크립트를 블랙박스로 쓰고 읽지 말라고 Claude에게 지시합니다. 컨텍스트를 아끼려는 의도이고, 이번에는 105줄짜리 무해한 코드라 문제없습니다. 하지만 남이 만든 스킬에서 이런 문구가 보이면 직접 열어볼 이유로 삼는 게 좋습니다.

**7. 의존성이 명시되어 있지 않습니다**
`pip install playwright`와 `playwright install chromium`이 미리 되어 있어야 하는데 SKILL.md에 적혀 있지 않습니다.

## 설치

`~/.claude/skills/webapp-testing/`(전역) 또는 프로젝트의 `.claude/skills/webapp-testing/`에 폴더째 복사하면 됩니다. 그대로 써도 되지만, 원하시면 2번(프로세스 그룹 종료), 3번(DEVNULL), 5번(경로)을 고친 버전을 만들어 드리겠습니다.