# 검증

[English](../en/verification.md) · [호환성](compatibility.md) · [안전과 개인정보](safety-and-privacy.md)

저장소 루트에서 아래 명령을 실행하세요. 자격 증명이나 모델 호출은 필요하지 않습니다.
검사를 통과하면 테스트한 조건을 충족한 것입니다. 모델이 작성한 결과물의 품질은 별도로 평가해야 합니다.

저장소 도구는 표준 라이브러리 `tomllib`을 사용하므로 Python 3.11 이상이 필요합니다.
이는 개발·검증 도구의 요구사항이며, 설치한 스킬을 읽고 쓰는 조건과는 별개입니다.

말 뜻: 픽스처는 미리 만들어 둔 검사 예시입니다. smoke는 실제로 한 번 돌려 본 기록입니다. `not_measured`는 아직 이 환경에서 확인하지 않음, `current-bounded`는 버전과 hash만 기록에 묶였다는 뜻입니다.

```bash
python3 scripts/verify.py
```

인자 없이 실행하면 아래 순서로 검사하고 처음 실패한 단계에서 멈춥니다.

- repository-contract
- version-check
- korean-package
- korean-offline
- korean-live-unit
- korean-live-dry-run
- how-it-works-contract
- kws-api-guide-contract
- kws-book-writer-contract
- python-compile

CI는 Ubuntu에서 이 검증을 돌립니다. Ubuntu CI 통과는 macOS 지원을 증명하지 않습니다.

스킬 하나를 지정하면 `product-contract`, `version-check`, 해당 스킬의 검사, `python-compile` 순으로 실행합니다. 다음은 How It Works를 검사하는 예입니다.

```bash
python3 scripts/verify.py --skill how-it-works
```

제품 안내: [`korean-writing-editor`](../../../skills/korean-writing-editor/README.ko.md), [`how-it-works`](../../../skills/how-it-works/README.ko.md), [`kws-api-guide`](../../../skills/kws-api-guide/README.ko.md), [`kws-book-writer`](../../../skills/kws-book-writer/README.ko.md).

## 공유 증거 문장

Offline fixtures: deterministic contract evidence only.

Live execution: local, explicit, optional, potentially billable, and never required by CI.

## 오프라인 픽스처

오프라인 검사는 고정된 계약만 증명합니다. 제품별 픽스처 경로는 각 제품 관리자 `testing.md`에 있습니다.

- Korean Writing Editor: 오프라인 37개(`normative=10 preservation=9 noop=7 voice=4 trigger=7`). 새 라이브 증거는 runner 18을 쓰며, 예전 runner 영수증은 거절됩니다.
- 한국어 후보: hard 검사(필수 검사)가 하나라도 실패하면 `failed`입니다. hard 검사를 통과해도 의미·귀속·요청한 편집이 관측되지 않으면 `partially_verified`입니다. 오프라인 통과만으로 라이브 상태가 되지 않습니다.
- How It Works: fence/hop 유효성, loading, syntax, meaning은 각각 따로 증거가 필요합니다. 메타데이터가 맞는 것만으로 모델 실행을 증명하지 않습니다.
- API Guide: 계약 테스트는 파일 모양만 증명합니다. 실행이 코드를 바르게 읽는지, 올린 페이지가 정확한지는 증명하지 않습니다.
- KWS Book Writer: 계약 테스트는 파일 모양과 원고 기계 검사만 증명합니다. 실행이 정확하고 읽기 좋은 책을 쓰는지는 증명하지 않습니다.

통과는 일반 품질을 증명하지 않습니다.

## 라이브 실행

라이브 실행은 로컬에서만 합니다. 명시 플래그, 이름 있는 런타임, 호출 상한, 추적 소스 밖의 증거 폴더가 있어야 합니다. CI는 라이브를 요구하지 않고, 공급자를 몰래 바꾸지 않습니다.

한국어 라이브 범위는 14 cases / 17 repeats입니다. 호출 상한은 관리자 문서의 119 / 3 / 122 / 38 / 160 예산을 따릅니다. 운영 절차는 `tests/products/korean-writing-editor/live/README.md`에 있습니다.

상태 이름:

- `verified`: 확인됨
- `partially_verified`: 일부만 확인됨
- `failed`: 실패
- `blocked`: 실행 전에 막힘
- `not_measured`: 아직 이 환경에서 확인하지 않음

오프라인 통과를 `partially_verified`로, 공급자를 쓸 수 없는 상황을 통과로 보고하지 마세요. 사용자 한국어 원문, 공급자 응답, 자격 증명, receipt는 커밋하지 않습니다.

## 한계

측정한 지원과 픽스처 결과만 보고하세요. 플러그인 디렉터리 등록, 모든 호스트 지원, 일반 품질, 권리 확정, 공급자 우월을 주장하지 마세요.
