**PEP 852는 CPython C API에 `PyAsync`라는 함수 묶음을 넣자고 제안한 문서입니다.** C 코드로 `async def` 함수를 만들 수 있게 하려는 것이고, 상태는 Draft, 목표 버전은 Python 3.16입니다.

**왜 이렇게 설계했나:** C에는 `await` 문법이 없습니다. 그래서 `async def` 함수 하나를 "await할 대상 + 끝나면 부를 C 콜백" 단위로 잘라 큐에 넣고, 그 큐를 코루틴 프로토콜로 감싸 이벤트 루프에 넘깁니다. 상태 머신은 `PyAsync`가 대신 돌립니다. 그 밖의 선택은 대부분 두 가지 기준에서 나왔습니다. 하나는 "C 사용자에게 제너레이터 내부를 배우게 하지 않는다", 다른 하나는 "PyO3 같은 바인딩과 FFI(다른 언어에서 C 함수를 부르는 통로)에서도 쓰기 쉽게 한다"입니다.

---

### 문제

C 확장에서 코루틴을 만들려면 지금은 코루틴 타입을 처음부터 손으로 짜야 합니다. mypyc는 이 때문에 async 기능을 다 지원하지 못하고 있습니다. PyO3는 직접 만든 코루틴 타입에 `async with` 지원이 빠져 있고, pybind11 요청자는 awaitable 클래스를 C++로 손수 썼습니다.

예로 `return (await get_number()) * factor`를 C로 옮긴다고 해 봅시다(문서의 예). 지금 방법은 셋뿐입니다.
1. 이 부분만 Python으로 쓴다. 성능 때문에 C로 갔다면 뒷걸음입니다.
2. `send`/`throw`/`close`를 갖춘 상태 머신 타입을 직접 구현한다.
3. 바인딩 생성기에 기댄다.

### 정한 뒤의 흐름

```
C 함수 ─PyAsync_New()→ asyncobj ─SetValue(factor), AddAwait(get_number(), multiply_result, NULL)→ 큐
asyncobj 반환 ─→ 이벤트 루프가 await ─→ 큐를 순서대로 실행 (중단되면 같이 suspend)
get_number() 결과 ─→ multiply_result(asyncobj, 값) ─GetValue→factor, SetResult(값*factor)→ StopIteration(결과)
```

`factor`는 객체에 딸린 슬롯 하나(`SetValue`/`GetValue`)에 넣어 두므로, 실행이 멈춰 있는 동안에도 살아 있습니다.

### 고른 안 (왜)

| 고른 것 | 이유 |
|---|---|
| await마다 콜백 하나씩 큐에 넣는다 | 상태 번호나 `switch` 없이 `await` 순서 그대로 쓸 수 있습니다 |
| `collections.abc.Coroutine` 프로토콜만 구현하고 asyncio에 묶지 않는다 | 목표는 `async def`이지 asyncio C API가 아닙니다. Trio·Twisted·Tornado에서도 돌아갑니다 |
| 저장 공간은 객체당 `PyObject *` 하나 + `void *` 하나 | PyAwaitable의 가변 인자 배열은 순수 C에서는 편했지만 버그가 많았고, 바인딩·FFI에서 다루기 어려웠습니다 |
| `GetValue`가 strong reference를 준다 | PyAwaitable은 free-threading(PEP 703) 이전에 만들어져 borrowed reference를 줬지만, 이제는 동시성을 고려해야 합니다 |
| 콜백 반환값 `1 / 0 / -1` (성공 / 에러 콜백으로 / 바로 전파) | PyAwaitable의 `0 / -1 / -2`는 나중에 `-2`를 덧붙이면서 굳은 흔적일 뿐입니다 |
| 이름을 `PyAwaitable`에서 `PyAsync`로 | Awaitable보다 넓은 Coroutine 프로토콜 전체를 지원하므로 옛 이름은 오해를 부릅니다 |

### 버린 안

| 버린 것 | 누가 | 버린 이유 |
|---|---|---|
| 콜백 하나에 상태 번호를 넘겨 `switch`로 분기 | Serhiy Storchaka (2023) | await보다 제너레이터 API에 가깝고, 없애려던 상태 머신 부담을 사용자에게 되돌립니다. `static` 변수를 부추겨 free-threading과도 맞지 않습니다. 원하면 이 API 위에 만들 수 있습니다 |
| C++20 코루틴에 맡기기 (pybind11 등) | Steve Dower | C API는 C API입니다. 확장 생태계 대부분은 C++ 인터페이스를 쓸 수 없습니다. 이 API 위에 `co_await` 래퍼를 얹는 것은 막지 않습니다 |
| 네이티브 코루틴 객체(`types.CoroutineType`) 재사용 | — | 바이트코드 프레임에 묶여 있어서, 프레임을 흉내 내지 않고는 C 코드를 감쌀 수 없습니다. 새 타입이 더 단순하고 프레임 내부도 드러내지 않습니다 |
| 콜백마다 따로 data 인자 | Antoine Pitrou | 콜백들은 한 함수의 조각이므로 data는 그 함수의 지역 변수처럼 공유하는 게 자연스럽습니다. 따로 두면 함수마다 인자가 2개, 큐 항목마다 포인터가 2개 늘고, 대부분 같은 값이나 `NULL`을 넘기게 됩니다. 포인터마다 해제 함수를 따로 받거나, 아니면 취소될 때 메모리가 샙니다 |
| 서드파티 라이브러리(PyAwaitable)로 남기기 | Petr Viktorin (2024, "core에 없어도 된다") | C 확장이 의존성을 하나 더하기는 문턱이 높습니다. 네이티브 의존성은 배포가 어렵고, PyO3 같은 바인딩은 CPython 밖의 API를 감쌀 수 없습니다. 그 사이 `PyMutex`나 각종 attr 헬퍼처럼 "공개 API로도 구현 가능한" 편의 함수가 core에 들어온 선례도 쌓였습니다 |

PyAwaitable은 처음부터 "core에 넣기 전에 설계 결함을 걸러 내는 시험장"으로 만든 것입니다. 위 표의 변경들이 그 결과라고 문서는 말합니다.

### 트레이드오프

| 얻은 것 | 대가 |
|---|---|
| 상태 머신을 짤 필요가 없다 | 함수 하나가 여러 콜백으로 쪼개집니다. 여전히 `await` 문법은 아닙니다 |
| 객체당 슬롯 하나라 API와 큐 항목이 작다 | 콜백별 클로저가 필요하면 슬롯에 클로저 큐를 넣고 trampoline 콜백을 직접 짜야 합니다(문서의 C++ 래퍼 예) |
| 이벤트 루프에 중립적이다 | future 같은 asyncio 고유 기능은 범위 밖입니다 |
| core에 들어가 배포와 바인딩 문제가 사라진다 | 공개 API로도 구현 가능한 편의 API를 CPython이 Limited API·Stable ABI로 계속 유지해야 합니다 |

---

`materials/pep-0852.rst` 전체(1–1085줄)를 읽었고, 이 정리는 그 내용만 바탕으로 했습니다. 문서가 건 외부 링크(discuss 스레드, GitHub 이슈, 레퍼런스 구현)는 열어 보지 않았습니다. Open Issues 칸은 원문이 "TBD"라 비워 두었습니다. 대안 비교표, 상황별 동작(`throw`·`close`·`Cancel`·`AsyncWith`)까지 보시려면 `자세히`로 다시 요청해 주세요.