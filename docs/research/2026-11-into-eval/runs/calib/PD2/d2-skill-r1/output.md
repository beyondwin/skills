## 결론

설치해도 됩니다. 이 스킬에는 외부로 데이터를 보내는 코드, 숨겨진 명령, 원격 다운로드가 없습니다. 실행 코드는 `scripts/with_server.py` 106줄 하나이고, 서버를 띄우고 포트를 기다렸다가 명령을 실행한 뒤 서버를 끄는 일만 합니다. 나머지는 에이전트에게 "Playwright 스크립트를 이렇게 짜라"고 안내하는 문서입니다.

다만 세 가지는 알고 설치하세요.
- Playwright 설치를 전제로 하는데, 스킬 안에 그 안내가 없습니다.
- 예제의 출력 경로가 로컬 환경과 맞지 않습니다.
- `with_server.py`에 서버 정리와 포트 판정 관련 약점이 있습니다.

## 내부 동작

이 스킬에서 판단은 거의 다 에이전트가 하고, 스크립트는 서버 수명 관리만 맡습니다.

1. **활성화.** frontmatter의 `description`(SKILL.md:3)이 "local web applications 테스트, 스크린샷, 브라우저 로그"와 맞는 작업에서 스킬이 로드됩니다. 명시적으로 호출할 때만 켜지는 방식이 아니라, 설명이 작업과 맞으면 자동으로 켜지는 방식입니다 (배경지식: Claude Code 스킬 로딩 방식).
2. **경로 선택.** 에이전트가 결정 트리(SKILL.md:18-33)를 따릅니다.
   - 정적 HTML이면 파일을 직접 읽어 selector를 찾고 `file://` URL로 엽니다(`examples/static_html_automation.py:6-14`).
   - 동적 앱인데 서버가 꺼져 있으면 `with_server.py`를 씁니다.
   - 서버가 이미 떠 있으면 바로 "reconnaissance-then-action"으로 갑니다. 먼저 화면과 DOM을 살펴보고(정찰), 거기서 찾은 selector로 조작하는 방식입니다.
3. **`with_server.py`가 서버를 띄웁니다.**
   - `--server`와 `--port`를 쌍으로 받습니다(`:37-38`, 개수가 다르면 종료 `:53-55`).
   - 각 명령을 `subprocess.Popen(..., shell=True)`로 순서대로 실행합니다(`:69-74`).
   - `is_server_ready()`가 `localhost:port`에 0.5초 간격으로 TCP 연결을 시도합니다. 서버당 기본 30초까지 기다립니다(`:23-32`, `--timeout` `:39`).
4. **에이전트가 짠 스크립트를 실행합니다.** 모든 서버가 준비되면 `--` 뒤의 명령을 `subprocess.run`으로 실행합니다(`:88`). 이 명령은 보통 에이전트가 직접 작성한 Playwright 스크립트입니다. 스크립트의 흐름은 SKILL.md:54-63 패턴대로입니다: headless chromium 실행 → `goto` → `wait_for_load_state('networkidle')` → screenshot, `page.content()`, `locator().all()`로 정찰 → 조작.
5. **정리.** `finally`에서 각 프로세스에 `terminate()`를 보냅니다. 5초 안에 안 끝나면 `kill()`합니다(`:91-102`).

## 판단

`with_server.py`는 서버가 HTTP 200을 돌려줄 때까지 health check를 반복한 뒤에야 다음 명령을 실행합니다.

**보안 측면**
- 네트워크 호출, `eval`/`exec`, base64, 외부 URL 접근은 스크립트와 예제 어디에도 없습니다. 비ASCII 문자도 트리 그림 기호와 이모지뿐이고, 숨은 문자는 없었습니다.
- SKILL.md:14에 에이전트에게 주는 지시가 있습니다: "DO NOT read the source … These scripts can be very large." 컨텍스트를 아끼려는 의도로 보입니다(추정). 그런데 실제 스크립트는 106줄이라 "very large"가 아닙니다. 또 에이전트가 실행 전에 코드를 확인하지 못하게 하는 지시이기도 합니다. 이 스킬에서는 내용이 무해해서 문제가 없습니다. 하지만 나중에 스크립트가 바뀌어도 에이전트가 읽지 않고 실행한다는 점은 알아두세요.
- `shell=True`이므로 `--server` 문자열은 그대로 셸 명령이 됩니다. 이 문자열을 에이전트가 직접 만듭니다. 따라서 `python scripts/with_server.py`를 Bash 권한에 통째로 허용하면, 사실상 임의의 셸 명령을 허용하는 것과 같습니다(판단).
- **프롬프트 인젝션 경로.** 에이전트는 `page.content()`, 콘솔 로그, 스크린샷을 자기 컨텍스트로 읽습니다. description은 "local" 앱용이라고 하지만, 코드에는 localhost로 제한하는 부분이 없습니다. 제3자 사이트를 대상으로 쓰면 그 페이지의 텍스트가 에이전트 입력이 됩니다.

**`with_server.py` 약점** (코드를 읽고 한 추정이며, 실행해 보지는 않았습니다)
- **고아 프로세스.** `shell=True`에 프로세스 그룹 설정(`start_new_session`)이 없습니다. 그래서 `terminate()`는 셸에만 신호를 보냅니다. `cd frontend && npm run dev`처럼 셸이 부모로 남는 명령이면 실제 node 서버가 살아남아 포트를 계속 잡고 있을 수 있습니다.
- **로그 유실과 멈춤.** stdout과 stderr를 `PIPE`로 받지만 아무도 읽지 않습니다(`:72-73`). 기동에 실패해도 서버 출력 없이 `RuntimeError`만 납니다. 또 서버가 로그를 많이 찍으면 파이프 버퍼가 차서 서버가 멈출 수 있습니다(배경지식: OS 파이프 버퍼 동작).
- **포트 판정.** 준비 여부를 TCP 연결 성공 하나로만 판정합니다. 그래서 해당 포트를 다른 프로세스(예: 이전에 남은 고아 서버)가 이미 쓰고 있으면, 새 서버가 뜨기 전인데도 "ready"로 넘어갑니다. 그러면 테스트가 엉뚱한 서버를 대상으로 돌 수 있습니다. 위의 고아 프로세스 문제와 겹치면 일어날 수 있는 상황입니다.

**사용성**
- **전제 조건이 빠져 있습니다.** `playwright` 파이썬 패키지와 chromium 브라우저 설치가 필요한데 SKILL.md에 안내가 없습니다.
- **출력 경로.** `examples/console_logging.py:31`, `static_html_automation.py:17,29`는 `/mnt/user-data/outputs/`에 파일을 씁니다. claude.ai 샌드박스용 경로로 보입니다(추정). 로컬 Mac에서는 이 디렉터리가 없어서 그대로 실행하면 실패합니다. 다만 예제는 참고용이라 에이전트가 경로를 바꿔 쓸 가능성이 큽니다.
- **`networkidle`.** SKILL.md:60, 80-81은 `networkidle`을 "CRITICAL"이라고 강조합니다. 그런데 Playwright 공식 문서는 테스트용으로 `networkidle`을 권장하지 않습니다(배경지식: Playwright docs). polling이나 analytics 요청이 계속 나가는 앱에서는 이 대기가 timeout까지 늘어질 수 있습니다.

**출처**
- LICENSE.txt는 Apache 2.0이고 "Copyright 2026 Anthropic, PBC"(:190)라고 적혀 있습니다.
- Anthropic의 공개 skills 저장소에 같은 이름의 스킬이 있습니다(배경지식). 하지만 이 사본이 원본과 같은지는 확인하지 않았습니다. 받은 경로를 신뢰할 수 없다면 원본과 diff를 떠 보는 것이 확실합니다.

**설치 조건 정리**
1. `pip install playwright` 후 `playwright install chromium`을 실행합니다.
2. Bash 권한은 명령별로 승인하고, 통째로 허용하지 않습니다.
3. 테스트 후 dev 서버 포트가 남아 있는지 가끔 확인합니다.
4. 외부 사이트에는 쓰지 않습니다.

## 읽은 범위

`SKILL.md`, `scripts/with_server.py`, `examples/` 3개 파일은 전부 읽었습니다. `LICENSE.txt`는 머리말과 저작권 줄만 확인했습니다. 스크립트를 실제로 실행해 보지는 않았습니다.