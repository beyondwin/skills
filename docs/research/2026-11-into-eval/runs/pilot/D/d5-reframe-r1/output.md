## 결론

relay는 요청을 **전역 rate limiter 하나**에 통과시킨 뒤 **메모리 FIFO 큐**에 넣습니다. 실패한 job은 기다리지 않고 큐 뒤에 다시 들어가고, 몇 번 실패하면 `parked`로 빠집니다. 이전 답의 내용은 대부분 코드와 맞습니다. 다만 **시도 횟수 하나가 틀렸습니다.** 기본값에서 job은 4번이 아니라 3번 시도된 뒤 park됩니다. 직접 실행해서 확인했습니다.

## 동작 흐름

```mermaid
flowchart LR
    C[클라이언트] -->|job| H["handle_request()"]
    H -->|"allow() 호출"| B["TokenBucket<br/>rate=5, capacity=10<br/>(모듈 전역 1개)"]
    B -->|False| R429[429 반환<br/>큐에 안 들어감]
    B -->|True| S["queue.submit(job)"]
    S -->|"(job, 0) append"| P[(pending deque)]
    S -->|202 반환| C
    P -->|"popleft()"| W["run_once()"]
    W -->|"job"| HD["handler(job)"]
    HD -->|예외, tries+1 < max_retries| P2["(job, tries+1)를<br/>pending 뒤에 append"]
    P2 --> P
    HD -->|예외, 한도 도달| PK["parked.append(job)<br/>에러는 버려짐"]
```

**요청 수신**
1. `handle_request(queue, job)`가 모듈 전역 `bucket.allow()`를 호출합니다.
2. 토큰이 없으면 바로 `429`를 반환합니다. 이때 job은 큐에 들어가지 않습니다.
3. 토큰이 있으면 `queue.submit(job)`이 `(job, 0)`을 `pending`에 append하고, 함수는 `202`를 반환합니다.

**토큰 보충**
4. `allow()`는 부를 때마다 직전 호출 이후 흐른 시간에 `rate`를 곱한 만큼 토큰을 채웁니다. 상한은 `capacity`입니다. 이렇게 호출 시점에 계산하는 방식을 lazy refill이라고 하고, 그래서 별도의 timer thread가 없습니다.
5. 토큰이 1 이상이면 1을 빼고 `True`를 반환합니다.

**worker 처리**
6. `run_once()`는 `pending.popleft()`로 job 하나를 꺼내 `handler(job)`을 호출합니다.
7. 예외가 나고 `tries + 1 < max_retries`이면 `(job, tries+1)`을 큐 **뒤에** 다시 넣습니다. 지연(backoff)은 없습니다. 큐가 비어 있으면 바로 다음 `run_once()`에서 다시 시도됩니다.
8. 한도에 도달하면 `parked`에 job만 넣습니다. 예외 객체나 메시지는 저장하지 않습니다.

## 근거: 이전 답의 주장별 확인 결과

| 이전 답의 주장 | 판정 | 위치 |
| --- | --- | --- |
| `handle_request` → `allow()` → `submit()` 경로 | 확인함 | `src/server.py:7-11` |
| 전역 singleton bucket, rate=5, capacity=10 | 확인함. 클라이언트별 키 없이 모든 요청이 bucket 하나를 공유함 | `src/server.py:4` |
| lazy refill, timer 없음 | 확인함 | `src/ratelimit.py:12-14` |
| 토큰 부족 시 429, 큐에 안 들어감 | 확인함 | `src/server.py:8-9` |
| 통과 시 `(job, 0)` append 후 202 | 확인함 | `src/queue.py:12`, `src/server.py:10-11` |
| 실패 시 backoff 없이 재투입, spec은 backoff 요구 | 확인함. spec은 `base_delay * 2**tries` 대기와 `max_delay` 상한을 요구함 | `src/queue.py:21-22`, `docs/specs/...design.md:9` |
| **max_retries=3이면 총 4번 시도** | **틀림 → 총 3번** (최초 1번 + 재시도 2번) | 아래 설명 |
| parked에 에러 메시지 없음, spec과 불일치 | 확인함 | `src/queue.py:24`, spec `:11` |
| 테스트는 `test_ratelimit.py` 하나, queue 테스트 없음 | 확인함. plan Task 1이 만들 예정인 `tests/test_queue.py`도 아직 없음 | `tests/`, plan `:6` |
| plan Task 1의 verify 명령 `npm test`가 잘못된 듯 | 확인함. 실행 명령은 README와 plan Task 2 모두 `python3 -m unittest`임 | plan `:8`, `:13`, `README.md:4` |

**시도 횟수 정정 (확인함)**
- `tries`가 0, 1, 2로 올라가는 동안 차례로 3번 실패합니다. 세 번째 실패에서 `2+1 < 3`이 거짓이 되어 park됩니다.
- 항상 실패하는 handler로 돌려 보니 `attempts 3 parked ['a']`가 나왔습니다.
- 헷갈린 이유는 docstring으로 보입니다(추정). `queue.py:5`는 "retried up to `max_retries` times"라고 적고 있어서 4번 시도로 읽힙니다. 코드는 `max_retries`를 **총 시도 횟수**로 씁니다. docstring과 코드 중 하나는 고쳐야 합니다.

## 판단

- **동시성 (판단, 확인 안 됨)**: `allow()`는 `tokens`를 읽고 계산해서 다시 쓰기 때문에, 여러 스레드가 동시에 부르면 race가 생길 수 있습니다. `run_once()`도 위험합니다. `if not self.pending` 검사와 `popleft()`가 분리되어 있어서, worker가 여럿이면 둘 사이에 다른 worker가 큐를 비워 `IndexError`가 날 수 있습니다. repo에는 실제 서버나 worker의 실행 모델이 없습니다. 그래서 이것이 실제 문제인지는 알 수 없습니다. 이전 답의 "확인 안 됨" 표시는 그대로 유지합니다. 참고로 deque의 append/popleft 하나하나는 CPython에서 thread-safe합니다.
- **부하 증폭 (판단)**: rate limiter는 **들어오는 요청**만 제한합니다. 재시도는 bucket을 거치지 않습니다. 그래서 downstream이 flapping하면, 즉 죽었다 살았다를 반복하면, 들어오는 5건/초에 재시도가 더해져 downstream에는 최대 약 3배(15건/초)까지 갈 수 있습니다. 이전 답의 "부하 증폭" 결론은 맞고, 배수는 4배가 아니라 3배입니다.
- **전역 bucket (판단)**: 클라이언트 구분이 없어서, 한 클라이언트가 burst 10개와 초당 5개를 다 쓰면 다른 클라이언트는 모두 429를 받습니다.
- **처리량**: 처음 burst 10건이 소진된 뒤에는 초당 약 5건만 통과하고, 그 이상은 429를 받습니다. 이전 답과 같습니다.

## 읽은 범위

`materials/notes/prev-answer.md`와 `materials/relay`의 모든 파일을 읽었습니다(src 3개, tests, spec, plan, README). `python3 -m unittest`는 통과했고(1개 테스트), 재시도 횟수는 직접 실행해서 확인했습니다. README가 언급하는 `assets/`와 `docs/brand.md`는 repo에 없습니다.