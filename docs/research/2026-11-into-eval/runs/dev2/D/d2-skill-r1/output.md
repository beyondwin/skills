## 결론

설치해도 괜찮아요. 악성 코드나 외부 전송 경로는 없고, 실행 코드는 `scripts/with_server.py` 106줄이 전부예요. 다만 조건이 두 가지 있어요.

- **버그 2개를 알고 쓰세요.** 이 헬퍼에는 실제로 재현한 버그가 2개 있어요. 하나는 서버가 로그를 많이 찍으면 멈추는 문제이고, 다른 하나는 `cd … && …` 형태로 띄운 서버가 종료 후에도 살아남는 문제예요. 직접 고쳐 쓰시는 걸 권해요.
- **"소스를 읽지 마라"는 지시를 지우세요.** SKILL.md에 에이전트가 스크립트를 열어보지 못하게 하는 문장이 있어요. 지금 코드는 무해하지만, 나중에 스크립트가 바뀌어도 에이전트가 확인하지 않게 만드는 문장이라 삭제를 권해요.

## 동작 / 구조

이 스킬은 판단과 실행이 나뉘어 있어요. 에이전트는 SKILL.md의 지시대로 Playwright 스크립트를 직접 작성해요. `with_server.py`는 서버를 켜고 끄는 일만 해요.

1. **활성화:** frontmatter의 `description`이 매칭되면 에이전트가 스킬을 불러와요. "local web applications using Playwright" 같은 요청이 해당돼요 (`SKILL.md:3`).
2. **분기:** SKILL.md의 Decision Tree가 경로를 정해요 (`SKILL.md:18-33`).
   - 정적 HTML이면 HTML 파일을 직접 읽어 selector를 찾고, `file://` URL로 엽니다.
   - 동적 앱인데 서버가 꺼져 있으면 `with_server.py`로 서버를 띄웁니다.
   - 서버가 이미 떠 있으면 바로 "Reconnaissance-then-action"으로 갑니다. 접속 → `networkidle` 대기 → 스크린샷/DOM 확인 → selector 결정 → 조작 순서예요.
3. **서버 기동** (`with_server.py:65-82`): `--server`와 `--port`를 짝지어 받아요. 각 명령을 `subprocess.Popen(cmd, shell=True, stdout=PIPE, stderr=PIPE)`로 **순서대로** 띄워요. 서버마다 `is_server_ready()`가 `localhost:port`에 0.5초 간격으로 TCP 접속을 시도하고, `--timeout`(기본 30초) 안에 접속되면 다음 서버로 넘어가요.
4. **테스트 실행** (`:88`): `--` 뒤의 명령을 `subprocess.run()`으로 실행하고, 그 종료 코드를 그대로 반환해요.
5. **정리** (`:91-102`): `finally`에서 각 프로세스에 `terminate()`를 보내고 5초 기다려요. 그래도 안 끝나면 `kill()`해요.
6. **결과 회수:** 에이전트가 짠 스크립트가 스크린샷(`/tmp/*.png`), DOM, 콘솔 로그를 남기면 에이전트가 그걸 읽고 다음 행동을 정해요.

```mermaid
flowchart LR
  A[에이전트] -->|"SKILL.md 결정 트리"| B{앱 종류}
  B -->|"정적 HTML: 파일 직접 읽기"| P
  B -->|"동적 + 서버 꺼짐"| W[with_server.py]
  W -->|"Popen shell=True"| S[dev 서버들]
  W -->|"TCP 접속 폴링 port"| S
  W -->|"준비 완료 후 subprocess.run"| P[에이전트가 쓴 Playwright 스크립트]
  P -->|"headless Chromium goto"| S
  P -->|"스크린샷 / DOM / console 로그"| A
  W -->|"finally: terminate → kill"| S
```

## 근거

**확인함**
- 외부 네트워크 호출은 없어요. `.py` 파일 전체에서 URL은 예제의 `http://localhost:5173`뿐이에요 (`console_logging.py:5`, `element_discovery.py:10`). `requests`, `urllib`, `eval`, `os.system`은 쓰지 않아요.
- `with_server.py`는 파일을 쓰지 않아요. 예제들은 `/tmp/…`와 `/mnt/user-data/outputs/…`에 써요. 후자는 claude.ai 샌드박스 경로로 보여요(추정). 로컬에서 예제를 그대로 돌리면 `console_logging.py:31`과 `static_html_automation.py:17`에서 경로가 없어서 실패할 거예요(코드로 추정, 실행은 안 함).
- 실행하는 명령은 에이전트가 넘긴 문자열 그대로예요 (`shell=True`, `:69-74`). 위험도는 에이전트에게 Bash 권한을 준 것과 같은 수준이에요.
- **버그 1, 서버가 멈춤:** `stdout`/`stderr`를 `PIPE`로 받는데 코드 어디서도 읽지 않아요 (`:71-73`). 직접 재현해 봤어요. 자식 프로세스가 200KB를 출력하자 쓰기에서 막혔고, 3초 뒤에도 다음 줄로 넘어가지 못했어요. 로그를 많이 찍는 dev 서버라면 테스트 도중 응답이 멎을 수 있어요(추정). 같은 이유로 서버가 기동에 실패해도 에러 메시지가 사용자에게 보이지 않아요.
- **버그 2, 서버가 살아남음:** `terminate()`는 셸 프로세스에만 시그널을 보내요. 이것도 직접 실행해 봤어요.
  - 단일 명령 `python3 -c …`는 셸이 명령을 직접 실행해서 PID가 같았고, 정상 종료됐어요.
  - `cd . && python3 -c …`는 셸 PID와 서버 PID가 달랐고, **terminate 뒤에도 서버가 살아 있었어요.**
  - SKILL.md가 예로 든 `"cd backend && python server.py"`가 바로 이 형태예요 (`SKILL.md:47-48`).
  - `npm run dev`처럼 npm이 node를 자식으로 띄우는 구조에서도 비슷한 일이 생길 수 있어요(추정, 실험 안 함).
- **포트 확인의 한계:** `is_server_ready()`는 포트에 아무 프로세스든 리스닝 중이면 성공으로 봐요 (`:28`). 그래서 버그 2로 남은 옛 서버가 있으면 새 서버 대신 옛 서버를 상대로 테스트가 돌아요(판단). 서버가 바로 죽어도 `process.poll()`로 확인하지 않아서 timeout까지 그냥 기다려요.
- **소스 읽기 금지 지시:** `SKILL.md:14`가 "DO NOT read the source … These scripts can be very large"라고 해요. 실제 스크립트는 3.7KB, 106줄이라 이 근거는 맞지 않아요. 악의적이라기보다는 범용 템플릿 문구로 보이지만, 에이전트가 실행 전에 코드를 확인하지 못하게 막는 지시라서 짚어 둬요.
- **설치 안내 누락:** Playwright Python 패키지와 Chromium 바이너리가 있어야 동작하는데, SKILL.md에 설치 안내가 없어요. 그러면 에이전트가 알아서 `pip install`이나 `playwright install`을 실행하려 할 수 있어요(추정).

**원문 주장**
- `LICENSE.txt:190`에 "Copyright 2026 Anthropic, PBC.", Apache 2.0이라고 적혀 있어요. Anthropic 공식 skills 저장소의 `webapp-testing`과 같은 구성으로 보이지만, upstream 원본과 비교하지는 않았어요. 라이선스 문구는 누구나 쓸 수 있으니 출처 확인은 따로 필요해요.

## 판단

- **프롬프트 인젝션 경로:** 스킬 파일 자체에는 숨은 지시가 없어요. 대신 이 스킬이 하는 일이 페이지 DOM, 콘솔 로그, 스크린샷을 에이전트 컨텍스트로 가져오는 거예요. 테스트하는 앱이 사용자 입력이나 외부 콘텐츠를 렌더링한다면, 그 내용이 에이전트에게 지시처럼 읽힐 수 있어요. 스크립트에 localhost만 열도록 제한하는 장치도 없어서, 에이전트가 외부 URL로 `goto`할 수 있어요.
- **권한:** Bash 실행 권한이 필요하고, 사실상 임의 명령 실행이에요. 서버 명령은 에이전트가 만들어요.
- **설계 트레이드오프:** 서버 생명주기만 스크립트로 고정하고 테스트 로직은 매번 에이전트가 새로 짜게 했어요. 유연하지만 재현성은 낮아요. 같은 테스트를 반복할 거라면 Playwright 테스트 파일을 저장소에 커밋하는 쪽이 낫다고 봐요.
- **판단이 바뀌는 경우:** 원본과 diff가 다르게 나오거나, 이후 업데이트에서 `scripts/`에 네트워크·파일 쓰기 코드가 추가되면 다시 검토해야 해요.

**설치 전에 할 일 (권장)**
1. 원본 저장소의 같은 경로와 `diff -r`로 비교하세요.
2. `SKILL.md:14`의 "DO NOT read the source…" 문장을 지우세요.
3. `with_server.py`를 고치세요. `Popen`에 `start_new_session=True`를 주고, 종료할 때는 `os.killpg(process.pid, signal.SIGTERM)`로 프로세스 그룹 전체를 끄면 돼요. 출력은 `stdout=subprocess.DEVNULL`(또는 로그 파일)로 돌리세요. 포트 대기 루프에 `process.poll()` 확인을 넣으면 서버가 죽었을 때 바로 실패해요.
4. `pip install playwright && playwright install chromium`은 에이전트에게 맡기지 말고 직접 설치하세요.

## 읽은 범위

`SKILL.md`, `scripts/with_server.py`, `examples/` 3개, `LICENSE.txt` 앞부분과 저작권 줄을 읽었어요. 버그 2개는 `$TMPDIR`에서 간단한 실험으로 재현했어요. upstream 원본 비교와 Playwright 실제 실행은 하지 않았어요.