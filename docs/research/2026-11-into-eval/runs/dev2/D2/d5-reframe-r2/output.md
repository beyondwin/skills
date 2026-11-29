## 결론

이전 답은 대부분 코드와 맞습니다. 다만 **재시도 횟수 하나가 틀렸습니다.** `max_retries=3`이면 총 4번이 아니라 **총 3번** 시도한 뒤 park됩니다. docstring은 4번 쪽으로 읽히는데, 코드는 그보다 한 번 적게 돕니다. 이 점과 아직 확인되지 않은 동시성 부분만 조심하면 됩니다.

## 요청 하나가 지나가는 순서

1. **요청 진입**: `handle_request(queue, job)`가 모듈 레벨 `bucket`의 `allow()`를 호출합니다 (`src/server.py:7-8`).
   - `bucket = TokenBucket(rate=5, capacity=10)`은 모듈 import 시점에 한 번만 만들어집니다 (`src/server.py:4`). 그래서 프로세스 안의 모든 요청이 bucket 하나를 같이 씁니다. 클라이언트별 제한이 아니라 전역 제한입니다.

2. **토큰 보충**: refill은 별도 타이머 없이 `allow()`가 호출될 때만 계산됩니다 (lazy refill).
   - 공식은 `tokens = min(capacity, tokens + (now - updated) * rate)`입니다 (`src/ratelimit.py:13`).
   - 토큰이 1 이상이면 1을 빼고 `True`를 반환합니다. 1 미만이면 `False`를 반환합니다 (`:15-18`).
   - 결과적으로 처음에 10건까지 연달아 통과(burst)하고, 그 뒤로는 초당 약 5건만 통과합니다. 이전 답의 "초당 5건 이상은 429"는 정확히 말하면 "초당 5건을 **넘는 몫**이 429"입니다.

3. **거절 또는 접수**: 토큰이 없으면 즉시 `429`를 반환하고, 큐에는 넣지 않습니다. 통과하면 `queue.submit(job)`이 `(job, 0)`을 `pending` deque 끝에 넣고 `202`를 반환합니다 (`src/server.py:9-11`, `src/queue.py:11-12`).

4. **워커 처리**: `run_once()`가 `popleft()`로 하나를 꺼내 `handler(job)`을 호출합니다 (`src/queue.py:14-19`).

5. **실패 처리**: 예외가 나면 다음 조건을 확인합니다 (`src/queue.py:20-24`).
   - `tries + 1 < max_retries`가 참이면 `(job, tries + 1)`을 deque **끝**에 다시 넣습니다.
   - 거짓이면 `parked` 리스트에 `job`만 넣습니다.
   - 대기 시간(backoff)은 없습니다. 다만 "즉시 재시도"라기보다 "지연 없이 줄 맨 뒤로 재투입"입니다. 큐에 그 job 하나만 있으면 다음 `run_once()`에서 바로 다시 실행됩니다.

   **❌ 수정: 시도 횟수.** `max_retries=3`으로 직접 따라가면 이렇습니다.

   | 시도 | `tries` | 실패 시 검사 | 결과 |
   |---|---|---|---|
   | 1회차 | 0 | `1 < 3` | 재투입 |
   | 2회차 | 1 | `2 < 3` | 재투입 |
   | 3회차 | 2 | `3 < 3` 거짓 | park |

   즉 최초 1번과 재시도 2번으로 **총 3번**입니다. 그런데 docstring은 "retried up to `max_retries` times"라고 적고 있습니다 (`src/queue.py:5`). 이대로라면 재시도 3번, 총 4번이어야 합니다. 이전 답은 docstring 쪽을 따른 것으로 보입니다. 코드와 docstring 중 어느 쪽이 의도인지는 소스만으로 알 수 없습니다.

## 판단: spec과의 차이, 남은 문제

**spec 대비 미구현 상태**

spec(`docs/specs/2026-10-01-retry-backoff-design.md`, Status: approved 2026-10-01)이 요구하는 것 중 코드에 없는 것은 다음과 같습니다.
- 실패한 job은 `base_delay * 2**tries`초를 기다린 뒤 재시도하고, 대기 시간은 `max_delay`로 상한을 둡니다 (`:9`). 현재 `queue.py`에는 이 계산도 `due_at` 같은 필드도 없습니다.
- parked job은 마지막 에러 메시지를 보관해야 합니다 (`:11`). 현재는 `except Exception:`으로 예외를 변수에 받지도 않습니다 (`src/queue.py:20`). 그래서 에러 메시지를 저장할 방법이 없습니다.

spec이 적어 둔 문제 상황도 같습니다. "Failed jobs are retried immediately, so a flapping downstream gets hammered" (`:6`). flapping은 downstream이 됐다 안 됐다를 반복하는 상태를 말합니다. 이전 답의 "부하 증폭 가능"은 spec의 이 문장과 일치합니다.

**테스트와 plan**
- 테스트는 `tests/test_ratelimit.py` 하나뿐입니다. 이 테스트는 burst 2건 통과, 3번째 거절, 1초 뒤 다시 통과만 확인합니다. 큐 테스트는 없습니다.
- plan의 Task 1은 `tests/test_queue.py`를 만들 파일로 적었지만, 그 파일은 아직 없습니다.
- Task 1의 Verify가 `npm test`로 적혀 있습니다 (`docs/plans/2026-10-01-retry-backoff.md:8`). README(`:4`)와 Task 2(`:13`)는 `python3 -m unittest`를 씁니다. 그래서 이전 답 말대로 Task 1 쪽이 오기로 보입니다.

**동시성 (확인 안 됨, 유지)**

동시성 관련 설명은 모두 추정입니다. 서버를 어떻게 띄우는지(스레드 수, 워커 구성)가 소스에 없기 때문입니다.
- `TokenBucket.allow()`는 `tokens`를 읽고 계산해서 다시 쓰는 구조(read-modify-write)이고, lock이 없습니다. 여러 스레드가 동시에 호출하면 race가 생길 수 있습니다. **(추정)**
- deque의 `append`/`popleft`가 GIL 아래에서 atomic하다는 것은 소스가 아니라 CPython 문서에 근거한 `배경지식`입니다.
- 이전 답이 짚지 않은 지점이 하나 있습니다. `run_once()`는 `if not self.pending`으로 확인한 뒤 `popleft()`를 합니다. 워커가 여러 개면 확인과 꺼내기 사이에 다른 워커가 마지막 job을 가져갈 수 있습니다. 그러면 빈 deque에서 `popleft()`를 해서 `IndexError`가 날 수 있습니다. **(추정)**

## 읽은 범위

`materials/notes/prev-answer.md`와 `materials/relay`의 파일 전부를 읽었습니다: `README.md`, `src/ratelimit.py`, `src/queue.py`, `src/server.py`, `tests/test_ratelimit.py`, spec, plan. `__init__.py` 두 개는 빈 파일입니다. README가 언급하는 `assets/`와 `docs/brand.md`는 저장소에 없습니다.