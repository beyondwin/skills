PEP 852는 Python 3.16을 대상으로 한 **초안**입니다. 핵심은 `async def`에 해당하는 C 확장 함수를 작성할 때, **확장 개발자는 무엇을 기다리고 그 결과로 무엇을 할지 지정하고, CPython은 실행을 어디서 멈추고 재개할지 관리한다**는 것입니다. 지금은 확장마다 코루틴 상태 머신을 직접 구현하거나, `await` 부분을 Python 함수에 맡기거나, 이 작업을 대신해 주는 바인딩 도구에 의존해야 합니다. [제안 배경](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:48)

### 왜 이렇게 설계했나

- **`await` 한 번을 작업 하나와 콜백으로 표현합니다.** C 함수는 기다릴 작업을 `PyAsync`에 등록해 반환합니다. 호출자가 이 객체를 `await`하면 등록한 순서대로 실행되고, 콜백은 앞선 결과를 보고 다음 작업을 추가할 수 있습니다. 예를 들어 `read_size()`로 패킷 길이를 읽은 뒤, 그 길이를 받은 콜백이 `readexactly(size)`를 등록합니다. C 코드가 직접 “첫 번째 읽기까지 끝났다”라는 상태 번호를 관리할 필요가 없습니다. [패킷 읽기 예시](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:697)
- **이벤트 루프와의 접점은 코루틴 프로토콜로 한정합니다.** 목표는 C에서 Python의 `async`/`await`를 구현하는 것입니다. `PyAsync`가 `collections.abc.Coroutine` 프로토콜을 따르면 비네이티브 코루틴을 구동할 수 있는 이벤트 루프에서 사용할 수 있습니다. 그래서 `asyncio.Future`나 태스크 스케줄링까지 C API로 옮길 필요가 없습니다. [설계 범위](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:510)
- **`await` 전후에 필요한 값은 코루틴 객체가 보관합니다.** 한 함수의 콜백들이 Python 객체 슬롯 하나와 C 포인터 슬롯 하나를 공유합니다. 여러 값은 튜플이나 구조체로 묶을 수 있습니다. 외부 라이브러리 `PyAwaitable`에서 쓰던 가변 인자 배열은 순수 C에서 편리했지만 바인딩 생성기에서 다루기 어렵고 버그의 원인이 됐습니다. `GetValue`는 강한 참조를 반환해 다른 스레드가 슬롯을 교체해도 읽어 온 객체를 계속 사용할 수 있게 합니다. [저장 방식의 설계 근거](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:551)

### 검토했지만 채택하지 않은 대안

| 대안 | 제외한 이유 |
|---|---|
| 상태 번호를 받아 `switch`로 분기하는 단일 콜백 | 개발자가 재개 지점과 상태 전이를 다시 관리해야 합니다. 상태를 `static` 변수에 두도록 유도할 수 있어 스레드 안전성도 우려됩니다. 원하는 사용자는 제안된 API 위에서 이 방식을 구현할 수 있습니다. |
| C++20 코루틴과 pybind11에 맡기기 | 많은 C 확장과 바인딩 생성기가 C++ 인터페이스를 사용할 수 없습니다. 공통 기반을 C로 제공하면 C++ 래퍼도 그 위에 `co_await`를 제공할 수 있습니다. |
| 기존 Python 네이티브 코루틴 객체 재사용 | 네이티브 코루틴은 Python 바이트코드를 실행하는 프레임에 묶여 있습니다. C 코드를 감싸려면 프레임을 흉내 내야 하므로, 같은 프로토콜을 구현하는 별도 타입이 더 단순하고 프레임 내부도 노출하지 않습니다. |
| 성공·오류 콜백마다 별도 데이터 포인터 전달 | 대개 같은 지역 상태를 공유하는데도 등록 인자와 큐 항목마다 포인터가 두 개씩 늘어납니다. 취소로 콜백이 실행되지 않을 때 각 데이터의 해제까지 책임져야 합니다. 개별 클로저가 필요한 래퍼는 공유 포인터에 클로저 큐를 담을 수 있습니다. |
| `PyAwaitable`을 외부 라이브러리로 유지 | 외부 구현은 API를 실험하고 결함을 찾는 데 유용했습니다. 하지만 네이티브 의존성 배포가 어렵고, 라이브러리 코드를 확장에 포함하는 방식은 PyO3 같은 바인딩에서 재사용하기 어렵습니다. 참조 구현에 필요한 CPython 내부 헬퍼도 외부에서는 복제하거나 우회해야 합니다. |

[원문의 대안 검토](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:966) · [외부 라이브러리로 운영한 경험](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/A/h4-design-doc-r1/repo/materials/pep-0852.rst:113)