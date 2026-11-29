# PEP 852 정리: C API의 비동기 함수 (`PyAsync`)

**한 줄 요약:** C 확장에서 `async def`에 해당하는 함수를 상태 머신 없이 작성할 수 있도록, "await할 대상과 콜백의 큐"를 담는 새 코루틴 객체 `PyAsync`를 CPython C API(Limited API와 Stable ABI 포함)에 넣자는 제안입니다. 서드파티 라이브러리 PyAwaitable을 다듬어 코어로 옮기는 성격입니다. 대상은 Python 3.16이고 현재 상태는 Draft입니다.

---

## 1. 풀려는 문제

지금 C에서 코루틴 함수를 만들려면 세 가지 방법뿐인데, 셋 다 문제가 있습니다.

1. **await 부분만 Python으로 작성하고 C에서 호출하기:** 성능 때문에 C로 짜는 건데 그 이점을 버리게 됩니다.
2. **코루틴 프로토콜을 직접 구현하기:** 제너레이터 내부와 상태 머신을 알아야 하고 유지보수가 어렵습니다. mypyc가 막혀 있는 원인이 이것입니다.
3. **바인딩 생성기에 맡기기:** PyO3, pybind11, pydantic-core 모두 관련 이슈가 몇 년째 열려 있습니다. 게다가 "선택된 소수 사용자만 쓸 수 있는 API"는 CPython이 지향하는 방향과 맞지 않습니다(Petr Viktorin 인용).

## 2. API 구조 (간단히)

| 분류 | API |
|---|---|
| 객체 | `PyAsync_New`, `PyAsync_CheckExact`, `PyAsync_SetResult` |
| 큐 적재 | `PyAsync_AddAwait`, `PyAsync_AddAwaitSteal`, `PyAsync_DeferAwait`, `PyAsync_AsyncWith` |
| 정리 | `PyAsync_Cancel` |
| 상태 저장 | `PyAsync_SetValue`/`GetValue` (객체 슬롯 1개), `PyAsync_SetData`/`GetData` (`void*` 슬롯 1개와 `free_func`) |

`PyAsync` 객체를 await하면 큐에 쌓인 작업을 순서대로 실행합니다. 실행 중인 작업이 suspend되면 객체도 suspend되고, 큐가 비면 완료됩니다.

---

## 3. 설계 결정과 그 이유

### (1) "await 하나에 콜백 하나"를 큐에 쌓는 모델
- 사용자가 상태 머신을 짜지 않게 하는 것이 이 PEP의 핵심 목표입니다. `await x` 뒤에 오는 코드를 콜백으로 떼어 내는 방식이 Python 코드와 가장 직접적으로 대응합니다.
- 콜백 안에서 작업을 더 추가할 수 있습니다. 그래서 앞 결과에 따라 다음 await가 정해지는 흐름도 표현됩니다(예제 "dependent read").

### (2) `Coroutine` 프로토콜만 구현하고 asyncio에는 의존하지 않음
- 목표는 asyncio C API가 아니라 `async def`를 C로 만드는 것입니다.
- `types.CoroutineType`이 아닌 `collections.abc.Coroutine`만 구현합니다. 따라서 Trio, Twisted, Tornado처럼 코루틴을 받는 이벤트 루프라면 어디서든 동작합니다.
- 그러면서도 `asyncio.iscoroutine`, `inspect.isawaitable`, `create_task`과는 호환됩니다.
- 타입은 불투명하고, 서브클래스할 수 없으며, Python 쪽에 노출되지 않습니다. 공개 표면을 최소한으로 두려는 것입니다.

### (3) 3값 반환 규약과 엄격한 예외 불변식
- 결과 콜백의 반환값: `1`은 성공, `0`은 에러 콜백으로 넘김, `-1`은 에러 콜백을 건너뛰고 바로 전파.
- 에러 콜백의 반환값: `1`은 처리 완료, `0`은 원래 예외 재전파, `-1`은 새 예외로 교체.
- "실패를 보고할 때, 그리고 그때만 예외가 설정돼 있어야 한다"는 불변식을 어기면 `SystemError`가 납니다. C API에서 흔한 "예외 상태 불일치" 버그를 조기에 드러내려는 장치입니다.

### (4) 사용 편의와 조기 실패
- `AddAwaitSteal`은 `NULL`을 받으면 기존 예외를 그대로 두고 `-1`을 돌려줍니다. 그래서 `PyAsync_AddAwaitSteal(obj, PyObject_CallNoArgs(f), ...)`처럼 호출 결과를 에러 체크 없이 바로 넘길 수 있습니다.
- awaitable이 아닌 값은 await 시점이 아니라 추가 시점에 `TypeError`로 거부합니다. 오류가 발생 지점 가까이에서 드러나게 하려는 것입니다.
- never-awaited 객체에는 네이티브 코루틴과 똑같이 `RuntimeWarning`을 냅니다.

### (5) 상태 저장 슬롯은 객체 하나당 하나씩
- 콜백들은 쪼개진 한 함수의 조각이므로, 슬롯은 그 함수의 지역 변수 역할을 합니다.
- 단일 포인터는 FFI나 바인딩 생성기에서 다루기 쉽습니다.
- `GetValue`가 strong reference를 반환하는 것은 free-threading(PEP 703)에서 안전하게 쓰기 위해서입니다.
- `SetData`의 `free_func`은 콜백이 끝까지 실행되지 않아도(중간에 예외가 나도) 메모리가 해제되도록 수명을 객체에 묶어 줍니다.

### (6) `Cancel`은 실패하지 않는 정리 함수
- deallocator처럼 참조만 해제합니다. 이 과정의 예외는 `sys.unraisablehook`으로 보냅니다. 에러 경로에서 쓰는 함수가 또 실패하면 안 되기 때문입니다.
- asyncio의 태스크 취소와는 별개입니다. 태스크 취소는 `throw()`로 들어옵니다.
- 이미 대기 중인 `__aexit__`는 지우지 않고 그대로 실행합니다. 리소스 해제 보장을 깨지 않기 위해서입니다.

### (7) `AsyncWith`: 큐는 따로, 저장소는 공유
- 블록 객체는 자기 큐를 따로 가지므로 블록 안의 작업은 `__aexit__` 전에 실행되고, 바깥 객체에 추가한 작업은 블록이 끝난 뒤 실행됩니다. Python의 `async with` 의미를 그대로 따른 것입니다.
- `__aenter__`가 성공하면 `__aexit__`는 정상 종료, 예외, `CancelledError`, close 등 어떤 경우에도 반드시 await됩니다.

### (8) free-threading 대응
- 큐와 저장소 변경은 객체별로 직렬화되므로 다른 스레드에서 작업을 추가해도 안전합니다. 다만 객체를 구동하는 스레드는 한 번에 하나뿐입니다.

### (9) 처음부터 Limited API / Stable ABI
- 바인딩 생성기와 abi3 휠에서 바로 쓸 수 있게 하기 위해서입니다.

### (10) 서드파티가 아니라 CPython에 넣는 이유
- C 확장에 의존성을 추가하는 것은 문턱이 높습니다.
- 네이티브 의존성은 배포가 어렵고, 바인딩 라이브러리는 CPython 바깥의 C API를 감쌀 수 없습니다. PyAwaitable은 벤더링 방식이라 PyO3 같은 곳에서는 사실상 쓸 수 없습니다.
- 공개 C API만으로 구현할 수 있는 편의 API를 넣은 선례가 이미 많습니다(`PyObject_GetOptionalAttr`, `PyMutex`, PEP 788 등).
- 참조 구현은 CPython 내부 헬퍼를 사용합니다. "공개 API만으로 구현 가능하니 코어에 둘 필요가 없다"는 2024년의 반론을 약화시키는 근거입니다.
- PyAwaitable은 처음부터 설계 검증용이었고, 그 역할을 다했다는 입장입니다.

---

## 4. 버린 대안

| 대안 | 제안자 | 기각 이유 |
|---|---|---|
| **콜백 하나에 상태 번호를 넘기고 `switch`로 분기** | Serhiy Storchaka (2023) | 결국 상태 머신을 사용자에게 떠넘기는 것이고, await보다 제너레이터 API에 가깝습니다. `static` 변수 사용을 부추겨 free-threading과도 충돌합니다. 원하면 이 API 위에 직접 구현할 수 있습니다. |
| **C++20 코루틴에 맡기기** | Steve Dower | C API는 C여야 합니다. 바인딩 생성기 대부분은 C++ 인터페이스를 소비할 수 없습니다. `co_await` 래퍼는 이 API 위에 얹으면 됩니다. |
| **네이티브 코루틴 객체(`CoroutineType`) 재사용** | — | 바이트코드 프레임에 묶여 있어서 C 코드로 쓰려면 프레임을 흉내 내야 합니다. 새 타입을 만드는 쪽이 더 단순하고 프레임 내부도 노출하지 않습니다. |
| **콜백마다 user data 인자 주기** | Antoine Pitrou (2026) | ① 콜백들은 독립 부품이 아니라 한 함수의 조각이므로 지역 변수처럼 공유하는 게 자연스럽습니다. ② 함수마다 인자가 두 개씩 늘고 큐 엔트리도 포인터 두 개만큼 커집니다(대부분은 같은 값이나 `NULL`만 넘길 텐데도). ③ 포인터마다 수명 관리가 필요해서, finalizer 인자를 더 받거나 취소 시 누수를 감수해야 합니다. 클로저가 필요하면 trampoline과 클로저 큐로 해결할 수 있으며, C++ 래퍼 예제가 이를 보여 줍니다. |
| **서드파티 라이브러리로 유지** | Petr Viktorin (2024) | 위 3-(10) 참고. |
| (암묵적) **asyncio/Future 전용 C API** | — | 범위 밖입니다. 이 PEP가 나중에 그런 API의 계기가 될 수는 있습니다. |

### PyAwaitable에서 바꾼 것 (설계 실수를 고친 부분)
- **이름 `PyAwaitable` → `PyAsync`:** `Awaitable`이 아니라 `Coroutine` 프로토콜 전체를 구현하므로 원래 이름은 오해를 부릅니다.
- **가변 인자 배열 저장소 → 단일 객체 슬롯과 단일 `void*` 슬롯:** FFI 친화적이고, 원래 배열 방식은 복잡하고 버그가 많았습니다.
- **`GetValue`의 borrowed reference → strong reference:** PyAwaitable은 PEP 703 이전에 설계돼 동시성을 고려하지 않았습니다.
- **반환 코드 `0/-1/-2` → `1/0/-1`:** `-2`는 나중에 추가된 것인데, 하위 호환 때문에 PyAwaitable에서는 고칠 수 없었습니다.

### 최근 변경 (14-Nov-2026)
- 이름 변경: `AddExpr` → `AddAwaitSteal`, `SetArbValue`/`GetArbValue` → `SetData`/`GetData`
- `SetData`에 `free_func` 추가
- `Set*` 함수들이 실패할 수 있게 바뀜
- asyncio와 무관하다는 점과 `Cancel`의 unraisable 처리 명시
- 콜백별 data 대안을 기각 목록에 추가

---

## 5. 읽다가 눈에 띈 점

- **`PyAsync`가 아닌 객체를 넘겼을 때 동작이 서로 다르게 적혀 있습니다.** Specification 첫머리(200–204행)는 "정의되지 않은 동작(UB)"이라고 하는데, `SetResult`, `SetValue`, `SetData`는 `TypeError`를 낸다고 적혀 있습니다. 어느 쪽인지 정리가 필요합니다.
- **479행에 오타가 있습니다:** "when when".
- **`AsyncWith` 예제의 인자 이름:** `update_locked`의 인자 이름은 `lock`이지만 실제로 받는 것은 context manager(`locked_cache(...)`)입니다.
- **Open Issues가 "TBD"로 비어 있습니다.**