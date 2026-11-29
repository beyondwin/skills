## 결론: 설치해도 됩니다

악성으로 볼 만한 부분은 없었습니다. 파일 6개(약 22KB)를 전부 읽었고, 네트워크 호출, 텔레메트리, 난독화, 숨김 파일, 설치할 때 자동으로 실행되는 훅이 하나도 없습니다. Python 파일은 모두 순수 ASCII라서 보이지 않는 유니코드 문자를 숨겨 넣을 여지도 없습니다. LICENSE는 Apache 2.0에 `Copyright 2026 Anthropic, PBC`라고 되어 있고, 구성으로 보면 Anthropic 공식 `anthropics/skills` 저장소의 `webapp-testing` 스킬과 같은 것으로 보입니다. 다만 저작권 표기는 누구나 복사해 넣을 수 있습니다. 출처를 확실히 하려면 원본과 diff해 보세요. 저는 네트워크로 원본을 받아 비교하지는 않았습니다.

(`.claude/.cc-writes`라는 빈 폴더가 하나 있는데, 제가 이 디렉터리로 들어올 때 Claude Code가 만든 것입니다. 스킬 파일이 아니고 git에도 올라가 있지 않습니다.)

## 내부 동작 방식

**1. 로딩 단계**
- 평소에는 `SKILL.md` frontmatter의 `name`과 `description`만 Claude 컨텍스트에 들어가 있습니다.
- "로컬 웹앱 테스트, 스크린샷, 콘솔 로그" 같은 요청이 오면 Claude가 본문(`SKILL.md`)을 읽습니다.

**2. 본문은 코드가 아니라 작업 지침입니다**
- 정적 HTML이면 파일을 직접 읽어 selector를 찾고 Playwright 스크립트를 씁니다.
- 동적 앱이면 서버를 띄우고, `networkidle`까지 기다린 뒤 스크린샷과 DOM으로 정찰하고 나서 조작합니다.
- 실제 테스트 코드는 Claude가 그때그때 새로 작성합니다. `examples/`는 그때 참고하는 패턴 모음입니다.

**3. `scripts/with_server.py`가 실제로 실행되는 유일한 도구입니다**
```
python scripts/with_server.py --server "npm run dev" --port 5173 -- python test.py
```
1. `--server`로 받은 문자열을 `subprocess.Popen(shell=True)`로 실행합니다 (`:69`).
2. 해당 포트에 0.5초 간격으로 TCP 연결을 시도하고, 연결되면 준비된 것으로 봅니다 (`:23-32`).
3. 모든 서버가 준비되면 `--` 뒤의 명령을 실행합니다 (`:88`).
4. `finally`에서 서버에 `terminate()`를 보내고, 5초 안에 안 죽으면 `kill()`합니다 (`:91-102`).

## 주의할 점

**보안·운영 측면**

- **"소스를 읽지 말고 실행하라"는 지시** (`SKILL.md:14`): Claude에게 스크립트를 블랙박스로 실행하라고 시킵니다. 현재 스크립트는 무해하니 지금은 문제가 없습니다. 하지만 나중에 업데이트된 버전을 다시 받으면, 바뀐 내용을 Claude가 검토하지 않고 실행하게 되는 구조입니다. 업데이트할 때마다 diff를 직접 확인하세요.
- **허용 목록(allowlist) 등록은 하지 마세요**: `--server` 인자는 그대로 셸 명령으로 실행됩니다. 그래서 `python scripts/with_server.py:*`를 permission allowlist에 넣으면 사실상 아무 셸 명령이나 확인 없이 허용하는 것과 같습니다. 실행할 때마다 확인 프롬프트를 받는 편이 안전합니다.
- **프롬프트 인젝션 위험**: 페이지 내용과 콘솔 로그가 Claude 컨텍스트에 들어옵니다. 원래 용도대로 자기 로컬 앱에 쓸 때는 괜찮지만, 신뢰할 수 없는 외부 사이트에는 쓰지 않는 게 좋습니다.

**`with_server.py`의 기능 버그** (보안 문제는 아니고 쓰다 보면 겪을 수 있는 것들)

- **서버가 멈출 수 있음** (`:72-73`): stdout과 stderr를 `PIPE`로 받기만 하고 읽지 않습니다. 로그가 많은 개발 서버는 파이프 버퍼(약 64KB)가 차면 거기서 멈춥니다. 서버가 시작에 실패해도 에러 출력이 버려져서 원인을 알 수 없습니다.
- **좀비 서버가 남을 수 있음** (`:96`): `shell=True`라서 `terminate()`가 셸 프로세스에만 갑니다. `cd frontend && npm run dev` 같은 명령이면 실제 node/vite 프로세스는 살아남아 포트를 계속 잡고 있을 수 있습니다.
- **다른 서버를 테스트할 수 있음** (`:28`): 해당 포트를 이미 다른 프로세스가 쓰고 있으면 바로 "준비됨"으로 판단합니다. 그러면 엉뚱한 서버를 대상으로 테스트가 돕니다. 반대로 서버가 곧바로 죽어도 그걸 감지하지 못하고 타임아웃까지 기다립니다.

**예제와 전제 조건**

- 예제 출력 경로가 `/mnt/user-data/outputs/`로 되어 있습니다. claude.ai 샌드박스용 경로라서 Mac에서는 `FileNotFoundError`가 납니다. 참고용 예제라 큰 문제는 아닙니다.
- `pip install playwright`와 `playwright install chromium`이 미리 되어 있어야 하는데 SKILL.md에 안내가 없습니다. 이때 Chromium 바이너리를 Microsoft CDN에서 받습니다. 표준적인 설치 경로입니다.

## 권장 사항

1. 원본과 비교해서 출처를 확인하세요:
   ```
   git clone --depth 1 https://github.com/anthropics/skills /tmp/upstream-skills
   diff -r /tmp/upstream-skills/skills/webapp-testing materials/skills/webapp-testing
   ```
2. 전역(`~/.claude/skills`)보다 필요한 프로젝트의 `.claude/skills/`에 설치하는 쪽을 권합니다.
3. 원하시면 `with_server.py`의 버그 두 가지를 고쳐 드릴 수 있습니다. 서버 로그는 파일로 돌리고, `start_new_session=True`와 `os.killpg`로 프로세스 그룹 전체를 종료하도록 바꾸는 방식입니다. 수정량은 몇 줄 정도입니다.