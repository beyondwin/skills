PEP 852는 Python 3.16을 목표로, C 확장에서 `async def`에 해당하는 함수를 작성할 수 있게 하는 `PyAsync` C API를 제안한 초안입니다.

이렇게 설계한 이유는 **`await`에서 실행을 멈추고 다시 이어가는 일을 확장마다 구현해야 했기 때문**입니다. 지금은 확장이 코루틴의 재개 상태를 직접 관리하거나, `await`를 처리하는 Python 함수를 따로 둬야 합니다. 제안에서는 CPython이 중단과 재개를 맡고, 확장 개발자는 각 작업이 끝난 뒤 실행할 C 콜백을 작성합니다. 언어의 코루틴 프로토콜을 따르므로 `asyncio` 외에도 비네이티브 코루틴을 실행할 수 있는 이벤트 루프에서 쓸 수 있습니다. [문제 배경](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h4-design-doc-r1/repo/materials/pep-0852.rst:52) · [설계 범위](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h4-design-doc-r1/repo/materials/pep-0852.rst:510)

**원문의 패킷 읽기 예**를 보면 콜백을 `await`마다 두는 이유가 드러납니다. C 확장은 `read_size()`를 큐에 등록하고 `PyAsync` 객체를 반환합니다. 호출자가 그 객체를 `await`하면 다음 순서로 진행됩니다. [패킷 읽기 예제](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h4-design-doc-r1/repo/materials/pep-0852.rst:697)

`read_size()` 완료 → 콜백이 받은 크기로 `readexactly(size)` 등록 → 두 번째 읽기 완료 → 최종 결과로 패킷 반환

**초안에서 버린 대안은 다섯 가지입니다.**

| 버린 대안 | 제안한 설계를 고른 이유 |
|---|---|
| 콜백 하나에 상태 번호를 넘겨 `switch`로 분기 | 확장 작성자가 ‘길이를 읽던 중인가, 본문을 읽던 중인가’를 직접 추적해야 합니다. `await`마다 콜백을 두면 각 작업을 등록할 때 다음에 실행할 코드를 지정할 수 있습니다. |
| C++20 코루틴에 맡기기 | 많은 C 확장과 바인딩 생성기는 C++ 인터페이스를 사용할 수 없습니다. C API를 공통 기반으로 두면 C++ 래퍼도 그 위에서 `co_await`를 제공할 수 있습니다. |
| Python의 네이티브 코루틴 객체 재사용 | 네이티브 코루틴에는 바이트코드를 실행하는 Python 프레임이 필요합니다. C 코드용으로 프레임을 흉내 내는 것보다 같은 코루틴 프로토콜을 구현하는 새 타입이 단순하고, 프레임 내부도 공개할 필요가 없습니다. |
| 결과·오류 콜백마다 데이터 포인터 전달 | 두 콜백은 한 함수의 지역 상태를 공유하는 경우가 많습니다. 콜백별로 나누면 작업마다 등록 인자와 큐의 포인터가 각각 두 개씩 늘고, 취소되어 콜백이 실행되지 않을 때의 해제도 따로 관리해야 합니다. 제안은 `PyAsync` 객체당 C 데이터 포인터 하나를 둡니다. |
| 기존 서드파티 라이브러리 `PyAwaitable`로 유지 | `PyAwaitable`은 설계를 미리 검증하는 데 쓰였지만, 네이티브 의존성은 배포하기 어렵고 그 배포 방식을 PyO3 같은 바인딩에서 재사용하기도 어렵습니다. 코어에 두면 여러 언어의 바인딩이 같은 API를 사용할 수 있습니다. |

**트레이드오프**는 C 코드의 제어 흐름이 여러 콜백에 나뉜다는 점입니다. 패킷 예에서도 개발자는 읽기 객체를 보관하고 첫 번째 결과를 두 번째 작업에 연결해야 합니다. 그 대신 각 읽기가 멈췄을 때 어디서 재개할지 추적하는 코드와 코루틴 타입 자체는 CPython에 맡길 수 있습니다.

제공된 [PEP 852 원문 전체](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h4-design-doc-r1/repo/materials/pep-0852.rst)를 기준으로 정리했습니다. 다섯 대안은 [Rejected Ideas 절](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h4-design-doc-r1/repo/materials/pep-0852.rst:966)에 모여 있습니다.