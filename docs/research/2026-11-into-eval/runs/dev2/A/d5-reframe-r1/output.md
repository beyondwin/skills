이전 답변을 코드와 대조해서 다시 정리했습니다. 맞는 내용이 대부분이지만, **틀린 곳이 하나 있습니다.** `max_retries=3`이면 총 4번 시도한다고 했는데, 실제로 돌려 보니 **3번 시도한 뒤 park됩니다.**

---

## 1. 요청 처리 흐름

```
handle_request → bucket.allow() → queue.submit()
```

- 토큰이 없으면 **429**를 바로 반환하고, 큐에는 넣지 않습니다.
- 통과하면 `(job, 0)`을 `pending`에 넣고 **202**를 반환합니다.

## 2. Rate limit (`src/ratelimit.py`, `src/server.py:4`)

- `TokenBucket(rate=5, capacity=10)` 하나를 모듈 전역에 만들어 둡니다. 그래서 클라이언트나 큐마다 따로가 아니라 **전체에 하나**로 적용됩니다.
- 토큰은 `allow()`가 호출될 때 `경과시간 × rate`만큼 채워지고, `capacity`를 넘지 않습니다. 별도 타이머는 없습니다.
- 결과적으로 처음에 10건까지 한꺼번에 받을 수 있고, 그 뒤로는 **초당 5건**까지만 받습니다. 넘는 요청은 429입니다.

## 3. 워커와 재시도 (`src/queue.py`)

- `run_once()`는 job을 하나 꺼내 handler를 호출합니다.
- 실패했을 때 `tries + 1 < max_retries`면 큐 맨 뒤에 다시 넣고, 아니면 `parked`로 옮깁니다.
- 재시도할 때 지연(backoff)이 전혀 없습니다. 큐에 다른 job이 없으면 바로 다시 실행됩니다.
- **시도 횟수 (이전 답변 정정):** 기본값 `max_retries=3`이면 최초 1번 + 재시도 2번 = **총 3번**입니다. 직접 돌려서 확인했습니다.
  - docstring에는 "retried up to `max_retries` times"라고 되어 있어서 코드와 하나 차이가 납니다. 코드와 문서 중 어느 쪽이 맞는지 정해야 합니다.

## 4. Spec(2026-10-01)과 다른 점

| Spec 요구사항 | 현재 상태 |
|---|---|
| `base_delay * 2**tries` backoff, `max_delay` 상한 | ❌ 구현 안 됨 (지연 없이 재시도) |
| 아직 실행할 때가 안 된 job은 큐에 남기고 `run_once()`는 block하지 않음 | ❌ 실행 예정 시각 개념이 없음 |
| park된 job에 마지막 에러 메시지 보관 | ❌ `parked`에 job만 저장됨 |
| 기존 `JobQueue(handler, max_retries)` 호출이 그대로 동작 | 아직 바뀐 게 없으니 현재는 문제없음 |

## 5. 문서와 테스트

- plan Task 1의 확인 명령이 `npm test`로 되어 있는데, Python 프로젝트라 `python3 -m unittest`가 맞습니다. Task 2와 README는 이미 이렇게 되어 있습니다.
- 테스트는 `test_ratelimit.py` 하나뿐이고 통과합니다. plan에 나오는 `tests/test_queue.py`는 아직 없습니다.

## 6. 동시성 (확인 못 한 부분)

- `TokenBucket.allow()`는 lock 없이 `tokens` 값을 읽고 고쳐서 다시 씁니다. 여러 스레드가 동시에 부르면 race가 생길 수 있습니다.
- `run_once()`도 `if not self.pending`으로 확인한 뒤 `popleft()`를 하기 때문에, 워커가 여러 개면 그 사이에 큐가 비어 `IndexError`가 날 수 있습니다.
- 다만 `server.py`에는 함수만 있고 실제 서버를 어떻게 띄우는지는 코드에 없습니다. 그래서 실제로 문제가 되는지는 알 수 없습니다.

## 결론

현재 구조에서는 처음 10건 이후 초당 5건을 넘으면 429가 납니다. 실패한 job은 지연 없이 다시 시도하기 때문에 downstream이 불안정할 때 부하가 더 커질 수 있습니다. spec이 고치려는 문제가 바로 이것인데, 아직 구현되지 않았습니다.