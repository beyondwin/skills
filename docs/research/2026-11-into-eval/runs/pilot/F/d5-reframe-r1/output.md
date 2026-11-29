이전 답변을 코드와 하나하나 대조해 봤습니다. 대부분 맞았지만 **재시도 횟수가 틀렸습니다.** 아래는 그걸 고쳐서 다시 정리한 내용입니다.

## relay 처리 흐름

### 1. 요청 처리 (`src/server.py`)
```
handle_request(queue, job)
  ├─ bucket.allow() == False  →  429 반환 (큐에 안 들어감)
  └─ True  →  queue.submit(job)  →  202 반환
```
- rate limiter는 모듈 전역에 하나만 있습니다(`TokenBucket(rate=5, capacity=10)`). 그래서 클라이언트별이 아니라 **모든 요청이 한도를 나눠 씁니다.**
- 처음에 10건까지 한꺼번에 통과하고, 그 뒤로는 **초당 5건**만 통과합니다. 나머지는 429입니다.

### 2. Rate limit (`src/ratelimit.py`)
- 토큰은 `allow()`가 호출될 때만 채워집니다. 마지막 호출 이후 지난 시간 × rate 만큼 더하고, capacity를 넘지 않게 자릅니다.
- 별도 타이머나 스레드는 없습니다.

### 3. 작업 큐 (`src/queue.py`)
- `submit`은 `(job, 0)`을 `pending` 맨 뒤에 넣습니다.
- `run_once`는 맨 앞에서 하나를 꺼내 handler를 실행합니다.
  - 성공하면 끝입니다.
  - 실패했고 `tries + 1 < max_retries`이면 **큐 맨 뒤에 다시 넣습니다.** 기다리는 시간(backoff)은 없습니다.
  - 그 외에는 `parked`로 옮깁니다. **job만 남고 에러는 버려집니다.**

> ⚠️ **정정:** 이전 답변은 "max_retries=3이면 총 4번 시도"라고 했지만, 실제로는 **총 3번(최초 1번 + 재시도 2번)**입니다. 직접 돌려보니 `attempts 3`이 나왔습니다. docstring에는 "최대 `max_retries`번 재시도"라고 되어 있어서 **코드가 docstring보다 재시도를 한 번 덜 합니다.**

## spec (2026-10-01 retry backoff)과 비교

| spec 요구사항 | 현재 상태 |
|---|---|
| 실패 후 `base_delay * 2**tries`만큼 대기 (`max_delay`로 상한) | ❌ 없음, 바로 다시 큐에 들어감 |
| `run_once()`는 멈추지 않고, 아직 실행할 때가 안 된 job은 큐에 남겨둠 | ❌ 실행 예정 시간 개념 없음 |
| parked job에 마지막 에러 메시지 보관 | ❌ job만 저장 |
| 기존 `JobQueue(handler, max_retries)` 호출이 계속 동작 | ✅ (아직 바뀐 게 없음) |

이 상태라서 downstream이 불안정하면 실패한 job이 계속 바로 재시도되고, **부하가 더 커질 수 있습니다.** spec이 해결하려는 문제가 바로 이것입니다.

## 동시성 (실행 모델이 정해지지 않아 추정)
- 코드에 서버 루프도 worker 루프도 없어서, 실제로 몇 개 스레드에서 돌아가는지 알 수 없습니다.
- 멀티스레드라면:
  - `TokenBucket.allow()`는 토큰을 읽고, 계산하고, 다시 쓰는 사이에 끊기지 않게 하는 처리가 없습니다. 그래서 동시에 들어온 요청이 한도보다 더 통과할 수 있습니다.
  - `run_once()`는 큐가 비었는지 확인한 뒤에 꺼냅니다. worker가 여럿이면 그 사이에 다른 worker가 먼저 꺼내서 `IndexError`가 날 수 있습니다.
  - deque에 넣고 꺼내는 동작 하나하나는 GIL 덕분에 안전합니다.

## 테스트와 문서
- `python3 -m unittest`는 통과합니다(1개). 테스트는 `test_ratelimit.py` 하나뿐이고 **큐 테스트는 없습니다.**
- plan의 Task 1 확인 명령이 `npm test`로 되어 있습니다. Python 프로젝트이니 `python3 -m unittest`가 맞습니다.
- README가 말하는 `assets/`와 `docs/brand.md`는 저장소에 없습니다.

이 내용을 `prev-answer.md`에 덮어쓸지 말씀해 주세요.