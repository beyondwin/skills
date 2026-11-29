# PEP 852 정리: C API의 비동기 함수(`PyAsync`)

## 결론

PEP 852는 C 확장에서 `async def`와 같은 함수를 만들 수 있도록 `PyAsync` 객체를 추가하자는 제안입니다. `PyAsync`는 코루틴 프로토콜을 구현하는 불투명 타입입니다. 상태는 **Draft**이고, 작성일은 2026-11-02, 목표 버전은 Python 3.16입니다.

설계의 축은 하나입니다. 사용자가 상태 머신을 직접 짜지 않게 하는 것입니다. 그래서 `await` 하나를 콜백 하나로 바꿔 큐에 쌓고, 콜백 사이에서 공유할 상태는 객체당 슬롯 두 개에 둡니다.

버린 대안은 두 묶음입니다.
- **Rejected Ideas 절의 다섯 가지**: 상태 번호를 받는 단일 콜백, C++20 코루틴, 네이티브 코루틴 재사용, 콜백별 data 포인터, 서드파티 라이브러리로 유지.
- **선행 라이브러리 PyAwaitable에서 바꾼 세 가지**: 이름, 가변 인자 배열 저장소, 콜백 반환값 체계.

## 동작 구조

`await coro`를 C로 쓰는 순서는 다음과 같습니다. 아래 내용은 Specification 절에서 확인했습니다.

1. C 함수가 `PyAsync_New()`로 빈 객체를 만듭니다 (`:246`).
2. `PyAsync_AddAwait(asyncobj, awaitable, result_callback, error_callback)`로 작업을 큐에 넣습니다. awaitable이 잘못됐으면 await 시점이 아니라 **이 호출 시점에** `TypeError`가 납니다 (`:345-352`).
3. C 함수는 `asyncobj`를 그대로 반환합니다. Python 쪽에서는 이것이 코루틴으로 보입니다. `asyncio.iscoroutine`이 참을 반환하고, `create_task`에도 넘길 수 있습니다 (`:226-229`).
4. 이벤트 루프가 `send()`로 객체를 구동합니다. 객체는 큐 앞쪽 작업부터 await하고, 그 작업이 suspend하면 함께 suspend합니다 (`:223-226`).
5. 작업이 성공하면 `result_callback(asyncobj, result)`이 호출됩니다. 반환값은 세 가지입니다 (`:315-321`).
   - `1`: 성공
   - `0`: 예외를 설정한 채 error callback으로 넘김
   - `-1`: error callback을 건너뛰고 바로 전파
6. 작업이 예외를 내거나 result callback이 `0`을 반환하면 `error_callback(asyncobj, exception)`이 호출됩니다. 반환값은 이렇습니다 (`:330-334`).
   - `1`: 예외를 처리하고 다음 작업으로 계속
   - `0`: 원래 예외를 전파
   - `-1`: 새 예외를 전파
7. 콜백 안에서 `AddAwait`를 다시 부르면 새 작업이 큐 **끝**에 붙습니다. 앞 결과를 보고 다음 await를 고를 수 있다는 뜻입니다 (`:362-364`, "dependent read" 예시 `:697-715`).
8. 큐가 비면 `StopIteration(result)`로 끝납니다. `result`는 `PyAsync_SetResult`로 지정한 값이고, 지정하지 않으면 `None`입니다.

보조 연산은 네 가지입니다.
- `PyAsync_DeferAwait`: 동기 콜백을 큐에 넣습니다 (`:381`).
- `PyAsync_AsyncWith`: `async with` 블록을 만듭니다. 블록 객체는 자기 큐를 따로 갖고, result와 value 저장소는 바깥 객체와 공유합니다. `__aenter__`가 끝나면 `__aexit__`는 어떤 경우에도 await됩니다 (`:413-446`).
- `PyAsync_Cancel`: 큐를 비웁니다. 실패하지 않습니다 (`:391-410`).
- 값 저장 슬롯: `SetValue`/`GetValue`(PyObject 하나)와 `SetData`/`GetData`(`void *` 하나와 `free_func`) (`:449-496`).

```mermaid
flowchart TD
    A["C 확장 함수"] -->|"PyAsync_New()"| B["PyAsync 객체: 작업 큐 + value/data 슬롯"]
    A -->|"PyAsync_AddAwait(awaitable, result_cb, error_cb)"| B
    A -->|"asyncobj 반환"| L["이벤트 루프 / Python 호출자"]
    L -->|"send() / throw() / close()"| B
    B -->|"큐 맨 앞 작업을 await"| W["awaitable"]
    W -->|"suspend하면 객체도 suspend"| L
    W -->|"반환값"| R["result_callback"]
    W -->|"예외"| E["error_callback"]
    R -->|"0 + 예외"| E
    R -->|"-1 + 예외: error_cb 건너뜀"| L
    R -->|"1: 다음 작업 (콜백이 추가한 작업은 큐 끝으로)"| B
    E -->|"1: 처리하고 계속"| B
    E -->|"0: 원래 예외 / -1: 새 예외"| L
    B -->|"큐가 비면 StopIteration(result)"| L
```

## 왜 이렇게 설계했나

"이유" 열은 모두 **원문 주장**입니다. 저자가 그렇게 논증했다는 뜻이고, 제가 검증한 것은 아닙니다.

| 결정 | 문서가 댄 이유 | 위치 |
| --- | --- | --- |
| 서드파티로 두지 않고 CPython에 넣음 | 확장에 의존성을 추가하는 문턱이 높습니다. 바인딩 라이브러리(PyO3 등)는 CPython 밖에서 온 API를 감쌀 수 없습니다. PyAwaitable은 vendoring 방식이라 PyO3에서는 사실상 쓸 수 없습니다. 패키징 문제를 일반적으로 푸는 것보다 core에 넣는 편이 단순합니다("practicality beats purity"). | `:113-139` |
| "공개 C API만으로 구현 가능하니 core에 필요 없다"는 2024년 반론에 대한 답 | 최근 편의 API 선례가 많습니다(`PyObject_GetOptionalAttr`, `PyMutex`, PEP 788 등). 또 레퍼런스 구현이 내부 helper를 필요로 하므로, "공개 API만으로 된다"는 전제 자체가 약해졌다고 봅니다. | `:155-194` |
| asyncio/future API가 아닌 코루틴 프로토콜만 구현 | 목표는 `async def`를 C로 쓰게 하는 것 하나입니다. `collections.abc.Coroutine`만 구현하므로 Twisted, Tornado, Trio 루프에서도 돌아갑니다. | `:510-522`, `:206-210` |
| await 하나에 콜백 하나 | C에는 `await`가 없어서 함수를 조각낸 것일 뿐입니다. 상태 머신은 API가 떠안습니다. | `:973-979`, `:1026-1030` |
| 상태를 객체당 슬롯 두 개에 둠 | 콜백들은 한 함수의 조각이므로, data 슬롯이 그 함수의 지역 변수 역할을 합니다. FFI와 바인딩 생성기가 다루기 쉽습니다. | `:452-454`, `:554-561` |
| `GetValue`가 strong reference를 반환 | PyAwaitable의 borrowed reference는 PEP 703(free threading) 이전 설계라 동시성을 고려하지 않았습니다. | `:563-566` |
| `AddAwaitSteal` 변형을 둠 | `PyObject_CallNoArgs(func)` 같은 호출 결과를 NULL 검사 없이 바로 넘길 수 있습니다. NULL이면 이미 설정된 예외를 그대로 둔 채 `-1`을 반환합니다. | `:369-378` |
| result callback의 3단 반환값 | "error callback으로 보냄"(`0`)과 "error callback을 건너뜀"(`-1`)을 구분하기 위해서입니다. | `:315-321` |
| free-threaded 빌드 대응 | 큐와 저장소 변경은 객체 단위로 직렬화됩니다. 다른 스레드에서 작업을 추가해도 되지만, 구동은 한 번에 한 스레드만 할 수 있습니다. | `:294-298` |
| Limited API / Stable ABI 포함 | 3.16부터입니다. 문서는 이 결정의 이유를 따로 적지 않았습니다. | `:499-503` |

## 버린 대안

### Rejected Ideas 절

| 대안 | 제안자 | 버린 이유 (원문 주장) | 문서가 남긴 출구 |
| --- | --- | --- | --- |
| 상태 번호를 받아 `switch`로 분기하는 단일 콜백 | Serhiy Storchaka (2023 토론) | await보다 generator API에 가깝고, 이 PEP가 없애려는 상태 머신 부담을 다시 사용자에게 넘깁니다. `static` 변수 사용을 부추겨 free threading과 충돌합니다. | 원하면 제안된 API 위에 그 스타일을 구현할 수 있습니다. (`:970-983`) |
| C++20 코루틴 (pybind11 등) | Steve Dower | C API는 C API입니다. 확장 생태계와 바인딩 생성기 대부분은 C++ 인터페이스를 쓸 수 없습니다. | C++ wrapper가 `PyAsync` 위에서 `co_await`를 제공하는 것은 막지 않습니다. (`:986-993`) |
| 네이티브 코루틴(`types.CoroutineType`) 재사용 | 문서에 명시 없음 | 네이티브 코루틴은 bytecode가 있는 Python frame에 묶여 있어서, frame을 흉내 내지 않고는 C 코드를 감쌀 수 없습니다. 새 타입이 더 단순하고 frame 내부도 노출하지 않습니다. | — (`:996-1002`) |
| 콜백마다 `uintptr_t data` 인자 | Antoine Pitrou (2026 토론) | (1) 콜백들은 독립 컴포넌트가 아니라 한 함수의 조각이고, 실행 순서도 개발자가 압니다. (2) 큐잉 함수마다 인자가 두 개 늘고 큐 항목마다 포인터가 두 개 늘어나는데, 대부분은 같은 포인터나 NULL을 넘길 것입니다. (3) 포인터마다 수명 관리가 필요해서 finalizer 인자가 더 붙거나, 콜백 실행 전에 cancel되면 누수가 생깁니다. | data 슬롯에 클로저 큐를 넣고 trampoline 콜백을 등록하면 됩니다. C++ wrapper 예시가 있습니다. (`:1005-1042`, `:852-956`) |
| 서드파티 라이브러리로 유지 | Petr Viktorin (2024)의 반론 취지 | 위 "왜" 표의 첫 두 행과 같습니다. | (`:1045-1048`) |

### PyAwaitable에서 바꾼 점 (Deviations 절)

문서는 PyAwaitable의 역할을 "CPython에 굳히기 전에 설계 결함을 걸러낸 시험장"으로 설명합니다 (`:145-153`, `:530-534`).

- **이름 `PyAwaitable` → `PyAsync`**: 원래 이름은 `PyCoro`와 대칭을 맞추려던 것이었습니다. 지금은 Awaitable 프로토콜이 아니라 Coroutine 프로토콜 전체를 지원하므로 이름이 오해를 부릅니다 (`:537-548`).
- **가변 인자 배열 저장소 → 슬롯 두 개**: 배열 방식은 순수 C에서는 편했지만 FFI와 바인딩 생성기가 다루기 어려웠고, 복잡성과 버그의 원인이었습니다 (`:551-561`).
- **콜백 반환값 `0/-1/-2` → `1/0/-1`**: 예전 값은 `-2`를 나중에 추가하면서 하위 호환 때문에 남은 역사적 흔적입니다 (`:569-576`). 왜 하필 `1/0/-1`을 골랐는지는 문서에 없습니다. 다만 `return PyAsync_SetResult(...) == 0;` 같은 관용구가 그대로 맞아떨어지는 것은 보입니다(판단).

같은 흐름이 Change History(2026-11-14)에도 있습니다 (`:1067-1077`).
- `AddExpr`의 이름을 `AddAwaitSteal`로 바꿨습니다.
- `SetArbValue`의 이름을 `SetData`로 바꾸고 `free_func`를 추가했습니다.
- `Set*` 함수들이 실패할 수 있게 바뀌었습니다.
- Pitrou의 제안을 Rejected Ideas에 추가했습니다.

## 판단: 리뷰어라면 짚을 점

- **확정된 문서가 아닙니다.** Status는 Draft이고 Open Issues는 "TBD"입니다 (`:1054`). Backwards Compatibility와 Security도 "no known concerns" 한 줄씩뿐입니다. 이 PEP가 정한 것은 API 모양이고, 수용 여부와 남은 쟁점은 열려 있습니다.
- **반환값 `0`의 의미가 콜백 종류마다 다릅니다 (확인함).** result callback의 `0`은 "예외를 설정했으니 error callback으로 보내라"입니다. error callback의 `0`은 "원래 예외를 복원해 전파하라"입니다. `-1`도 한쪽은 "error callback을 건너뜀", 다른 쪽은 "새 예외"입니다. 사용 실수가 생기기 쉬운 지점이라고 봅니다(판단).
- **trampoline 출구는 보기보다 좁습니다 (판단).** C++ wrapper 예시는 큐 맨 앞의 클로저를 pop하는 방식입니다 (`:880`). 이 방식은 모든 작업의 result callback이 순서대로 실행돼야만 맞습니다. 예시는 error callback을 `nullptr`로 둬서 예외가 나면 객체가 끝나므로, 예시 자체는 문제없습니다. 하지만 error callback이 예외를 처리하고 계속 진행(`1`)하는 경우를 섞으면 클로저 큐가 한 칸씩 어긋납니다. Pitrou의 제안을 기각한 논거 (`:1039-1042`)는 일반적인 wrapper를 만들 때 보기보다 장부 관리가 더 필요합니다.
- **data 슬롯이 하나라서 계층 간에 충돌할 수 있습니다 (판단).** wrapper가 `SetData`를 차지하면 그 위의 사용자 코드는 data 슬롯을 쓸 수 없습니다. `AsyncWith` 블록 객체도 저장소를 바깥 객체와 공유합니다 (`:422-425`). "한 함수의 지역 변수"라는 비유와는 일관되지만, 여러 라이브러리가 한 객체를 함께 다루는 상황은 문서가 다루지 않습니다.
- **`Cancel`은 진행 중인 작업을 닫지 않고 버립니다 (`:403-404`).** 왜 close하지 않는지는 문서에 없습니다.
- **성능 근거가 없습니다.** 동기의 하나로 "확장을 쓰는 흔한 이유가 성능"이라고 하지만 (`:84-86`), `PyAsync` 방식과 Python shim의 오버헤드 비교는 없습니다.
- **생태계 쪽 주장은 확인하지 않았습니다.** "바인딩 라이브러리는 CPython 밖의 API를 감쌀 수 없다", "PyAwaitable vendoring은 PyO3에서 사실상 사용 불가" 같은 주장 (`:124-130`)은 저자의 주장이고, 링크된 이슈와 토론은 열어보지 않았습니다.
- **오타가 하나 있습니다.** `:479`에 "when when"이 있습니다.

## 읽은 범위

`materials/pep-0852.rst` 전체(1–1085행)를 읽었습니다. 링크된 discuss.python.org 토론, GitHub 이슈, 레퍼런스 구현 브랜치는 열지 않았습니다.