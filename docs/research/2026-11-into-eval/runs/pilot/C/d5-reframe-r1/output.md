**한 줄 요약:** relay는 요청을 토큰 버킷으로 거른 뒤 작업 큐에 넣고, 워커가 큐에서 하나씩 꺼내 실행합니다. 실패한 작업은 기다리지 않고 바로 큐 뒤에 다시 들어갑니다.

> 앞 답에서 고친 것: 앞 답은 "총 4번 시도"라고 했지만, 코드대로 따라가 보면 **3번**입니다. 아래 Insight에 설명이 있습니다.

### 왜 중요한가
실패한 작업이 기다림 없이 바로 다시 시도됩니다. 그래서 downstream이 켜졌다 꺼졌다 할 때 같은 작업이 연달아 다시 요청을 보냅니다. spec(2026-10-01 승인)도 이 점을 문제로 적고 backoff를 요구합니다(`docs/specs/...design.md:6,9`). 하지만 코드에는 아직 없습니다.

### 전체 흐름
```
클라이언트 ─요청─▶ handle_request ─allow()?─▶ TokenBucket (하나를 모두가 같이 씀)
                     ├ 토큰 없음 → 429 (큐에 안 들어감)
                     └ 토큰 있음 → submit(job) → 202
                                      ▼
            JobQueue.pending ─popleft─▶ run_once ─job─▶ handler
                 ▲      실패했고 횟수 남음: 바로 뒤에 다시 넣음    │
                 └─────────────────────────────────────────────┘
                        실패했고 마지막: parked로 옮김
```

### 예시 (예시): handler가 계속 실패하는 작업 A
| 순서 | 일어나는 일 | 큐 상태 |
|---|---|---|
| 1 | `handle_request(A)`: 토큰이 있어서 `submit`, 202 반환 | pending: `(A, 0)` |
| 2 | `run_once`: 실패. `0+1 < 3`이라 다시 넣음 | pending: `(A, 1)` |
| 3 | `run_once`: 실패. `1+1 < 3`이라 다시 넣음 | pending: `(A, 2)` |
| 4 | `run_once`: 실패. `2+1 < 3`이 거짓이라 park | parked: `[A]`, 에러 내용은 남지 않음 |

시도는 모두 3번이고, 시도 사이에 기다리는 시간은 0입니다.

### Insight: 시도는 4번이 아니라 3번
- `tries`는 0부터 셉니다. 조건이 `tries + 1 < self.max_retries`이므로(`src/queue.py:21`), `max_retries=3`이면 시도 3번, 재시도 2번입니다.
- docstring은 "retried up to `max_retries` times"라고 씁니다(`src/queue.py:5`). 그래서 docstring과 코드도 서로 맞지 않습니다.

---

<details><summary><b>자세히</b></summary>

### 한 단계 속: `TokenBucket.allow()` (`src/ratelimit.py:11-18`)
1. `now = self.clock()`
2. `self.tokens = min(capacity, tokens + (now - updated) * rate)`: 호출할 때마다 지난 시간만큼 토큰을 채웁니다. 따로 도는 타이머 스레드는 없습니다.
3. `self.updated = now`
4. `tokens >= 1`이면 토큰을 1 빼고 `True`, 아니면 `False`를 돌려줍니다.

`bucket`은 모듈에 하나만 있습니다(`TokenBucket(rate=5, capacity=10)`, `src/server.py:4`). 그래서 모든 요청이 같은 한도를 나눠 씁니다.

### 상황에 따라
| 이럴 때 | 이렇게 됨 | 근거 |
|---|---|---|
| 토큰이 1개 이상 | 202를 주고 pending에 `(job, 0)`을 넣음 | `server.py:10-11`, `queue.py:12` |
| 토큰이 1개 미만 | 429를 주고 큐에는 넣지 않음 | `server.py:8-9` |
| 요청이 한꺼번에 몰림 | 처음 10건은 통과하고, 그 뒤로는 초당 약 5건만 통과 | `server.py:4` |
| handler 성공 | 끝남. 큐에 아무것도 남지 않음 | `queue.py:19` |
| 실패했고 `tries+1 < max_retries` | 바로 pending 뒤에 `(job, tries+1)`로 다시 넣음 | `queue.py:21-22` |
| 그 밖의 실패 | parked에 job만 넣고 에러는 버림 | `queue.py:24` |
| pending이 빔 | `run_once`가 `False`를 돌려줌 | `queue.py:15-16` |
| 여러 스레드가 동시에 `allow()`를 부름 | `tokens`를 읽고 고치고 쓰는 사이에 다른 스레드가 끼어들 수 있음. 아마 thread-safe하지 않음 (**확인 안 됨**: 서버를 어떤 방식으로 돌리는지 코드에 없음). "deque의 append/popleft는 GIL 아래에서 atomic"이라는 말은 앞 답의 주장이고, 원문에 있는 내용은 아님 | `ratelimit.py:13-16` |

### Insight 더
1. **spec과 다르게 동작해도 오류가 나지 않습니다.** backoff가 없고(spec:9와 `queue.py:22`를 비교), parked에 에러 메시지도 남지 않습니다(spec:11과 `queue.py:24`를 비교). 테스트는 `tests/test_ratelimit.py` 하나뿐이고 큐 테스트가 없어서, 지금은 아무것도 이 차이를 잡지 못합니다. plan의 Task 1이 만들기로 한 `tests/test_queue.py`도 아직 없습니다.
2. **plan의 검증 명령이 잘못되어 있습니다.** Task 1의 Verify가 `npm test`입니다(`docs/plans/...backoff.md:8`). 이 프로젝트는 Python이고 README도 `python3 -m unittest`를 씁니다(`README.md:4`). Task 2도 `python3 -m unittest`를 씁니다(plan:13). 그래서 Task 1은 적힌 대로 따라 하면 검증이 되지 않습니다.

</details>

---

**읽은 것:** `prev-answer.md`, relay의 `src/` 파일 3개, `tests/test_ratelimit.py`, README, spec, plan. 이름과 숫자는 모두 원문과 맞춰 봤습니다. **못 읽은 것:** README가 가리키는 `assets/`와 `docs/brand.md`는 저장소에 없습니다.