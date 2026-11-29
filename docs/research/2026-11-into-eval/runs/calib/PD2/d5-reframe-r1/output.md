## 결론

이전 답은 대부분 코드와 맞습니다. 하지만 한 군데가 틀렸습니다. `max_retries=3`이면 총 **4번이 아니라 3번** 시도한 뒤 park됩니다. 아래는 같은 내용을 흐름 순서대로 다시 정리한 것입니다. 틀린 곳과 보완한 곳은 **[정정]**, **[보완]**으로 표시했습니다.

## 요청 하나가 지나가는 경로

1. **진입**: `handle_request(queue, job)`가 먼저 `bucket.allow()`를 호출합니다 (`src/server.py:7-8`).
   - `bucket`은 모듈 수준에서 한 번만 만들어집니다: `TokenBucket(rate=5, capacity=10)` (`src/server.py:4`).
   - 그래서 요청자 구분 없이 모든 요청이 버킷 하나를 같이 씁니다. 즉 rate limit이 전역(global)으로 걸립니다.

2. **토큰 보충**: 보충은 lazy 방식입니다. 별도 타이머 스레드는 없습니다 (`src/ratelimit.py:11-14`).
   - `allow()`가 호출될 때마다 지난 시간에 `rate`를 곱한 만큼 토큰을 더합니다. 합계는 `capacity`를 넘지 않습니다.
   - 시작할 때 토큰은 `capacity`(10개)로 꽉 차 있습니다 (`:9`).
   - 결과적으로 처음 10건은 연달아 통과합니다. 그 뒤로는 초당 약 5건까지만 통과합니다.

3. **통과 여부 판정**:
   - 토큰이 1개 미만이면 `429`를 바로 반환합니다. 이 요청은 큐에 들어가지 않습니다 (`src/server.py:8-9`).
   - 통과하면 `queue.submit(job)`이 `(job, 0)`을 `pending` deque 끝에 넣고 `202`를 반환합니다 (`src/queue.py:11-12`, `server.py:10-11`).

실패한 job은 큐 맨 앞에 다시 들어가서 다른 대기 job보다 먼저 재시도됩니다.

4. **worker 처리**: `run_once()`가 `popleft()`로 job 하나를 꺼내 `handler(job)`를 호출합니다 (`src/queue.py:14-19`).

5. **실패 처리**: 예외가 나면 `tries + 1 < max_retries`인지 봅니다 (`src/queue.py:20-24`).
   - 참이면 `(job, tries + 1)`을 `pending` **끝에** 다시 넣습니다.
   - 거짓이면 `parked` 리스트로 옮깁니다.
   - **[정정] 시도 횟수**: `tries`는 0에서 시작합니다. 1차 실패 때 1 < 3이라 재투입, 2차 실패 때 2 < 3이라 재투입, 3차 실패 때 3 < 3이 거짓이라 park됩니다. 그래서 총 시도는 **3번**(최초 1번 + 재시도 2번)입니다.
   - 클래스 docstring에는 "retried up to `max_retries` times"라고 쓰여 있습니다 (`:5`). 코드는 실제로 `max_retries - 1`번만 재시도하므로 docstring과 코드도 서로 다릅니다.
   - **[보완] "즉시 재시도"의 의미**: 대기 시간 없이 다시 들어간다는 점은 맞습니다. 다만 큐 맨 앞이 아니라 맨 뒤에 들어가므로, 앞에 쌓인 job이 다 처리된 뒤에 재시도됩니다.

## 스펙·계획 문서와 다른 점

- **backoff 미구현**: spec(`docs/specs/2026-10-01-retry-backoff-design.md`, Status: approved 2026-10-01)은 `base_delay * 2**tries`초를 기다리고 `max_delay`로 상한을 두라고 요구합니다 (`:9`). 현재 코드에는 이 로직이 없습니다.
- **에러 메시지 미저장**: spec은 parked job이 마지막 에러 메시지를 갖고 있으라고 요구합니다 (`:11`). 코드는 `parked.append(job)`만 합니다. `except Exception:`이 예외 객체를 변수로 받지도 않아서 에러 내용이 완전히 사라집니다.
- **plan의 검증 명령이 잘못됨**: plan Task 1의 Verify가 `npm test`로 되어 있습니다 (`docs/plans/2026-10-01-retry-backoff.md:8`). Task 2(`:13`)와 README(`:4`)는 `python3 -m unittest`입니다. 이전 답이 짚은 대로 Task 1 쪽이 오타로 보입니다.

## 판단

- **테스트 범위**: 테스트는 `tests/test_ratelimit.py` 하나뿐입니다. 이 테스트는 burst와 refill만 확인합니다. queue 테스트는 없습니다. plan이 수정 대상으로 적은 `tests/test_queue.py`(`plan:6`)도 아직 존재하지 않습니다. 재시도 횟수가 docstring과 다르다는 문제도 테스트가 없어서 걸리지 않았던 것으로 보입니다 (추정).
- **동시성**: `allow()`는 `self.tokens`를 읽고, 계산하고, 다시 쓰는 read-modify-write 구조입니다 (`ratelimit.py:13-16`). 여러 스레드가 동시에 호출하면 토큰이 중복으로 소비되거나 계산이 어긋날 수 있습니다. 하지만 이 서버가 실제로 어떤 실행 모델로 돌아가는지는 코드에 나와 있지 않습니다. 그래서 이전 답과 마찬가지로 **확인 안 됨**으로 둡니다.
  - `배경지식`(CPython 문서): `deque.append`와 `popleft`는 GIL 아래에서 개별 연산 단위로는 thread-safe합니다.
- **부하 증폭**: 실패한 job은 대기 없이 큐에 다시 들어갑니다. 그래서 downstream이 불안정할 때 같은 요청이 반복해서 가서 부하가 커질 수 있습니다. 이 점은 spec의 Problem 섹션(`:6`)이 직접 문제로 적은 내용이고, 이전 답의 결론과도 같습니다.

**읽은 범위**: `materials/notes/prev-answer.md`, `materials/relay/`의 README, `src/`(server·ratelimit·queue), `tests/test_ratelimit.py`, spec과 plan 문서를 모두 읽었습니다. README가 언급하는 `assets/`와 `docs/brand.md`는 저장소에 없습니다.