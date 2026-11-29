## 결론

**설치해도 됩니다. 조건이 몇 가지 있습니다.** 파일 6개를 모두 읽었고, 악성 코드, 외부 전송, 숨은 지시문은 없었습니다(확인함). 다만 사용 전에 알아둘 점이 있습니다.

- `scripts/with_server.py`에는 서버 출력 파이프를 읽지 않는 문제와 정리할 때 자식 프로세스가 남을 수 있는 문제가 있습니다. 실무에서 걸릴 수 있는 결함입니다.
- `examples/` 중 두 파일은 로컬 Mac에 없는 경로(`/mnt/user-data/outputs`)에 결과를 씁니다.
- Playwright 설치 절차는 스킬에 적혀 있지 않습니다.

## 동작 / 구조

이 스킬은 거의 전부 **에이전트가 직접 Playwright 스크립트를 작성하게 하는 지침**입니다. 실제로 실행되는 코드는 `with_server.py` 하나뿐입니다.

1. **활성화**: frontmatter의 `description`(`SKILL.md:3`)에 "local web applications", "screenshots", "browser logs" 같은 표현이 있습니다. 요청이 이 설명과 맞으면 모델이 알아서 스킬을 불러옵니다. `disable-model-invocation` 같은 제한은 없습니다.
2. **판단은 에이전트 몫**: `SKILL.md:18-33`의 decision tree를 따라 갈래를 고릅니다.
   - 정적 HTML이면 파일을 직접 읽어 selector를 찾습니다.
   - 서버가 꺼져 있으면 `with_server.py`를 씁니다.
   - 서버가 이미 떠 있으면 "Reconnaissance-then-action" 순서로 갑니다. `networkidle`까지 기다리고, 스크린샷을 찍거나 DOM을 보고, selector를 정한 뒤 조작합니다.
3. **`with_server.py` 실행 순서**:
   - `--server` / `--port` 쌍을 `argparse`의 `action='append'`로 받습니다(`:37-38`).
   - 서버마다 `subprocess.Popen(cmd, shell=True, stdout=PIPE, stderr=PIPE)`로 띄웁니다(`:69-74`).
   - `is_server_ready()`가 `localhost:port`에 TCP 연결이 될 때까지 0.5초 간격으로 확인합니다. 기본 제한은 30초입니다(`:23-32`). 서버는 **하나씩 차례로** 띄우고 기다립니다(`:65-82`).
   - 모든 서버가 준비되면 `--` 뒤의 명령을 `subprocess.run(args.command)`로 실행합니다. 이 명령은 shell을 거치지 않습니다(`:88`).
   - `finally`에서 각 서버에 `terminate()`를 보내고 5초를 기다립니다. 그래도 안 끝나면 `kill()`합니다(`:91-102`).
4. **결과물**: 에이전트가 작성한 스크립트가 스크린샷(`/tmp/...png`), DOM, console 로그를 남깁니다. 에이전트는 이것을 다시 읽고 다음 행동을 정합니다.

```mermaid
flowchart LR
    U[사용자 요청] -->|description 매칭| A[에이전트]
    A -->|decision tree 판단| W[with_server.py]
    W -->|"Popen(shell=True)"| S[dev 서버 프로세스]
    W -->|TCP connect 폴링| S
    W -->|"subprocess.run(command)"| P[에이전트가 쓴 Playwright 스크립트]
    P -->|goto / click / fill| B[headless Chromium]
    B -->|HTTP| S
    P -->|스크린샷·DOM·console 로그| A
    W -->|"terminate → kill"| S
```

## 근거

**보안 관점 (확인함)**
- `with_server.py`가 import하는 모듈은 `subprocess`, `socket`, `time`, `sys`, `argparse` 다섯 개뿐입니다(`:17-21`).
  - 외부 네트워크 호출은 없습니다. 연결하는 곳은 `localhost`뿐입니다(`:28`).
  - 파일 쓰기도 없습니다.
- 난독화, 설치 훅, 상주(persistence) 코드도 없습니다.
- 예제 3개는 `localhost:5173`이나 `file://`만 엽니다.
- 에이전트에게 사용자 몰래 무언가를 하라는 지시문은 없습니다.
- 출처: `LICENSE.txt:190`에 `Copyright 2026 Anthropic, PBC`, Apache 2.0이라고 적혀 있습니다. 이것은 **원문 주장**입니다. 공개된 `anthropics/skills` 저장소와 직접 diff해 보지는 못했습니다.

**결함 1: 서버 출력 파이프를 읽지 않음 (코드 확인함, 영향은 추정)**
- `stdout=PIPE, stderr=PIPE`로 띄우는데(`:72-73`), 코드 어디에서도 이 파이프를 읽지 않습니다.
- 추정되는 결과: OS 파이프 버퍼(보통 64KB)가 차면, 출력을 동기로 쓰는 서버(예: Python dev 서버, Linux의 Node)는 write에서 멈춥니다. 그러면 테스트가 이유 없이 hang합니다.
- 서버가 시작에 실패해도 그 에러 출력은 사용자에게 보이지 않습니다. 남는 건 `Server failed to start ... within 30s` 한 줄뿐입니다(`:80`).

**결함 2: 정리할 때 손자 프로세스가 남을 수 있음 (코드 확인함, 영향은 추정)**
- `shell=True`이므로 `terminate()`의 SIGTERM은 직계 자식인 `/bin/sh`에만 갑니다(`:96`).
- 프로세스 그룹(`start_new_session`)을 만들지 않으므로 그 아래 자식에게는 신호가 전달되지 않습니다.
- `cd frontend && npm run dev`처럼 shell이 중간에 남는 명령이라면 node 프로세스가 고아가 되어 포트를 계속 잡고 있을 수 있습니다. 실제로 남는지는 shell의 exec 최적화와 npm의 신호 전달 방식에 따라 달라집니다.

**결함 3: 준비 상태 확인이 허술함 (확인함)**
- TCP 연결이 되는지만 봅니다(`:28`).
- 그 포트를 **다른 프로세스가 이미 쓰고 있으면** 곧바로 "ready"로 판단합니다. 새 서버가 `EADDRINUSE`로 죽어도 테스트는 이전 서버를 대상으로 돌아갑니다.
- 서버 프로세스가 죽었는지(`poll()`)도 확인하지 않습니다. 그래서 즉시 실패한 경우에도 30초를 다 기다립니다.

**환경 불일치 (확인함)**
- `console_logging.py:31`과 `static_html_automation.py:17,29`는 `/mnt/user-data/outputs/`에 씁니다.
- 이 경로는 claude.ai 샌드박스의 경로 규칙으로 보입니다(추정). 로컬 Mac에서는 브라우저 작업을 다 끝낸 뒤 마지막 단계에서 `FileNotFoundError`가 납니다.
- 반면 `element_discovery.py:37`과 `SKILL.md:69`는 `/tmp`를 씁니다. 파일마다 경로가 일관되지 않습니다.

## 판단

- **"source를 읽지 말라"는 지시(`SKILL.md:14`)**: 컨텍스트를 아끼려는 의도이고 악의는 없어 보입니다(판단).
  - 다만 "These scripts can be very large"라는 설명과 달리 스크립트는 105줄입니다.
  - 이 지시 때문에 에이전트는 위의 결함을 모른 채 블랙박스로 호출하게 됩니다.
  - 남이 만든 스킬이라면 사람이 직접 한 번 읽어야 합니다. 이번에 읽은 결과가 위 내용입니다.
- **설계상 임의 shell 실행**: `--server`의 값은 에이전트가 정해서 `shell=True`로 실행합니다. 스킬의 기능 자체가 그렇습니다. 그러니 Bash 권한 승인 프롬프트를 끄지 않는 것이 안전망입니다.
- **프롬프트 인젝션 경로**: 에이전트가 `page.content()`, console 로그, 스크린샷을 읽고 다음 행동을 정합니다. 그래서 테스트 대상 페이지에 사용자가 올린 콘텐츠나 외부 데이터가 섞여 있으면 그 텍스트가 에이전트 입력이 됩니다. 스킬 자체의 결함은 아닙니다. 다만 **신뢰할 수 없는 사이트에는 쓰지 않는 것**이 좋습니다.
- **빠진 의존성**: `pip install playwright`와 `playwright install chromium`은 어디에도 적혀 있지 않습니다. 설치되어 있지 않으면 에이전트가 스스로 설치를 시도할 수 있고, 이때 Chromium 다운로드라는 네트워크 접근이 생깁니다.
- 사소한 점: 오타 `abslutely`(`SKILL.md:14`)가 있습니다. `wait_for_timeout()` 사용을 권장하는데(`SKILL.md:89`), Playwright 공식 문서는 고정 대기를 권하지 않습니다.

## 적용 (설치 시 권장)

1. Playwright를 먼저 직접 설치합니다: `pip install playwright && playwright install chromium`
2. 예제 두 파일의 `/mnt/user-data/outputs/`를 `/tmp/`나 프로젝트 안 경로로 바꿉니다.
3. `with_server.py`는 짧은 테스트에는 그대로 써도 됩니다. 자주 쓸 거라면 다음 세 가지를 패치하는 게 좋습니다.
   - `Popen(..., stdout=DEVNULL 또는 로그 파일, stderr=STDOUT, start_new_session=True)`
   - 정리할 때 `os.killpg(process.pid, signal.SIGTERM)`
   - 준비 확인 루프 안에 `if process.poll() is not None: raise ...` 추가
4. Bash 권한 자동 승인은 켜지 않습니다.

## 읽은 범위

`SKILL.md`, `scripts/with_server.py`, `examples/` 3개는 전부 읽었습니다. `LICENSE.txt`는 머리 부분과 저작권 줄만 봤습니다. 결함 1·2를 실제로 재현해 보려 했지만, 샌드박스에서 임시 디렉터리 생성과 로컬 포트 사용이 막혀 실패했습니다. 그래서 결함 1·2의 영향 부분은 코드만 보고 내린 추정입니다. `anthropics/skills` 원본과의 diff는 하지 않았습니다.