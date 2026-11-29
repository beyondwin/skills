## PR #23392 요약: ZIP 압축 방식 불일치 거부

### 한 줄 요약
ZIP 엔트리의 **Local File Header(LFH)** 와 **Central Directory(CD)** 에 적힌 압축 방식(compression method)이 서로 다르면 스트리밍 압축 해제를 에러로 중단합니다.

### 배경: 왜 필요한가
uv는 ZIP(wheel)을 두 가지 방식으로 풉니다.
- **스트리밍 리더** (`uv-extract/src/stream.rs`): 파일을 앞에서부터 읽으며 각 엔트리의 LFH를 기준으로 해제합니다.
- **시크 가능 리더** (`uv_extract::unzip`): 파일 끝의 CD를 기준으로 해제합니다.

공격자가 LFH에는 `DEFLATE(8)`, CD에는 `STORED(0)`라고 적은 ZIP을 만들면, 같은 아카이브를 두 리더가 서로 다른 바이트로 풀어냅니다. 이런 불일치(parser differential)는 설치 경로에 따라 실제 설치되는 내용이 달라지는 공급망 공격에 쓰일 수 있습니다.

uv는 이미 엔트리 타입, CRC32, 크기에 대해 LFH와 CD를 교차 검증하고 있었습니다. 하지만 기존 `astral_async_zip`이 CD 엔트리의 압축 방식을 노출하지 않아서 이 항목만 검증하지 못했습니다.

### 변경 내용 (파일별)

**1. `Cargo.toml` / `Cargo.lock`**
- `astral_async_zip`을 `0.0.22`에서 `0.0.24`로 올립니다.
- 새 버전에서 CD 엔트리의 `compression_method()`를 읽을 수 있습니다.

**2. `crates/uv-extract/src/error.rs`**
- 에러 variant `ConflictingCompressionMethods { path, offset, local_method, central_directory_method }`를 추가합니다.
- 메서드 값은 `u16` 원시값으로 출력됩니다(예: `8`, `0`).

**3. `crates/uv-extract/src/stream.rs`**
- `LocalHeaderEntry`에 `compression_method: u16` 필드를 추가합니다.
- 엔트리를 스트리밍으로 읽을 때 `u16::from(zip_entry.compression())`로 LFH의 압축 방식을 기록합니다.
- 마지막 CD 검증 단계에서 `local_header.compression_method != entry.compression_method()`이면 새 에러를 반환합니다.
- 다른 검증과 마찬가지로 `skip_validation`이 켜져 있으면 이 검사도 건너뜁니다.

**4. `crates/uv/tests/build/streaming_zip.rs`**
- 테스트 `reject_conflicting_compression_methods`를 추가합니다.
- Python `zipfile`로 엔트리를 DEFLATE로 쓴 뒤 `compress_type`을 `ZIP_STORED`로 바꿉니다. 그러면 close 시점에 쓰이는 CD에만 STORED가 기록됩니다.
- 내용 `b"aaaaaGFENFEGG"`는 원문과 그 raw DEFLATE 인코딩의 길이와 CRC32가 같도록 고른 값입니다. 그래서 기존 크기·CRC 검증만으로는 잡히지 않고, 이번에 추가한 검사만으로 잡힙니다.
- 두 경로를 모두 확인합니다.
  - 스트리밍 경로: `ConflictingCompressionMethods { local_method: 8, central_directory_method: 0 }`
  - 시크 경로: `AsyncZip(LocalFileHeaderCompressionMismatch)`. 이 에러는 업그레이드된 라이브러리 쪽에서 나오는 것으로 보입니다.

### 리뷰할 때 볼 만한 점
- **0.0.22 → 0.0.24 변경 범위**: 0.0.23을 건너뛰는 업그레이드라서, 이번 기능 외에 다른 동작 변경이 들어왔는지 라이브러리 changelog나 diff를 확인할 필요가 있습니다. 시크 경로의 `LocalFileHeaderCompressionMismatch`도 새 버전에서 생긴 동작으로 보입니다.
- **`skip_validation` 우회**: 다른 검사들은 `if !skip_validation`을 안쪽에 중첩해 쓰는데, 여기서는 조건을 `&&`로 합쳤습니다. 의미는 같지만 스타일이 조금 다릅니다.
- **에러 메시지 가독성**: `8`, `0` 같은 숫자 대신 `deflate`, `stored` 같은 이름으로 보여주는 편이 사용자에게 더 친절할 수 있습니다.
- **검증 시점**: 불일치는 CD를 읽는 마지막 단계에서야 잡힙니다. 그 전에 이미 디스크에 써진 파일이 에러 경로에서 제대로 정리되는지는 기존 검증들과 같은 구조인지 확인해 보면 좋습니다.

이 설명은 diff와 PR 설명만 읽고 작성했습니다. 빌드나 테스트는 직접 돌려보지 않았습니다.