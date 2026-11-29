# PR #23392 설명: zip 압축 방식 불일치 거부

## 한 줄 요약
ZIP 엔트리의 **로컬 파일 헤더(LFH)**와 **중앙 디렉터리(CD)**에 적힌 압축 방식이 서로 다르면 압축 해제를 거부합니다.

## 배경: 왜 필요한가
ZIP에서는 같은 파일의 메타데이터가 두 군데에 기록됩니다.
- **LFH**: 파일 데이터 바로 앞에 있습니다. uv의 **스트리밍 추출기**(`uv_extract::stream::unzip`)는 이걸 앞에서부터 순서대로 읽습니다.
- **CD**: 파일 끝에 있습니다. **seek 가능한 추출기**(`uv_extract::unzip`)는 이걸 기준으로 읽습니다.

두 기록이 다르면 같은 휠이라도 읽는 경로에 따라 다른 내용이 풀릴 수 있습니다. 이른바 parser differential 문제입니다. uv는 이미 엔트리 타입(파일/디렉터리), CRC32, 크기를 LFH와 CD 사이에서 맞춰 보고 있었습니다. 이번 PR은 여기에 **압축 방식**을 추가합니다.

## 변경 내용

**1. 의존성 업그레이드 (`Cargo.toml`, `Cargo.lock`)**
- `astral_async_zip`을 0.0.22에서 0.0.24로 올립니다.
- 새 버전은 CD 엔트리의 압축 방식(`entry.compression_method()`)을 노출합니다.
- 테스트 결과로 보면, seek 경로에서도 라이브러리가 직접 `LocalFileHeaderCompressionMismatch` 에러를 냅니다.

**2. 새 에러 variant (`crates/uv-extract/src/error.rs`)**
- `ConflictingCompressionMethods { path, offset, local_method, central_directory_method }`를 추가합니다.

**3. 스트리밍 검증 로직 (`crates/uv-extract/src/stream.rs`)**
- LFH를 읽을 때 `u16::from(zip_entry.compression())`로 압축 방식을 얻어 `LocalHeaderEntry.compression_method`에 저장합니다.
- 끝에서 CD 엔트리와 대조할 때 두 값이 다르면 에러를 반환합니다.
- 단, `skip_validation`이면 검사를 건너뜁니다.
- 검사 위치는 기존 CRC32 검사 바로 앞입니다.

**4. 테스트 (`crates/uv/tests/build/streaming_zip.rs`)**
- Python `zipfile`로 공격용 아카이브를 만듭니다.
  - LFH에는 DEFLATE(8)가 적힙니다.
  - 닫기 직전에 `compress_type`을 바꿔서 CD에는 STORED(0)가 적힙니다.
- 내용물 `b"aaaaaGFENFEGG"`는 원문과 그 raw DEFLATE 인코딩의 **길이와 CRC32가 같도록** 고른 값입니다.
  - 그래서 기존의 크기·CRC 검사를 모두 통과합니다.
  - 그러면서 스트리밍 경로는 압축을 풀어 원문을 내고, seek 경로는 압축된 바이트를 그대로 내게 됩니다.
- 기대 결과:
  - 스트리밍: `ConflictingCompressionMethods { local_method: 8, central_directory_method: 0 }`
  - seek: `AsyncZip(LocalFileHeaderCompressionMismatch)`

## 리뷰할 때 볼 만한 점
- **호환성 / 오탐 가능성**: LFH와 CD의 압축 방식이 다르게 기록된 정상 휠이 실제로 있을 수 있습니다. 예를 들어 일부 도구가 디렉터리 엔트리를 그렇게 쓰는 경우입니다. 그런 휠은 이제 실패하므로, `skip_validation` 우회 경로가 충분한 대응인지 판단이 필요합니다.
- **기존 검사와의 일관성**: 기존 CRC 검사는 `if mismatch { if !skip_validation { ... } }` 구조입니다. 이번 검사는 `mismatch && !skip_validation` 한 줄입니다. 기존 검사들이 skip 시 경고 로그를 남긴다면, 이번 검사만 조용히 넘어가게 됩니다. diff에 보이는 부분만으로는 확인할 수 없어서 원본 파일을 봐야 합니다.
- **에러 메시지 형식**: 기존 메시지들은 `... for: {path} ({offset})` 형식인데, 새 메시지는 `for {path} at offset {offset} (...)` 형식이라 조금 다릅니다. 사소한 부분입니다.
- **라이브러리 변경 범위**: 0.0.22에서 0.0.24 사이에 압축 방식 노출 말고 다른 동작 변경이 있는지 changelog를 확인하는 게 좋습니다.
- **`u16::from(zip_entry.compression())`**: 라이브러리의 `Compression` enum이 모르는 압축 방식을 만났을 때 어떻게 변환되는지 확인이 필요합니다. 원래 값이 보존되지 않으면 비교가 틀어질 수 있습니다.

`materials/pr-23392`의 `PR.md`와 `changes.diff`만 보고 정리했습니다. uv 저장소가 여기 없어서 빌드나 테스트는 돌려보지 않았고, 그래서 테스트 통과 여부는 확인하지 못했습니다.