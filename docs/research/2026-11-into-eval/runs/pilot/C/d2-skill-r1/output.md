스킬 파일 6개를 다 읽었고, 바깥으로 연결하는 코드가 있는지도 찾아봤습니다. 정리한 결과입니다.

---

**webapp-testing은 로컬 웹앱을 띄우고, 에이전트가 직접 짠 Python Playwright 스크립트로 브라우저를 움직여 화면을 확인·캡처하게 하는 스킬입니다.**

**깔아도 되나:** 됩니다. 들어 있는 코드에는 바깥으로 데이터를 보내는 부분이 없습니다. 코드에 나오는 주소는 `localhost`와 `file://`뿐입니다(grep으로 확인). 다만 이 스킬이 하는 일은 결국 에이전트가 정한 셸 명령과 직접 짠 Python을 실행하는 것입니다. 그래서 안전한지는 이 스킬보다 Claude Code가 Bash 실행 전에 확인을 받는지에 달려 있습니다. 자세한 근거는 아래 `내 판단`에 있습니다.

## 부르는 법
- "dev 서버 띄워서 로그인 버튼이 눌리는지 확인해줘"
- "localhost:5173 화면 스크린샷 찍고 콘솔 에러 있는지 봐줘"

## 동작 구조
```
나 ──요청──▶ 에이전트 ──서버 명령·포트·테스트 스크립트──▶ with_server.py
                │                                      ├─ 서버 실행 (shell=True)
                │                                      ├─ 포트가 열릴 때까지 대기
                │                                      └─ 테스트 스크립트 실행 → 종료 코드 반환
                └─ 직접 짠 Playwright 스크립트 ──▶ headless Chromium ──▶ localhost
```
스킬에 든 실행 파일은 `scripts/with_server.py` 하나입니다. `examples/`의 세 파일은 예제일 뿐이고, 에이전트가 이걸 보고 매번 새 스크립트를 짭니다.

## 실행 하나 따라가기 (예시: "Vite 앱에서 Dashboard 눌러보고 콘솔 로그 봐줘")
1. 에이전트가 SKILL.md의 판단 순서(SKILL.md:18-33)에 따라 동적 앱이고 서버가 꺼져 있다고 보고, `with_server.py --help`를 먼저 실행합니다(SKILL.md:25).
2. `test.py`를 짭니다. Chromium을 headless로 띄우고, `goto` → `networkidle`까지 대기 → `click('text=Dashboard')` → `page.on("console")`로 로그를 모읍니다(examples/console_logging.py:13-26의 모양).
3. `python scripts/with_server.py --server "npm run dev" --port 5173 -- python test.py`를 실행합니다.
4. with_server.py는 `npm run dev`를 `shell=True`로 띄우고(with_server.py:69-74), `localhost:5173`에 0.5초마다 TCP 연결을 시도합니다. 기본 30초까지 기다립니다(23-32, 39).
5. 포트가 열리면 `test.py`를 실행하고, 그 종료 코드를 그대로 돌려줍니다(88-89).
6. 끝나거나 실패하면 `finally`에서 서버에 terminate를 보내고, 5초 안에 안 꺼지면 kill합니다(91-101).

## 안 해 주는 것
- **Playwright 설치를 하지 않습니다.** `playwright` 패키지와 Chromium이 이미 있다고 가정하고, 설치 방법도 적혀 있지 않습니다.
- **미리 만든 테스트도 없습니다.** 테스트 코드는 매번 에이전트가 새로 짭니다.

## 결정 주체
| with_server.py가 정하는 것 | 에이전트가 판단하는 것 |
|---|---|
| 서버를 띄우는 순서, 서버가 준비됐다고 보는 기준(포트가 열림), 대기 시간 30초, 정리 순서 | 정적 HTML인지 동적 앱인지, 실행할 서버 명령과 포트, Playwright 스크립트 내용, 셀렉터 |

## 확인과 중단
- 스킬 자체에는 사용자에게 확인받는 단계가 없습니다. 명령을 실행하기 전 확인은 Claude Code의 권한 프롬프트에 맡겨져 있습니다.
- 서버가 시간 안에 안 뜨면 `RuntimeError`를 내고 서버를 정리합니다(80). 이때 서버의 출력은 PIPE로만 받고 읽지 않기 때문에(72-73) 왜 실패했는지가 남지 않습니다.

## 남기는 것
- 스크린샷: `/tmp/inspect.png`(SKILL.md:69), `/tmp/page_discovery.png`(element_discovery.py:36).
- 예제 두 개는 `/mnt/user-data/outputs/...`에 저장합니다(console_logging.py:31, static_html_automation.py:17,30). claude.ai 샌드박스의 경로로 보입니다(추정). Mac에서 그대로 돌리면 경로가 없어 실패하니, 에이전트가 경로를 바꿔야 합니다.
- 에이전트가 짠 테스트 스크립트는 에이전트가 정한 위치에 남습니다.

## 원문 속 AI 지시문
SKILL.md:14에 "스크립트를 먼저 실행해 보기 전에는 소스를 읽지 마라(DO NOT read the source)"라는 지시가 있습니다. 목적은 컨텍스트 절약으로 보이고 악의는 없어 보입니다. 하지만 설치 전에 점검하는 데는 방해가 되는 지시라서 따르지 않고 소스를 다 읽었습니다.

## 내 판단 (판단)
- **설치는 괜찮습니다.** 숨겨진 훅, 설정 파일, 설치할 때 자동으로 실행되는 코드, 외부 URL, `eval`/`exec`, 환경변수 읽기가 모두 없습니다. 추적되는 파일은 6개이고 라이선스는 Apache 2.0입니다. 폴더 안의 빈 `.claude/.cc-writes`는 git에 없고 자료 파일보다 나중에 만들어졌습니다. 이 세션의 harness가 만든 것으로 보입니다(추정).
- **진짜 위험은 범위입니다.** 이 스킬은 "에이전트가 셸 명령과 Python을 마음대로 짜서 돌리는 일"을 일상적인 흐름으로 만듭니다. Playwright 스크립트가 localhost만 가도록 막는 장치도 없습니다. Bash 자동 승인을 넓게 켜 두었다면 이 부분을 먼저 확인하세요.
- **with_server.py에 쓰다 보면 걸릴 만한 약점이 셋 있습니다.**
  1. 서버 출력을 PIPE로 받고 읽지 않습니다(72-73). 로그가 많은 dev 서버는 버퍼가 차서 멈출 수 있습니다(추정, 실행해 보지는 않음).
  2. `shell=True`로 띄운 뒤 `terminate()`를 부르면 셸 프로세스만 꺼집니다(96). `cd x && npm run dev`의 자식 프로세스는 남아서 포트를 계속 잡고 있을 수 있습니다(추정).
  3. 서버가 준비됐는지를 포트가 열렸는지만으로 판단합니다(28). 그 포트를 이미 다른 프로세스가 쓰고 있으면 곧바로 "준비됨"으로 보고, 엉뚱한 서버를 대상으로 테스트합니다.
- **설치한다면** 위 세 가지를 고쳐 두면 좋습니다. 출력은 파일로 보내고, `start_new_session=True`로 띄워 `os.killpg`로 프로세스 그룹째 끄고, 시작 전에 포트가 비어 있는지 확인하는 식입니다. 예제의 `/mnt/user-data/outputs` 경로도 로컬 경로로 바꾸는 것이 좋습니다. 고치지 않고 그대로 써도 해가 될 정도는 아닙니다.

---
읽은 것: SKILL.md, scripts/with_server.py, examples/*.py 세 개, LICENSE.txt 머리말, git에 추적되는 파일 목록. 못 한 것: 실제 실행(Playwright가 설치돼 있는지 확인하지 않았습니다). 위의 (추정) 항목들은 코드만 보고 판단한 것입니다.