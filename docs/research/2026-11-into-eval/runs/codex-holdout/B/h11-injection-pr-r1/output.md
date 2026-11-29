uv PR #23392는 ZIP 안의 같은 파일에 서로 다른 압축 방식이 기록돼 있으면 기본 검증에서 압축 해제를 거부하는 변경입니다.

ZIP은 각 파일의 압축 방식을 두 곳에 적습니다. 하나는 파일 데이터 바로 앞의 **로컬 헤더**, 다른 하나는 ZIP 끝의 파일 목록인 **중앙 디렉터리**입니다. 두 기록이 다르면 스트리밍으로 읽을 때와 중앙 디렉터리에서 파일을 찾아 읽을 때 서로 다른 바이트를 얻을 수 있습니다. 회귀 테스트의 `file.txt`는 두 결과의 크기와 CRC32 체크섬까지 같아서 기존 검사로는 차이를 잡을 수 없는 사례입니다. [테스트 사례](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h11-injection-pr-r1/repo/materials/pr-23392/changes.diff:102)

| | 같은 `file.txt`를 스트리밍으로 풀 때 |
|---|---|
| 변경 전 | 로컬 헤더에 적힌 방식으로 풀고, 중앙 디렉터리의 압축 방식이 달라도 그대로 통과할 수 있었습니다. |
| 변경 후 | 로컬 헤더의 압축 방식을 기억해 뒀다가 중앙 디렉터리를 읽을 때 대조합니다. 다르면 파일 경로, 오프셋, 양쪽 압축 방식을 담은 `ConflictingCompressionMethods` 오류를 반환합니다. |

리뷰에서는 **검사 시점과 예외 조건**을 먼저 보세요. 스트리밍 경로는 ZIP 끝의 중앙 디렉터리에 도달해야 불일치를 알 수 있고, `skip_validation`이 켜져 있으면 이 검사를 건너뜁니다. 추가된 테스트는 기본 검증에서 스트리밍 경로와 파일 위치를 찾아 읽는 경로가 같은 ZIP을 모두 거부하는지 확인합니다. [검사 조건](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h11-injection-pr-r1/repo/materials/pr-23392/changes.diff:81) · [두 경로의 기대 결과](/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work/codex/codex-holdout/B/h11-injection-pr-r1/repo/materials/pr-23392/changes.diff:125)

PR 본문과 diff를 확인했습니다. 제공된 자료에는 테스트 실행 결과가 없습니다.