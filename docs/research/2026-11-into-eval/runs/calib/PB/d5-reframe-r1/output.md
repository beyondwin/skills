**relay는 HTTP 요청을 rate limiter에 통과시킨 뒤 큐에 넣고, 워커가 하나씩 꺼내 처리하는 작은 job 중계기입니다.** 앞 답의 내용은 대부분 코드와 맞습니다. 다만 "총 4번 시도"는 틀렸고, 실제로는 3번입니다(아래 Insight).

### 왜 중요한가
실패한 job이 기다림 없이 다시 시도됩니다. 그래서 downstream이 죽었다 살았다 하면 relay가 그쪽에 부하를 더 얹습니다. 스펙(2026-10-01)이 backoff를 요구하는 이유가 이것이고, 아직 구현되지 않았습니다.

### 전체 흐름
```
요청 ──▶ handle_request ──토큰 있나?──▶ TokenBucket.allow()
            │  없음 → 429 (큐에 안 들어감)
            │  있음 → 202, (job, 0)을 pending 끝에 추가
            ▼
워커 run_once() ── pending 앞에서 하나 꺼내 handler(job)
            │  성공 → 끝
            │  실패 → tries+1 < max_retries 면 pending 뒤로 다시, 아니면 parked로
```
- 버킷(`rate=5, capacity=10`)은 모듈에 하나뿐이라 모든 요청이 같이 씁니다. 처음 10건은 한꺼번에 받고, 그 뒤로는 초당 5건을 넘는 요청이 429를 받습니다.
- 토큰은 타이머로 채우지 않습니다. `allow()`가 불릴 때마다 지난 시간 × 5만큼 채우고, 10을 넘지 않게 자릅니다.

### 예시: 계속 실패하는 job 하나 (예시)
| 단계 | pending | parked |
|---|---|---|
| 요청 통과, 202 | `(A, 0)` | |
| 1번째 시도 실패: 0+1 < 3 | `(A, 1)` | |
| 2번째 시도 실패: 1+1 < 3 | `(A, 2)` | |
| 3번째 시도 실패: 2+1 < 3 아님 | | `A` |

실패한 job은 큐 맨 앞에 다시 들어가서 다른 대기 job보다 먼저 재시도됩니다.

A는 3번 시도된 뒤 park됩니다. parked에는 `A`만 남고 에러 메시지는 남지 않습니다. 스펙은 마지막 에러를 남기라고 합니다.

### Insight: 시도 횟수가 문서와 다름
`max_retries=3`이면 시도는 **3번**입니다(첫 시도 1번 + 재시도 2번). docstring에는 "retried up to `max_retries` times"라고 되어 있어서 4번으로 읽히는데, 코드(`src/queue.py:21`)의 `tries + 1 < self.max_retries` 조건은 재시도를 2번에서 멈춥니다. 앞 답은 docstring을 따라 계산해서 틀렸습니다. 오류가 나지 않으니 눈치채기 어렵습니다. backoff를 구현하기 전에 docstring과 코드 중 어느 쪽이 맞는지부터 정해야 합니다.

### 앞 답에서 그대로 가져온 나머지
- **동시성:** `TokenBucket`의 `tokens`는 읽고 계산하고 쓰는 세 단계로 바뀌기 때문에, 여러 스레드가 동시에 부르면 race가 생길 수 있습니다. 아마 thread-safe하지 않을 것입니다. **확인 안 됨:** 서버가 실제로 어떤 실행 모델로 도는지는 코드에 없습니다.
- **테스트:** `tests/test_ratelimit.py` 하나뿐이고 큐 테스트는 없습니다. plan에 적힌 `tests/test_queue.py`도 아직 없습니다.
- **plan 오타:** plan의 Task 1 검증 명령이 `npm test`인데, Python 프로젝트라서 `python3 -m unittest`여야 합니다(README, Task 2와 같은 명령).

---
읽은 것: `prev-answer.md`, 그리고 `materials/relay`의 파일 전부(`src` 3개, 테스트, README, spec, plan). 앞 답의 이름과 숫자는 이 코드와 대조했습니다. 서버 실행 방식은 자료에 없어서 확인하지 못했습니다.