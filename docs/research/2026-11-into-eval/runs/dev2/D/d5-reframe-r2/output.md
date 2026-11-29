이전 답의 내용을 `materials/relay` 코드와 하나씩 대조해서 다시 정리했습니다. 대부분 맞지만 **재시도 횟수 하나가 틀렸습니다**. 기본값으로는 4번이 아니라 3번 시도한 뒤 park됩니다. 직접 실행해서 확인했습니다.

## 결론

- 요청은 `handle_request`에서 rate limit 검사를 거쳐 큐로 들어갑니다. 토큰이 없으면 429를 돌려주고 큐에 넣지 않습니다.
- 실패한 job은 기다리지 않고 큐 맨 뒤로 다시 들어갑니다. `max_retries=3`이면 **총 3번 시도**한 뒤 `parked`로 갑니다.
- spec(2026-10-01 approved)이 요구하는 두 가지가 아직 구현되지 않았습니다. 하나는 backoff, 다른 하나는 parked job에 에러 메시지를 남기는 것입니다.

## 동작

```mermaid
flowchart LR
    C[호출자] -->|job| H[handle_request]
    H -->|allow 호출| B[TokenBucket<br/>rate=5, capacity=10]
    B -->|False| R429[429 반환, 큐에 안 넣음]
    B -->|True| S[JobQueue.submit]
    S -->|"(job, 0) append"| P[(pending deque)]
    S --> R202[202 반환]
    P -->|popleft| W[run_once → handler]
    W -->|예외, tries+1 < max_retries| P
    W -->|예외, 한도 도달| K[(parked: job만 저장)]
```

1. **요청 진입** (`src/server.py:7-11`): `bucket.allow()`가 False면 429를 반환합니다. True면 `queue.submit(job)`을 호출하고 202를 반환합니다.
2. **rate limit** (`src/ratelimit.py:11-18`): 타이머 없이, 호출될 때 지난 시간 × `rate`만큼 토큰을 채우고 `capacity`를 넘지 않게 자릅니다. 토큰이 1 이상이면 1을 빼고 통과시킵니다.
   - bucket은 모듈 수준 객체 하나이고(`server.py:4`) 클라이언트별로 나뉘지 않습니다. 모든 요청이 한 bucket을 함께 씁니다.
   - 따라서 처음 10건까지는 한꺼번에 통과하고, 그 뒤로는 초당 약 5건만 통과합니다. 나머지는 429입니다.
3. **큐 투입** (`src/queue.py:11-12`): `(job, 0)`을 `pending` deque에 append합니다. 두 번째 값은 지금까지 실패한 횟수(`tries`)입니다.
4. **처리** (`src/queue.py:14-25`): `run_once()`는 job 하나를 `popleft`로 꺼내 handler를 호출합니다. 예외가 나면 다음처럼 처리합니다.
   - `tries + 1 < max_retries`이면 `(job, tries+1)`로 큐 **맨 뒤**에 다시 넣습니다. 대기 시간이 없으므로 앞에 있던 job들만 처리되면 바로 재시도됩니다.
   - 그렇지 않으면 `parked`에 `job`만 넣습니다. 예외 객체는 버려집니다.

## 이전 답 대조

| 이전 답의 주장 | 판정 | 근거 |
| --- | --- | --- |
| 흐름은 `handle_request` → `allow()` → `submit()` | 확인함 | `server.py:7-11` |
| 모듈 수준 singleton bucket(rate=5, capacity=10) | 확인함 | `server.py:4` |
| refill은 lazy, timer thread 없음 | 확인함 | `ratelimit.py:12-14` |
| 토큰이 부족하면 429, 큐에 안 들어감 | 확인함 | `server.py:8-9` |
| 통과하면 202, `(job, 0)` append | 확인함 | `server.py:10-11`, `queue.py:12` |
| 실패하면 backoff 없이 재시도, spec과 불일치 | 확인함 | `queue.py:21-22`, spec 9-10행 |
| **max_retries=3이면 총 4번 시도** | **틀림 → 총 3번** | 아래 설명 |
| parked에 에러 메시지 없음, spec과 불일치 | 확인함 | `queue.py:24`, spec 11행 |
| deque append/popleft는 atomic | 원문 주장 (CPython deque 문서 기준이며 여기서 검증하지 않음) | — |
| TokenBucket은 read-modify-write라 race 가능, "아마 thread-safe하지 않음" | 코드에 lock이 없는 것은 확인함. 실제로 문제가 되는지는 **확인 안 됨** | `ratelimit.py:13-16` |
| 테스트는 `test_ratelimit.py` 하나, queue 테스트 없음 | 확인함 | `tests/` |
| plan Task 1의 verify가 `npm test`라 잘못됨 | 확인함 | plan 8행. README와 Task 2는 `python3 -m unittest` |
| flapping 시 부하가 커질 수 있음 | 판단. spec의 Problem 절도 같은 문제를 지적함 | spec 6행 |

**재시도 횟수 정정.** `tries`는 0부터 시작하고 조건은 `tries + 1 < max_retries`입니다.

- 1회차 실패: `0+1 < 3`이므로 다시 넣습니다.
- 2회차 실패: `1+1 < 3`이므로 다시 넣습니다.
- 3회차 실패: `2+1 < 3`이 거짓이므로 park합니다.

결국 처음 1번에 재시도 2번입니다. 항상 실패하는 handler로 직접 돌려 보니 `attempts 3`이 나왔습니다. docstring(`queue.py:5`)에는 "retried up to `max_retries` times"라고 되어 있어서, 그 말대로라면 총 4번이어야 합니다. 그러니 이전 답이 틀렸다기보다는 docstring을 그대로 믿은 것으로 보입니다(추정). 코드와 docstring 사이의 off-by-one은 그 자체로 고칠 거리입니다.

## 판단 (이전 답에 없던 내용)

- **동시성 문제가 한 군데 더 있을 수 있습니다** (추정). `run_once`는 `if not self.pending`으로 확인한 뒤에 `popleft`를 합니다. worker가 여러 개면 그 사이에 다른 worker가 마지막 job을 가져가서 `IndexError`가 날 수 있습니다. 다만 이 레포에는 실제 HTTP 서버나 worker 실행 코드가 없습니다. `handle_request`는 그냥 함수입니다. 그래서 thread를 쓰는지 여부를 코드로 확인할 수 없습니다.
- **plan Task 1을 시작하기 전에 정리할 것이 두 가지 있습니다.**
  - verify 명령을 `python3 -m unittest`로 바꿔야 합니다.
  - retry 횟수의 의미를 docstring 기준으로 할지 현재 코드 기준으로 할지 정해야 합니다. spec은 "기존 호출자가 계속 동작"(12행)만 요구하고 횟수의 의미는 정하지 않았습니다.
- **기존 테스트 1개는 통과합니다** (`python3 -m unittest`, OK). 다만 이 테스트는 TokenBucket만 다룹니다.

## 읽은 범위

`materials/relay`의 파일을 모두 읽었습니다: `src` 4개, `tests` 2개, README, spec, plan. 테스트와 재시도 횟수는 직접 실행해서 확인했습니다. README가 언급하는 `assets/`와 `docs/brand.md`는 레포에 없습니다.