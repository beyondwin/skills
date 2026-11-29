## 결론

이전 답변의 주장을 코드와 하나씩 대조했습니다. 대부분 맞지만 **재시도 횟수는 틀렸습니다.** `max_retries=3`이면 총 4번이 아니라 **3번 시도한 뒤 park**됩니다. 이전 답변은 docstring을 따른 것으로 보이고, 실제 코드는 docstring과 다르게 동작합니다.

## 동작 흐름

```mermaid
flowchart LR
    C[호출자] -->|job| H["handle_request()<br/>server.py:7"]
    H -->|"allow() 호출"| B["bucket (전역)<br/>rate=5, capacity=10"]
    B -->|False| R429[429 반환<br/>큐에 안 들어감]
    B -->|True| S["queue.submit(job)"]
    S -->|"(job, 0) append"| P[(pending deque)]
    H -.->|202 반환| C
    W["run_once()<br/>queue.py:14"] -->|popleft| P
    W -->|job| HD[handler]
    HD -->|성공| D[끝]
    HD -->|"예외 & tries+1 < max_retries"| P2["(job, tries+1)를<br/>pending 맨 뒤에 append"]
    HD -->|"예외 & 그 외"| PK[(parked list<br/>job만 저장)]
```

**요청이 들어올 때**
1. `handle_request(queue, job)`가 모듈 전역 `bucket.allow()`를 호출합니다. bucket은 하나이고 모든 요청이 같이 씁니다. 클라이언트별로 나뉘지 않습니다.
2. `allow()`는 호출되는 순간에 `경과 시간 × rate`만큼 토큰을 채우고, `capacity`를 넘지 않게 자릅니다. 별도 timer thread는 없습니다(lazy refill).
3. 토큰이 1 이상이면 1개를 빼고 통과합니다. 그러면 `(job, 0)`이 `pending`에 들어가고 202를 반환합니다.
4. 토큰이 부족하면 바로 429를 반환하고, job은 큐에 들어가지 않습니다.

**worker가 처리할 때**
1. `run_once()`는 `pending`에서 맨 앞 job 하나를 꺼내 `handler(job)`을 호출합니다.
2. 예외가 나면 `tries + 1 < max_retries`인지 봅니다. 참이면 `(job, tries+1)`을 큐 **맨 뒤**에 넣고, 대기 시간은 없습니다. 거짓이면 `parked`로 보냅니다.
3. 예외 내용은 저장하지 않고 로그도 남기지 않습니다(`except Exception:`).

## 이전 답변 주장별 검증

| 이전 답변의 주장 | 판정 | 근거 |
| --- | --- | --- |
| 경로가 `handle_request` → `TokenBucket.allow()` → `JobQueue.submit()` | ✅ 확인함 | `server.py:7-11` |
| bucket이 module-level singleton, rate=5, capacity=10 | ✅ 확인함 | `server.py:4` |
| lazy refill, `min(capacity)`, timer 없음 | ✅ 확인함 | `ratelimit.py:12-14` |
| 토큰 부족이면 429, 큐에 안 들어감 | ✅ 확인함 | `server.py:8-9` |
| 통과하면 202, `(job, 0)` append | ✅ 확인함 | `server.py:10-11`, `queue.py:12` |
| 실패하면 뒤에 다시 append, backoff 없음 | ✅ 확인함. 정확히는 "즉시"가 아니라 "대기 없이 큐 맨 뒤로"입니다. 큐가 비어 있으면 다음 `run_once()`에서 바로 다시 실행됩니다 | `queue.py:21-22` |
| spec이 backoff를 요구하는데 미구현 | ✅ 확인함. spec은 `Status: approved 2026-10-01` | spec `:3`, `:9-10` |
| **max_retries=3이면 총 4번 시도(최초 1 + 재시도 3)** | ❌ **정정합니다. 총 3번 시도(최초 1 + 재시도 2)입니다** | 아래 설명 |
| parked에 job만 남고 에러는 저장 안 됨, spec과 불일치 | ✅ 확인함 | `queue.py:24`, spec `:11` |
| deque append/popleft는 atomic | ✅ CPython 기준 맞음. 다만 이건 코드가 아니라 deque의 성질입니다 | — |
| TokenBucket의 tokens 갱신은 race 가능, 아마 thread-safe하지 않음 (확인 안 됨) | ⚠️ 추정을 유지합니다. 락이 없는 read-modify-write인 것은 확인했습니다(`ratelimit.py:13-16`). 하지만 repo에 실제 서버 실행 코드가 없어서, 멀티스레드로 도는지는 알 수 없습니다 | `server.py` 전체 |
| 테스트는 `test_ratelimit.py` 하나, queue 테스트 없음 | ✅ 확인함 | `tests/` |
| plan Task 1의 verify가 `npm test`인데 잘못된 듯 | ✅ 확인함. README와 Task 2는 `python3 -m unittest`를 씁니다 | plan `:8`, `:13`, README `:4` |
| burst 10 이후 초당 5건을 넘으면 429 | ✅ 대체로 맞습니다. 시작할 때 토큰 10개로 시작하고(`ratelimit.py:9`), 소진한 뒤에는 초당 5개씩 채워집니다 | — |

**재시도 횟수 정정 상세** (`queue.py:21`, `max_retries=3`)

| 시도 | 꺼낼 때 `tries` | 실패 시 조건 `tries+1 < 3` | 결과 |
| --- | --- | --- | --- |
| 1 | 0 | 1 < 3 참 | 재큐 (tries=1) |
| 2 | 1 | 2 < 3 참 | 재큐 (tries=2) |
| 3 | 2 | 3 < 3 거짓 | **parked** |

docstring(`queue.py:5`)은 "retried up to `max_retries` times"라고 하는데, 그러면 4번 시도가 맞아야 합니다. 실제 코드에서 `max_retries`는 "총 시도 횟수"처럼 동작합니다. `max_retries=1`이나 `0`이면 재시도 없이 한 번 실패하고 바로 park됩니다. 문서와 코드 중 어느 쪽이 의도인지는 코드만으로 판단할 수 없습니다.

## 판단

- **부하 증폭 위험 (확인함 + 추정).** 실패한 job이 대기 없이 다시 큐에 들어갑니다. 그래서 downstream이 흔들릴 때 같은 job이 연속으로 들어갈 수 있습니다. 이전 답변의 결론과 같고, spec이 풀려는 문제도 이것입니다(spec `:6`). 다만 증폭 폭은 이전 답변이 가정한 4회가 아니라 job당 최대 3회입니다.
- **backoff를 구현할 때 주의할 점 (추정).** spec 공식은 `base_delay * 2**tries`입니다(spec `:9`). 위의 `tries` 의미(0부터 시작, `max_retries`는 사실상 총 시도 수)를 먼저 정해야 대기 시간 계산이 어긋나지 않습니다. 같은 spec에 "기존 `JobQueue(handler, max_retries)` 호출자가 그대로 동작해야 한다"는 요구도 있습니다(spec `:12`). 그래서 off-by-one을 고치면 그게 곧 동작 변경이 됩니다.
- **동시성 (추정, 이전 답변에 추가).** `run_once()`의 `if not self.pending` 검사와 `popleft()` 사이(`queue.py:15-17`)도 원자적이지 않습니다. worker 여러 개가 동시에 돌면 빈 deque에서 `popleft()`가 `IndexError`를 낼 수 있습니다. 실행 모델을 모르니 이것도 가능성으로만 봐 주세요.
- **테스트 공백 (확인함).** `test_ratelimit.py`는 burst 소진과 1초 뒤 refill만 검증합니다. capacity 상한과 소수 토큰은 검증하지 않습니다. queue 쪽은 테스트가 전혀 없어서 위의 off-by-one이 잡히지 않았습니다. plan Task 1이 `tests/test_queue.py`를 만들 예정이지만 아직 파일은 없습니다.

## 읽은 범위

`prev-answer.md`와 `materials/relay`의 파일 전부(src 3개, tests, spec, plan, README)를 읽었습니다. README가 언급하는 `assets/`와 `docs/brand.md`는 repo에 없습니다. 코드는 실행하지 않았고, 표의 시도 횟수는 코드를 손으로 따라가서 계산한 값입니다.