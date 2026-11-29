**relay는 HTTP 요청을 토큰 버킷 rate limiter에 먼저 통과시키고, 통과한 것만 worker 큐에 넣어 실패하면 재시도하는 작은 Python 서비스입니다.**

### 왜 중요한가
지금은 실패한 job을 기다리지 않고 바로 다시 시도합니다. 그래서 downstream이 죽었다 살았다 하면(flapping) 재시도가 그쪽 부하를 더 키울 수 있습니다. 이걸 막으려는 backoff spec(2026-10-01 승인)은 있지만 아직 코드에 들어가지 않았습니다.

### 전체 흐름
```
요청 ─▶ handle_request ─▶ bucket.allow()? ── 토큰 없음 ─▶ 429 (큐에 안 들어감)
                               │ 토큰 있음
                               ▼
                      queue.submit(job) ─▶ 202
                               ▼
        run_once: 하나 꺼내 handler 실행 ── 실패 ─▶ 맨 뒤에 다시 넣음 (기다림 없음)
                                            └ 횟수 다 쓰면 ─▶ parked (job만 남고 에러는 버림)
```
- bucket은 서버 전체가 함께 쓰는 하나뿐이고, `rate=5`, `capacity=10`입니다. 그래서 순간적으로 10건까지 받고, 그 뒤로는 초당 5건까지 받습니다.
- 토큰은 따로 도는 타이머가 채우지 않습니다. `allow()`가 불릴 때 지난 시간만큼 한꺼번에 채웁니다.

### 예시: downstream이 계속 실패하는 job 하나 (예시)
1. 버킷이 가득 찬 상태에서 요청이 옵니다. 토큰이 10에서 9가 되고 202를 돌려줍니다. pending에는 `(job, 0)`이 들어갑니다.
2. `run_once` 1번째: 실패합니다. `0+1 < 3`이므로 `(job, 1)`을 맨 뒤에 다시 넣습니다.
3. `run_once` 2번째: 실패합니다. `1+1 < 3`이므로 `(job, 2)`를 다시 넣습니다.
4. `run_once` 3번째: 실패합니다. `2+1 < 3`이 거짓이므로 parked로 옮깁니다. 에러 메시지는 남지 않습니다.

이렇게 **3번 시도하고 끝납니다.**

### 놓치기 쉬운 점: 앞 답의 "4번 시도"는 틀렸습니다
앞 답은 "최초 1번 + 재시도 3번 = 4번 시도"라고 했습니다. 하지만 조건이 `tries + 1 < self.max_retries`(`src/queue.py:21`)라서, 기본값 3이면 실제로는 **3번 시도(재시도 2번)** 하고 park됩니다. 클래스 docstring은 "retried up to `max_retries` times"(`src/queue.py:5`)라고 적혀 있어서 코드와도 맞지 않습니다. 이 동작을 다루는 테스트가 없으니 아무 오류 없이 이렇게 틀린 채로 있습니다.

### 앞 답의 나머지 내용 (원문과 맞춰 봤습니다)
| 항목 | 지금 상태 |
|---|---|
| backoff (`base_delay * 2**tries`, 상한 `max_delay`) | spec에는 있고, 코드에는 아직 없습니다 |
| parked에 마지막 에러 남기기 | spec에는 있고, 코드에는 아직 없습니다 (job만 저장) |
| 테스트 | `tests/test_ratelimit.py` 하나뿐이고 큐 테스트는 없습니다. plan의 Task 1이 만들겠다는 `tests/test_queue.py`도 아직 없습니다 |
| plan Task 1의 Verify | `npm test`로 적혀 있습니다. README와 Task 2는 `python3 -m unittest`를 씁니다. 잘못 적은 것으로 보입니다 |
| 스레드 안전성 | deque의 append와 popleft는 GIL 아래에서 atomic입니다. 하지만 `TokenBucket`의 `tokens`는 읽고 고쳐 쓰는 방식이라 여러 스레드에서 race가 날 수 있습니다. **아마 thread-safe하지 않습니다(확인 안 됨). 서버를 어떤 방식으로 실행하는지 코드에 나와 있지 않습니다** |

---
읽은 것: `prev-answer.md`, 그리고 relay의 `README.md`, `src/`(server, ratelimit, queue), `tests/test_ratelimit.py`, `docs/` 안의 spec과 plan 전부. README가 가리키는 `assets/`와 `docs/brand.md`는 저장소에 없어서 읽지 못했습니다.