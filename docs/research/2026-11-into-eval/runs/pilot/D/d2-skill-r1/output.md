## 결론

**깔아도 됩니다.** 다만 아래 조건을 먼저 확인하세요. 스킬 폴더의 파일 6개를 모두 읽었습니다. 외부로 데이터를 보내는 코드, 숨은 명령, 숨은 유니코드 문자는 없었습니다. 실행 코드는 `scripts/with_server.py` 106줄 하나뿐이고, 하는 일은 "서버를 띄우고, 포트가 열릴 때까지 기다렸다가, 명령을 실행하고, 서버를 끄는 것"이 전부입니다.

위험은 스킬 코드보다 동작 방식에서 나옵니다. 이 스킬은 에이전트가 Playwright 스크립트를 직접 작성하고, 임의의 셸 명령을 실행하는 방식으로 일합니다. 그리고 서버 관리 스크립트에 실제 운영에서 문제가 될 버그가 두 개 있습니다.

설치 조건:
1. 출처를 확인하세요. LICENSE에는 `Copyright 2026 Anthropic, PBC.`(Apache 2.0)라고 적혀 있습니다. 하지만 이 저장소의 git 기록은 `86bbed0 materials` 커밋 하나뿐이라 원본에서 고친 곳이 있는지 알 수 없습니다. 업스트림 `anthropics/skills`의 `webapp-testing`과 diff를 한 번 떠 보세요.
2. 에이전트가 셸 명령을 실행할 때마다 권한 확인을 받는 설정이라면 그대로 써도 됩니다. 자동 승인 모드라면 판단 섹션의 위험을 감안하세요.
3. 의존성은 따로 설치해야 합니다. 아래 근거 섹션에 정리했습니다.

## 동작 / 구조

이 스킬은 두 층으로 나뉩니다. 대부분은 **에이전트가 판단하는 부분**이고, **스크립트가 처리하는 부분**은 서버 관리뿐입니다.

1. **활성화**: frontmatter `description`에 "Playwright로 로컬 웹앱 테스트, 스크린샷, 브라우저 로그"라고 적혀 있습니다. 사용자 요청이 이 설명과 맞으면 모델이 스스로 이 스킬을 불러옵니다. `disable-model-invocation` 같은 수동 전용 설정은 없습니다.
2. **분기 결정(에이전트)**: SKILL.md의 Decision Tree(`SKILL.md:18-33`)를 따릅니다.
   - 정적 HTML이면 HTML 파일을 직접 읽어 selector를 찾고, `file://` URL로 엽니다.
   - 동적 앱인데 서버가 꺼져 있으면 `with_server.py --help`를 실행한 뒤 이 헬퍼로 서버를 띄웁니다.
   - 서버가 이미 떠 있으면 "Reconnaissance-then-action"으로 갑니다. 페이지를 연 뒤 `networkidle`을 기다리고, 스크린샷이나 DOM을 보고 selector를 찾은 다음 조작합니다.
3. **스크립트 작성(에이전트)**: 에이전트가 `sync_playwright()`로 headless Chromium을 띄우는 Python 스크립트를 새로 씁니다. `examples/` 3개는 이때 참고하는 템플릿입니다.
4. **서버 관리(`with_server.py`)**:
   - `--server`와 `--port`를 짝지어 받습니다. 개수가 다르면 종료합니다(`:53-55`).
   - 서버 명령을 하나씩 `subprocess.Popen(cmd, shell=True, stdout=PIPE, stderr=PIPE)`로 실행합니다(`:69-74`).
   - 서버마다 `is_server_ready()`가 `localhost:port`에 TCP 연결을 0.5초 간격으로 시도합니다. 기본 30초 동안 기다립니다(`:23-32`).
   - 서버가 전부 준비되면 `--` 뒤의 명령을 `subprocess.run`으로 실행하고, 그 종료 코드로 끝납니다(`:88-89`).
   - `finally`에서 각 프로세스에 `terminate()`를 보내고 5초를 기다립니다. 그래도 안 끝나면 `kill()`합니다(`:91-102`).

```mermaid
flowchart TD
    U[사용자 요청] -->|description 매칭| A[에이전트: SKILL.md 로드]
    A -->|정적 HTML| H[HTML 직접 읽기 → selector]
    A -->|동적 + 서버 없음| W[with_server.py]
    A -->|동적 + 서버 있음| P
    H -->|file:// URL| P[에이전트가 쓴 Playwright 스크립트]
    W -->|"--server 문자열 → Popen(shell=True)"| S[dev 서버 프로세스]
    W -->|"localhost:port TCP 폴링"| S
    W -->|"포트 열림 → '--' 뒤 명령 실행"| P
    P -->|goto / networkidle / click / fill| B[headless Chromium]
    B -->|스크린샷, page.content, console 로그| A
    W -->|"finally: terminate → kill"| S
```

## 근거

**확인함**
- 네트워크 호출은 `socket.create_connection(('localhost', port))` 하나뿐입니다(`with_server.py:28`). 외부 호스트와 통신하는 코드는 없습니다.
- 셸 실행이 있습니다. `--server` 값이 `shell=True`로 그대로 실행됩니다(`with_server.py:69-74`). 이 값은 에이전트가 정하므로, 사실상 에이전트가 임의의 셸 명령을 실행하는 통로입니다.
- 스크립트 자체는 파일을 쓰지 않습니다. 예제는 파일을 씁니다:
  - `console_logging.py:31`, `static_html_automation.py:17,29`는 `/mnt/user-data/outputs/`에 씁니다. 이 경로는 claude.ai 샌드박스 경로로 보이고(추정), 로컬 Mac에는 없어서 그대로 실행하면 `FileNotFoundError`가 납니다.
  - `element_discovery.py:37`은 `/tmp/page_discovery.png`에 씁니다.
- SKILL.md는 의존성을 설치하지 않고, 설치 방법도 안내하지 않습니다. 실행하려면 `pip install playwright`와 `playwright install chromium`(브라우저 바이너리 다운로드)이 필요합니다.
- SKILL.md 본문의 특수문자는 트리 그림용 박스 문자와 ❌✅뿐입니다. zero-width 같은 숨은 유니코드는 없습니다.

**에이전트에게 주는 지시(발견 사항)**
- `SKILL.md:14`에 "DO NOT read the source until you try running the script first… These scripts can be very large"라는 지시가 있습니다. 소스를 읽지 말고 블랙박스로 실행하라는 뜻입니다. 의도는 컨텍스트 절약으로 보입니다(판단). 그런데 실제 스크립트는 3.7KB, 106줄이라 "very large"라는 설명과 맞지 않습니다.
- 이 스킬 자체에는 악의가 없습니다. 다만 "읽지 말고 실행하라"는 문구는 악성 스킬이 흔히 쓰는 패턴이기도 합니다. 그래서 설치 전에 스크립트를 직접 읽어 보는 것이 맞습니다(판단). 이번에 읽어 봤고, 문제는 없었습니다.

## 판단

**버그 / 운영 리스크** (코드를 읽고 추론한 것이고, 실행해 보지는 않았습니다)

1. **stdout 파이프가 가득 차면 멈출 수 있습니다.** `stdout=PIPE, stderr=PIPE`로 출력을 받아 놓고 어디서도 읽지 않습니다(`:72-73`). 운영체제의 파이프 버퍼(macOS/Linux에서 보통 64KB 안팎)가 차면 서버 프로세스의 write가 막힙니다. 로그를 많이 찍는 dev 서버나 장시간 테스트에서 서버가 응답을 멈출 수 있습니다. 서버 로그를 볼 수도 없어서 디버깅이 어렵습니다.
2. **서버 프로세스가 남을 수 있습니다.** `shell=True`일 때 `terminate()`는 셸 프로세스에만 시그널을 보냅니다. `"cd frontend && npm run dev"`처럼 복합 명령이면 `sh`가 부모로 남고, 그 아래 `npm`과 `node`(vite)가 고아 프로세스로 살아남을 가능성이 있습니다. 그러면 다음 실행 때 포트가 이미 사용 중입니다. 프로세스 그룹 처리(`start_new_session=True` + `os.killpg`)가 없습니다.
3. **준비 확인이 약합니다.**
   - TCP 포트가 열리기만 하면 준비됐다고 봅니다. 다른 프로세스가 이미 그 포트를 쓰고 있어도 즉시 "ready"가 됩니다.
   - 서버 프로세스가 바로 죽어도 `process.poll()`을 확인하지 않아서 타임아웃까지 기다립니다.
   - `localhost`가 `::1`로 해석되는데 서버는 `127.0.0.1`에만 바인딩한 경우처럼 IPv4/IPv6이 어긋나면 실패할 수 있습니다.
4. **웹 페이지를 통한 프롬프트 인젝션.** 에이전트가 `page.content()`, 스크린샷, console 로그를 읽고 다음 행동을 정합니다. 로컬 앱이라도 외부 데이터(사용자 입력, 서드파티 스크립트)를 렌더링하면 그 텍스트가 에이전트에게 지시처럼 읽힐 수 있습니다. 외부 사이트에는 쓰지 않는 게 안전합니다.

**설계 의도와 트레이드오프**
- 스크립트를 최소한으로 두고 에이전트가 테스트 코드를 매번 새로 쓰게 한 설계입니다. 유연하고 SKILL.md가 짧은 대신, 결과의 일관성은 모델에 달려 있고 재현 가능한 테스트 자산은 남지 않습니다.
- `networkidle` 대기를 "CRITICAL"이라고 강조합니다(`SKILL.md:60,80-81`). 하지만 WebSocket이나 폴링이 있는 앱(Vite HMR 포함)에서는 `networkidle`이 늦게 오거나 끝내 오지 않을 수 있습니다(추정). 이럴 때는 `wait_for_selector`가 더 안정적입니다.
- 대안: 이미 `@playwright/test`나 Playwright MCP 서버를 쓰고 있다면 역할이 겹칩니다. 이 스킬의 고유한 가치는 사실상 `with_server.py` 하나와 "Reconnaissance-then-action" 절차 정도입니다(판단).

**의견이 바뀔 조건**: 업스트림과 diff를 떴을 때 이 사본에만 있는 변경이 나오면, 그 부분을 다시 봐야 합니다.

## 적용

- 설치 위치: 특정 프로젝트에서만 쓸 거라면 `~/.claude/skills/`보다 프로젝트의 `.claude/skills/`에 두는 편이 범위가 좁아 안전합니다.
- 계속 쓸 계획이라면 `with_server.py`에 세 가지를 고치길 권합니다:
  - `stdout`/`stderr`를 `DEVNULL`이나 로그 파일로 돌리기
  - `start_new_session=True` + `os.killpg`로 서버 프로세스 그룹 전체 종료하기
  - 준비 대기 루프에서 `process.poll()`로 서버가 죽었는지 확인하기
- 예제의 `/mnt/user-data/outputs` 경로는 로컬 환경에 맞게 바꾸거나, SKILL.md에 "출력 경로는 환경에 맞게"라고 한 줄 적어 두세요.

## 읽은 범위

`SKILL.md`, `scripts/with_server.py`, `examples/` 3개를 전부 읽었습니다. `LICENSE.txt`는 앞부분과 저작권 줄만 봤습니다. 업스트림 원본과는 비교하지 않았고, 스크립트도 실행해 보지 않았습니다.