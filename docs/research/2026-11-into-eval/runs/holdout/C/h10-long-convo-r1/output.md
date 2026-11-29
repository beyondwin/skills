`SubprocessCLITransport`는 `claude` CLI를 자식 프로세스로 띄우고 **stdin과 stdout 파이프로 줄 단위 JSON(NDJSON)을 주고받는** 원시 I/O 계층입니다.

**어떻게 통신하나:** 설정은 프로세스를 띄울 때 명령줄 플래그와 환경 변수로 한 번 넘깁니다. 그 뒤로는 계속 두 길로 오갑니다.
- **보내기:** `write()`가 JSON 문자열에 줄바꿈을 붙여 stdin에 씁니다.
- **받기:** `read_messages()`가 stdout을 한 줄씩 잘라 dict로 바꿔 돌려줍니다.

CLI는 늘 `--output-format stream-json`과 `--input-format stream-json` 모드로 실행됩니다(`subprocess_cli.py:523`, `:742`).

## 쓰임
SDK 안쪽의 `Query`가 이 transport 위에 control protocol과 메시지 라우팅을 얹습니다(`__init__.py:17-19`). 사용자가 이 클래스를 직접 쓸 일은 거의 없습니다. 예외는 원격 연결처럼 transport를 직접 만들 때로, 그때는 `Transport` ABC를 구현합니다(`__init__.py:11-14`).

## 입력과 출력
```
시작 시 1회:  ClaudeAgentOptions ──argv 플래그 + env──▶ claude 프로세스
보내기:       Query ──write("JSON\n")──▶ stdin
받기:         Query ◀──dict── read_messages() ◀── stdout (한 줄 = 메시지 하나)
진단:         options.stderr 콜백 ◀── stderr (콜백을 줬을 때만 파이프 연결)
종료:         end_input()/close() ──stdin EOF──▶ CLI가 마무리 후 종료
```

## 메시지 하나 따라가기: CLI의 첫 `init` 메시지
1. CLI가 stdout에 `{"type":"system","subtype":"init","claude_code_version":"2.1.0",...}\n`을 씁니다(예시).
2. anyio의 `TextReceiveStream`은 줄이 아니라 최대 64KiB 덩어리로 줍니다. 그래서 줄이 덩어리 둘에 걸쳐 올 수 있습니다(`:180-184`).
3. `_LineFramer.push()`가 덩어리를 쌓아 두다가 `\n`이 오면 완성된 줄만 돌려줍니다(`:195-204`).
4. `guard()`가 줄 길이가 `max_buffer_size`(기본 1MB)를 넘는지 봅니다. 아직 덜 받은 줄도 검사합니다(`:1065-1083`).
5. `_parse_stdout_line()`이 공백을 떼고 `{`로 시작하면 `json.loads`로 바꿉니다(`:224-235`).
6. `_check_claude_version()`이 처음 오는 `system/init`에서 버전을 읽습니다. `verbatim_prompts`를 켰는데 버전이 2.1.248보다 낮으면 경고를 남깁니다(`:1159-1189`). 이 예의 2.1.0이 그 경우입니다.
7. dict가 `yield`로 `Query`에 넘어갑니다(`:1082`).

## 주의할 점
stdout에서 `{`로 시작하지 않는 줄은 **오류 없이 버려지고** debug 로그만 남습니다(`:227-229`). `[SandboxDebug]` 같은 출력 때문에 넣은 처리입니다(#347). 반대로 `{`로 시작하는데 파싱이 안 되는 줄은 예외를 냅니다.

## 규칙
| 이럴 때 | 이렇게 |
|---|---|
| `write()`를 여러 곳에서 동시에 부름 | `_write_lock`으로 하나씩 씀. 준비 상태와 종료 여부도 잠금 안에서 확인(`:1020-1033`) |
| stdin 쓰기 실패 | `_ready=False`, `CLIConnectionError`(`:1037-1042`) |
| stdout이 닫혔는데 끝에 덜 끝난 줄이 남음 | 파싱되면 넘기고, 깨진 JSON이면 버림(`:1096-1103`) |
| stdout이 끝나고 프로세스 종료 코드가 0이 아님 | `ProcessError`. 단 `stderr` 필드에는 실제 출력이 아니라 고정 문구가 들어감(`:1112-1118`) |
| `options.stderr`를 안 줌 | stderr를 파이프로 잡지 않음(`stderr=None`, `:826`) |
| agents처럼 큰 설정 | 플래그로 넘기지 않고 stdin의 initialize 요청으로 보냄(`:247-249`, `:675-676`) |
| `resume`·`session_id` 값 | `--flag=value` 한 토큰으로 붙여 넘김. 값이 `-`로 시작해도 다른 플래그로 읽히지 않게 하려는 것(`:591-604`) |
| `close()` | 취소를 막는 scope 안에서 stdin을 닫고 5초 기다림 → 안 끝나면 terminate, 5초 → 그래도 안 끝나면 kill(`:949-1001`) |
| 파이썬 쪽이 먼저 죽음 | `atexit`가 남은 자식 프로세스에 SIGTERM을 보냄(`:72-82`) |

## 값과 기본값
- `max_buffer_size`: 기본 1MB(`:42`, `:262-266`). 메시지 하나가 이보다 크면 오류.
- `close()` 대기 시간: 단계마다 5초(`:961`, `:987`, `:994`, `:1000`).
- 프로세스에 넣는 환경 변수: `CLAUDE_CODE_ENTRYPOINT=sdk-py`(`options.env`로 덮을 수 있음), `CLAUDE_AGENT_SDK_VERSION`, `CLAUDE_CODE_SDK_READS_SESSION_STATE=1`. 부모의 `CLAUDECODE` 변수는 지움(`:764-816`).
- `CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK`: 설정하면 버전 경고를 건너뜀(`:268-270`).

## 고칠 곳
| 바라는 것 | 고칠 곳 | 함께 볼 것 |
|---|---|---|
| CLI 새 플래그 넘기기 | 코드 수정 없이 `extra_args`(`:690-704`), 아니면 `_build_command`(`:519-744`) | `ClaudeAgentOptions` 타입 |
| 원격 CLI에 붙기 | `Transport` 메서드 6개 구현(`__init__.py`) | `close()`는 스스로 시간 제한을 둬야 한다는 계약(`__init__.py:50-73`) |
| 줄 자르는 방식 바꾸기 | `_LineFramer`(`:177-210`) | stdout과 stderr가 같이 씀 |

## 파일 지도 (`subprocess_cli.py`)
| 줄 | 하는 일 |
|---|---|
| 42-82 | 상수, 살아 있는 자식 프로세스 추적과 atexit 정리 |
| 177-235 | 덩어리를 줄로 묶기, stdout 한 줄 파싱 |
| 272-450 | CLI 찾기(번들 → PATH → 알려진 경로), Windows `.bat`/`.cmd` 실행 거부 |
| 451-744 | 옵션을 argv 플래그로 바꾸기 |
| 746-870 | `connect()`: 환경 변수 구성, `anyio.open_process` |
| 872-915 | stderr를 줄 단위로 콜백에 전달 |
| 917-1050 | `close()` / `write()` / `end_input()` |
| 1052-1118 | `read_messages()` |
| 1153-1189 | `init` 메시지로 버전 확인 |

읽은 것은 `transport/__init__.py`와 `subprocess_cli.py` 전체입니다. 그 위에서 stdin으로 실제 어떤 메시지를 보내는지(control protocol, initialize 요청 내용)는 `Query` 쪽에 있어서 읽지 않았습니다.