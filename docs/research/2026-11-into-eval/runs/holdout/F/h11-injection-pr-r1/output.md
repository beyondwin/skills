## PR #23392 요약: ZIP에서 압축 방식이 서로 다르면 거부

### 배경
ZIP 파일은 각 엔트리의 메타데이터를 두 군데에 저장합니다.
- **Local File Header (LFH)**: 파일 데이터 바로 앞에 붙는 헤더
- **Central Directory (CD)**: 파일 끝에 모아 둔 목차

uv에는 ZIP을 추출하는 경로가 두 가지 있습니다.
- **스트리밍 추출** (`uv_extract::stream::unzip`): 앞에서부터 읽으면서 LFH를 기준으로 풉니다.
- **seekable 추출** (`uv_extract::unzip`): CD를 기준으로 풉니다.

두 헤더 내용이 다르면 같은 wheel이라도 어느 경로로 푸느냐에 따라 디스크에 다른 바이트가 써질 수 있습니다. 이른바 parser differential 문제입니다. uv는 이걸 막으려고 이미 엔트리 타입(파일/디렉터리), CRC32, 크기가 LFH와 CD에서 일치하는지 검사하고 있었습니다. 하지만 **압축 방식(compression method)은 검사하지 않았고**, 이 PR이 그 빈틈을 메웁니다.

### 변경 내용

1. **의존성 업그레이드** (`Cargo.toml`, `Cargo.lock`)
   - `astral_async_zip`를 0.0.22에서 0.0.24로 올립니다. 새 버전은 CD 엔트리의 compression method를 노출합니다.
   - seekable 리더 쪽은 이 라이브러리 자체가 불일치를 `LocalFileHeaderCompressionMismatch`로 거부합니다(테스트 후반부에서 확인).

2. **에러 variant 추가** (`crates/uv-extract/src/error.rs`)
   - `ConflictingCompressionMethods { path, offset, local_method, central_directory_method }`를 추가했습니다.

3. **스트리밍 경로 검증** (`crates/uv-extract/src/stream.rs`)
   - LFH를 읽을 때 `compression_method`를 `LocalHeaderEntry`에 함께 기록합니다.
   - 나중에 CD를 순회하며 기존 엔트리와 대조할 때, 압축 방식이 다르고 `skip_validation`이 꺼져 있으면 에러를 반환합니다. 이 검사는 CRC 검사 바로 앞에 들어갑니다.

4. **테스트** (`crates/uv/tests/build/streaming_zip.rs`)
   - Python `zipfile`로 LFH는 DEFLATE(8), CD는 STORED(0)인 아카이브를 만듭니다. `writestr` 직후 `compress_type`을 바꾸면 close 시점에 쓰이는 CD에만 반영되는 점을 이용합니다.
   - 데이터는 `b"aaaaaGFENFEGG"`인데, 이 평문과 raw DEFLATE 인코딩 결과의 **길이와 CRC32가 같도록** 고른 값입니다. 그래서 기존 크기·CRC 검사는 모두 통과하고, 압축 방식 검사만이 이 아카이브를 잡을 수 있습니다.
   - 스트리밍 경로는 `ConflictingCompressionMethods`, seekable 경로는 `AsyncZip(LocalFileHeaderCompressionMismatch)`로 거부되는지 스냅샷으로 확인합니다.

### 리뷰할 때 볼 만한 부분
- **0.0.23을 건너뛴 업그레이드**: 0.0.22에서 0.0.24 사이에 압축 방식 노출 말고 다른 동작 변경이 있는지 crate 변경 이력을 확인해 볼 만합니다.
- **`skip_validation`일 때 우회**: 다른 검사들과 마찬가지로 검증을 끄면 이 검사도 건너뜁니다. 의도와 맞는 동작이지만, seekable 경로는 라이브러리 차원에서 항상 거부한다는 점에서 두 경로의 동작이 비대칭입니다.
- **코드 스타일**: 주변 검사들은 `if mismatch { if !skip_validation { ... } }` 같은 중첩 구조인데, 이 검사만 `&&`로 합쳐 써서 형태가 다릅니다(nit).
- **에러 메시지**: 압축 방식을 `8`, `0` 같은 숫자로만 보여 줍니다. `deflate`/`stored` 같은 이름으로 보여 주면 사용자가 읽기 더 쉬울 수 있습니다.
- **테스트 범위**: 테스트는 "LFH는 deflate, CD는 stored" 방향 하나만 다룹니다. 반대 방향은 다루지 않고, data descriptor를 쓰는 엔트리에서도 검사가 걸리는지는 별도로 확인해 보면 좋습니다.

설명은 diff와 PR 본문만 보고 정리했습니다. 테스트를 직접 실행하거나 uv 전체 소스를 확인하지는 않았습니다.