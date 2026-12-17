# 호환성

[English](../en/compatibility.md) · [설치](installation.md)

각 스킬이 어느 호스트에서 돌아가는지 정리합니다. 호스트는 스킬을 실행하는 에이전트 앱입니다. 제품 안내: [`korean-writing-editor`](../../../skills/korean-writing-editor/README.ko.md), [`how-it-works`](../../../skills/how-it-works/README.ko.md), [`kws-api-guide`](../../../skills/kws-api-guide/README.ko.md), [`kws-book-writer`](../../../skills/kws-book-writer/README.ko.md).

| 스킬 | 지원 호스트 | 설치 방법 |
| --- | --- | --- |
| Korean Writing Editor | Codex | `$skill-installer` |
| How It Works | Codex, Claude Code | 로컬 링크 |
| API Guide | Claude Code | 로컬 링크 |
| KWS Book Writer | Claude Code | 로컬 링크 |

말 뜻:

- smoke: 실제로 한 번 돌려 본 기록
- `not_measured`: 아직 확인하지 않음
- `current-bounded`: 버전과 hash만 기록에 묶였음. 실제 실행이 아님

## 공유 지원 문장

korean-writing-editor: Codex supported; Agent Skills contract portable; other hosts only supported after a recorded smoke.

how-it-works: Codex and Claude Code supported for local or repository-based use.

kws-api-guide: Claude Code supported for local or repository-based use.
kws-book-writer: Claude Code supported for local or repository-based use.

## 무엇을 지원으로 보나

다른 호스트가 스킬 폴더를 읽을 수 있다고 지원하는 것은 아닙니다. 새 호스트를 지원하려면 지금 빌드로 돌린 smoke 기록과 별도 결정이 필요합니다. 지원 범위와 측정 상태는 따로 봅니다. 지금 파일을 돌려 보지 않았으면 상태는 `not_measured`이고, 지원 범위는 그대로입니다.

이 스킬들은 Claude.ai, Cowork, Skills API 업로드로 쓰지 않으며, 마켓플레이스에 올라 있지 않습니다.

## 스킬별 메모

- `how-it-works`: 현재 설치 파일의 smoke는 `not_measured`입니다. 별도 연구에서 Claude Code로 직접 호출한 여섯 번은 이 파일을 모두 불러왔습니다.
- `kws-api-guide`: 현재 설치 파일의 라이브 실행은 `not_measured`입니다. 서버 소스 읽기 권한이 필요합니다. 게시하려면 Artifact 도구가 필요하며, 도구가 없으면 로컬 HTML 파일로 저장합니다. Codex는 지원하지 않습니다.
- `kws-book-writer`: macOS 실제 실행 기록은 저장소 평가 기록에 있고, 최종 설치 파일로 끝까지 돌려 보지는 않았습니다. Claude Code 서브에이전트, 작업 폴더 쓰기 권한, `book_check.py` 실행용 Python 3.9 이상이 필요합니다. Codex는 지원하지 않습니다.

## 운영체제

지원 OS는 macOS뿐입니다. Windows와 Linux는 지원하지 않습니다. CI는 Ubuntu에서 전체 검증을 돌릴 수 있습니다. 그 통과는 Linux 지원이 아니고 macOS 지원 증거도 아닙니다.

## 더 보기

설치·링크·제거는 [설치](installation.md), 검사는 [검증](verification.md)을 보세요. 라이선스는 Apache-2.0입니다.
