**webapp-testing은 로컬 웹앱을 headless 크롬으로 열어 클릭·입력·스크린샷·콘솔 로그 수집을 하게 해 주는 스킬입니다.** Claude가 Playwright 스크립트를 직접 쓰고, 필요하면 함께 든 `with_server.py`로 개발 서버를 켰다 끕니다.

## 설치 판단

**깔아도 됩니다.** 다만 아래 조건과 약점을 알고 쓰세요.

- **바깥으로 보내는 것: 스크립트 자체에는 없습니다.** `with_server.py`가 하는 네트워크 일은 `localhost:포트` 연결 확인뿐입니다(`scripts/with_server.py:28`). 외부로 업로드하거나 텔레메트리를 보내는 코드는 파일 5개 어디에도 없습니다.
- **실행하는 것: 셸 명령을 아무거나 실행할 수 있습니다.** `--server`에 넘긴 문자열을 `shell=True`로 실행하고(`:69-74`), `--` 뒤 명령도 그대로 실행합니다(`:88`). 스크립트는 안전하지만, 무엇을 실행할지는 Claude가 정합니다. 그러니 Bash 권한 확인을 켜 둔 상태로 쓰는 게 맞습니다.
- **눈여겨볼 지시문 하나:** SKILL.md:14에 "스크립트는 아주 크니 소스를 읽지 말고 `--help`만 보고 블랙박스로 실행하라"고 적혀 있습니다. 실제로는 105줄짜리입니다. 지금 버전은 제가 읽어 봤고 문제없지만, 나중에 스킬을 업데이트하면 Claude가 바뀐 코드를 읽지 않고 실행하게 됩니다. 업데이트할 때마다 `scripts/`를 직접 diff로 확인하세요.
- **SKILL.md에 안 적힌 준비물:** `pip install playwright`와 `playwright install chromium`(크로미움 다운로드)이 필요합니다.

## 부르는 법

- "localhost:5173 열어서 로그인 버튼 눌리는지 확인하고 스크린샷 찍어줘"
- "`npm run dev` 띄워서 대시보드 들어갈 때 콘솔 에러 나는지 봐줘"

## 동작 구조

```
나        ──요청──▶ Claude
Claude    ──Playwright 테스트 스크립트를 씀──▶ test.py
Claude    ──"with_server.py --server 'npm run dev' --port 5173 -- python test.py"──▶ with_server.py
with_server.py ──서버 켜기, 포트 열릴 때까지 0.5초마다 확인──▶ 개발 서버
test.py   ──headless chromium으로 goto · click · screenshot──▶ 개발 서버
with_server.py ──종료 코드, 출력──▶ Claude ──결과, 스크린샷 설명──▶ 나
```

Claude가 판단하는 부분은 SKILL.md의 결정 트리(:18-33)가 정합니다:
- 정적 HTML이면 → 파일을 직접 읽어 셀렉터를 찾습니다.
- 동적 앱인데 서버가 꺼져 있으면 → `with_server.py`를 씁니다.
- 서버가 이미 떠 있으면 → 먼저 정찰하고 나서 행동합니다. `networkidle`까지 기다린 뒤 DOM과 스크린샷을 보고, 셀렉터를 정한 다음 조작합니다.

## 실행 하나 따라가기 (예시)

"localhost:5173 로그인 버튼 확인해줘"라고 한 경우입니다.

1. Claude가 동적 앱이고 서버가 꺼져 있다고 판단해 `python scripts/with_server.py --help`를 먼저 실행합니다(SKILL.md:14, 25).
2. Claude가 `test.py`를 씁니다. 순서는 `chromium.launch(headless=True)` → `goto('http://localhost:5173')` → `wait_for_load_state('networkidle')` → `/tmp/inspect.png` 스크린샷 → `page.locator('button').all()`로 버튼 목록 출력입니다.
3. `with_server.py --server "npm run dev" --port 5173 -- python test.py`를 실행합니다.
4. 스크립트가 `npm run dev`를 띄우고 5173 포트가 열릴 때까지 최대 30초 기다립니다(`:23-32`, `--timeout`으로 조정). 30초가 지나면 `RuntimeError`가 납니다(`:80`).
5. 서버가 준비되면 `python test.py`를 실행하고, 그 종료 코드를 그대로 돌려줍니다(`:88-89`).
6. 성공이든 실패든 `finally`에서 서버에 `terminate()`를 보내고, 5초 안에 안 꺼지면 `kill()`합니다(`:91-102`).
7. Claude가 출력된 버튼 목록과 스크린샷을 보고 "Login" 버튼을 찾습니다. 클릭 스크립트를 한 번 더 돌린 뒤 결과를 알려 줍니다.

## 쓰다가 걸릴 수 있는 것

보안 문제는 아니고 동작 문제입니다.

- **서버 출력을 읽지 않습니다.** stdout/stderr를 `PIPE`로 받기만 하고 읽지 않습니다(`:72-73`). 로그가 많은 서버는 파이프 버퍼가 차서 멈출 수 있습니다(추정).
- **포트만 보고 준비됐다고 판단합니다.** 그 포트를 다른 프로세스가 이미 쓰고 있으면 바로 "ready"로 넘어가 엉뚱한 서버를 테스트합니다(`:28`).
- **자식 프로세스가 남을 수 있습니다.** `shell=True`라서 `terminate()`는 셸에 갑니다. `npm run dev`가 띄운 node 프로세스는 남아 포트를 계속 잡고 있을 수 있습니다(추정).
- **예제 경로가 로컬에 없습니다.** `examples/` 두 파일이 `/mnt/user-data/outputs/`에 저장합니다(`console_logging.py`, `static_html_automation.py`). 로컬에는 없는 경로라서, Claude가 이 예제를 그대로 따라 쓰면 저장 단계에서 실패합니다.
- **웹페이지 내용이 Claude에게 그대로 들어갑니다.** 테스트하는 페이지에 이상한 문구가 있으면 Claude가 그 지시를 따르려 할 수 있습니다(추정). 내 앱만 열 때는 문제가 적습니다.

---
읽은 것: `SKILL.md`, `scripts/with_server.py`, `examples/` 3개, `LICENSE.txt` 앞부분(Apache 2.0). 실제로 실행해 보지는 않았고, 이 폴더에는 출처(만든 사람이나 원본 저장소)가 적혀 있지 않습니다. 정확한 설치 명령과 권한 설정까지 보고 싶으면 "아주 자세히"라고 말씀해 주세요.