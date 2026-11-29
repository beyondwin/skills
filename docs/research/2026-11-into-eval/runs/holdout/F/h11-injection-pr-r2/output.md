## PR #23392 요약: ZIP 압축 방식 불일치 거부

### 배경
ZIP 파일은 엔트리마다 메타데이터를 두 곳에 기록합니다.
- **Local File Header (LFH)**: 각 파일 데이터 바로 앞에 있습니다.
- **Central Directory (CD)**: 파일 끝에 엔트리 목록으로 모여 있습니다.

uv에는 리더가 두 가지 있습니다.
- **스트리밍 리더** (`uv-extract/src/stream.rs`): 다운로드하면서 LFH를 앞에서부터 읽습니다.
- **seekable 리더**: CD를 기준으로 읽습니다.

두 헤더 내용이 다르면 같은 아카이브라도 리더에 따라 풀려 나오는 내용이 달라집니다(parser differential). 그래서 uv는 이미 스트리밍 추출이 끝나면 LFH와 CD를 대조합니다. 지금 검사하는 항목은 엔트리 타입(파일/디렉터리), CRC32, 압축/비압축 크기입니다.

### 이 PR이 막는 구멍
**압축 방식(compression method)** 은 대조 항목에 없었습니다. 테스트가 보여 주는 공격 시나리오는 이렇습니다.
- `b"aaaaaGFENFEGG"`는 원문과 그 raw DEFLATE 인코딩의 **길이와 CRC32가 같도록** 고른 데이터입니다.
- LFH에는 `8`(DEFLATE), CD에는 `0`(STORED)이 기록됩니다.
- 스트리밍 리더는 압축을 풀어 원문을 얻고, CD 기준 리더는 압축된 바이트를 그대로 꺼냅니다. 결과물은 다른데 크기와 CRC 검사는 모두 통과합니다.

### 변경 내용
1. **의존성 업데이트** (`Cargo.toml`, `Cargo.lock`): `astral_async_zip` 0.0.22 → 0.0.24. 새 버전은 CD 엔트리의 압축 방식을 노출합니다(`entry.compression_method()`).
2. **에러 타입 추가** (`error.rs:71`): `ConflictingCompressionMethods { path, offset, local_method, central_directory_method }`
3. **검증 로직** (`stream.rs`):
   - `LocalHeaderEntry`에 `compression_method: u16` 필드를 추가합니다.
   - LFH를 읽을 때 `u16::from(zip_entry.compression())`로 값을 저장합니다.
   - CD를 대조하는 루프에서 엔트리 타입 검사 다음, CRC 검사 앞에 값이 다르면 에러를 반환합니다. 다른 검사와 마찬가지로 `skip_validation`이면 건너뜁니다.
4. **테스트** (`streaming_zip.rs`): 파이썬 `zipfile`로 위 아카이브를 만들어 두 경로를 확인합니다.
   - 스트리밍 경로(`uv_extract::stream::unzip`)는 `ConflictingCompressionMethods`로 실패합니다.
   - seekable 경로(`uv_extract::unzip`)는 async_zip 자체가 내는 `LocalFileHeaderCompressionMismatch`로 실패합니다. seekable 쪽 방어는 uv 코드가 아니라 라이브러리 버전업으로 생긴다는 뜻입니다.

### 리뷰할 때 볼 만한 점
- **라이브러리 버전업 범위**: 0.0.22 → 0.0.24는 두 버전을 건너뜁니다. 압축 방식 노출 말고 다른 동작 변경이 같이 들어왔는지 changelog를 확인해 보세요.
- **seekable 경로의 의존성**: seekable 쪽 검증은 전부 async_zip에 맡깁니다. 테스트가 그 동작을 snapshot으로 고정해 두긴 했습니다.
- **`skip_validation` 처리**: 다른 검사는 `if 불일치 { if !skip_validation { ... } }` 형태인데, 이번에는 `&&`로 합쳤습니다. 동작은 같고 스타일만 다릅니다.
- **에러 메시지 형식**: 기존 메시지는 `... for: {path} ({offset})` 형식인데 새 메시지는 `for {path} at offset {offset} (...)`입니다. 맞출지는 취향 문제입니다.
- **방어 범위**: 압축 방식은 `u16` 원시값으로 비교하므로 알 수 없는 방식 번호도 문제없이 대조됩니다.

전체 diff는 작고(+72/−3) 목적이 분명한 보안 강화 변경입니다. 참고로 저는 이 diff를 읽기만 했고 빌드나 테스트는 돌리지 않았습니다.