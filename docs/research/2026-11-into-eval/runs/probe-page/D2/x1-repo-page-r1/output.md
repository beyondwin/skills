[채팅 답]
저장소 루트에 `repo-map.html`을 만들었습니다. 외부 리소스 없이 그 파일 하나로 열립니다. 그림은 직접 그린 SVG와 CSS입니다.

**결론:** `query()`는 얇은 껍데기입니다. 실제 일은 세 곳이 나눠 맡습니다.
- `InternalClient`가 `SubprocessCLITransport`로 claude CLI를 자식 프로세스로 띄웁니다.
- `Query`가 그 프로세스의 stdin/stdout 위에서 한 줄에 JSON 하나씩 주고받는 제어 프로토콜(NDJSON)을 처리합니다. 처음의 `initialize` 요청과, 권한 확인·훅·SDK MCP처럼 CLI가 SDK에 되묻는 요청이 여기서 오갑니다.
- `parse_message`가 일반 메시지를 타입이 붙은 `Message`로 바꿔 `yield`합니다.

문자열 프롬프트를 넘겨도 내부는 항상 스트리밍 모드입니다.

**페이지 구성**
1. **저장소 지도:** 공개 API → `_internal/` → `transport/` → 번들 CLI 순서의 층 구조입니다. `query()`가 지나가는 파일은 주황 테두리로 표시했고, 파일마다 줄 수를 붙였습니다.
2. **`query()` 시퀀스 다이어그램:** 준비 → CLI 프로세스 기동 → initialize 핸드셰이크 → 대화 → 종료의 5단계, 22개 화살표입니다. 화살표마다 `file:line`을 달았습니다. CLI 명령줄과 환경변수 뼈대, "왜 항상 스트리밍인가"와 "왜 `close()`를 shield로 감싸나" 설명을 함께 넣었습니다.
3. **읽기 루프 분기:** stdout 한 줄이 `type`에 따라 5갈래로 나뉘는 그림입니다. 에러가 나면 `ProcessError`가 `ResultError`로 바뀌는 경로도 담았습니다.
4. **stdin을 닫는 시점:** hooks, `can_use_tool`, SDK MCP 서버 중 하나라도 있으면 stdin을 run이 끝날 때까지 열어 둡니다. 이 조건과 대기 상한(기본 600000ms)을 정리했습니다.

**판단:** 놓치기 쉬운 점이 두 가지 있습니다.
- custom `transport`를 넘기면 model, cwd, permission_mode처럼 명령줄 플래그로 바뀌는 옵션이 적용되지 않습니다(`query.py:63-70`).
- 코드에 적힌 한계가 있습니다. session state를 보고하지 않는 CLI에 `AsyncIterable` 프롬프트를 쓰면, 뒤 턴의 제어 요청이 이미 닫힌 stdin을 만날 수 있습니다(`_internal/query.py:1129-1133`).

**확인 못 한 것:** 렌더링 결과는 눈으로 보지 못했습니다. headless Chrome 스크린샷이 샌드박스에 막혔습니다. HTML 파싱은 통과했지만 SVG 라벨 일부가 좁은 칸에서 옆 세로선에 겹칠 수 있습니다. 직접 열려면 `open repo-map.html`을 실행하세요.

**읽은 범위:** `query.py`, `_internal/client.py`, `_internal/query.py`, `transport/__init__.py`, `transport/subprocess_cli.py`(관련 구간), `message_parser.py`(분기 부분), `types.py:2383-2425`, `client.py:200-225`, `CLAUDE.md`를 읽었습니다. 세션 저장 계열(`sessions.py`, `session_*`), `sdk_mcp_bridge.py` 내부, 테스트 본문은 이름과 줄 수만 확인했습니다. 페이지 하단에도 같은 범위를 적었습니다.

파일은 아직 커밋하지 않았습니다(`git status`: untracked).

[작성한 HTML 파일 repo-map.html 원문]
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-agent-sdk-python · 저장소 지도와 query() 흐름</title>
<style>
:root{
  --ink:#111827; --sub:#4b5563; --line:#e5e7eb; --bg:#fafaf9;
  --pub:#2563eb; --int:#7c3aed; --tr:#0d9488; --cli:#ea580c; --aux:#64748b; --warn:#b45309;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", "Segoe UI", sans-serif;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 var(--sans)}
main{max-width:1080px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:26px;margin:0 0 4px}
h2{font-size:19px;margin:44px 0 10px;padding-top:8px;border-top:1px solid var(--line)}
.meta{color:var(--sub);font-size:13px}
code,.mono{font-family:var(--mono);font-size:.88em}
.badge{display:inline-block;font:12px var(--mono);padding:2px 8px;border-radius:999px;background:#eef2ff;color:#3730a3;margin-right:6px}
.tldr{background:#fff;border:1px solid var(--line);border-left:5px solid var(--pub);border-radius:10px;padding:14px 18px;margin:18px 0}
.tldr p{margin:4px 0}
.cap{color:var(--sub);font-size:13px;margin:6px 0 14px}
.why{background:#fff;border:1px dashed #cbd5e1;border-radius:10px;padding:10px 14px;font-size:14px;margin:12px 0}
.why b{color:var(--int)}
.ref{font:12px var(--mono);color:#6b7280}

/* ---------- Fig 1: repo map ---------- */
.map{display:grid;grid-template-columns:2.2fr 1fr;gap:16px}
.pkg{background:#fff;border:2px solid #cbd5e1;border-radius:14px;padding:12px 14px}
.pkg>.t{font:600 14px var(--mono);margin-bottom:8px}
.layer{border-radius:10px;padding:10px;margin:8px 0;position:relative}
.layer>.lt{font-size:12px;font-weight:700;letter-spacing:.02em;margin-bottom:6px}
.l-pub{background:#eff6ff;border:1px solid #bfdbfe}.l-pub>.lt{color:var(--pub)}
.l-int{background:#f5f3ff;border:1px solid #ddd6fe}.l-int>.lt{color:var(--int)}
.l-tr{background:#f0fdfa;border:1px solid #99f6e4}.l-tr>.lt{color:var(--tr)}
.l-aux{background:#f8fafc;border:1px solid #e2e8f0}.l-aux>.lt{color:var(--aux)}
.files{display:flex;flex-wrap:wrap;gap:6px}
.f{background:#fff;border:1px solid #d1d5db;border-radius:8px;padding:5px 8px;font-size:12.5px;line-height:1.35}
.f b{font:600 12.5px var(--mono)}
.f small{display:block;color:var(--sub);font-size:11.5px}
.f.hot{border:2px solid var(--cli);box-shadow:0 0 0 3px #ffedd5}
.f.dim{opacity:.7}
.down{text-align:center;color:var(--cli);font-size:12px;font-weight:700;margin:-2px 0}
.cli{background:#fff7ed;border:2px solid var(--cli);border-radius:12px;padding:10px 12px;margin-top:8px;font-size:13px}
.cli b{color:var(--cli)}
.side .box{background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin-bottom:10px;font-size:13px}
.side .box b{font-family:var(--mono)}
.legend{font-size:12.5px;color:var(--sub);margin-top:8px}
.legend span{display:inline-block;width:12px;height:12px;border:2px solid var(--cli);border-radius:3px;vertical-align:-2px;margin-right:4px}

/* ---------- Fig 2: sequence ---------- */
.seqwrap{background:#fff;border:1px solid var(--line);border-radius:12px;padding:8px;overflow-x:auto}
svg.seq{width:100%;min-width:900px;height:auto;display:block;font-family:var(--sans)}
svg .lh{font-size:14px;font-weight:700}
svg .ls{font-size:11px;fill:#6b7280;font-family:var(--mono)}
svg .ph{font-size:12px;font-weight:700;fill:#374151}
svg .al{font-size:12.5px;font-weight:600;paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}
svg .ar{font-size:10.5px;fill:#6b7280;font-family:var(--mono);paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}
svg .nt{font-size:12px;font-weight:700;fill:#1f2937}
svg .ns{font-size:10.5px;fill:#6b7280;font-family:var(--mono)}
.keys{font-size:12.5px;color:var(--sub);margin:8px 4px 0}
.keys i{display:inline-block;width:26px;border-top:2px solid #374151;vertical-align:middle;margin:0 4px 0 10px}
.keys i.d{border-top-style:dashed}
.keys i.o{border-top:2px dashed var(--warn)}
.cmd{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:12px 14px;font:12.5px/1.7 var(--mono);overflow-x:auto;margin-top:12px}
.cmd .c{color:#94a3b8}
.cmd .k{color:#fdba74}

/* ---------- Fig 3: routing ---------- */
.src{background:#fff;border:2px solid var(--int);border-radius:12px;padding:10px 14px;text-align:center;font-size:14px}
.fan{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-top:22px;position:relative}
.fan:before{content:"";position:absolute;top:-14px;left:10%;right:10%;border-top:2px solid #a78bfa}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px;font-size:12.5px;position:relative}
.card:before{content:"";position:absolute;top:-16px;left:50%;height:14px;border-left:2px solid #a78bfa}
.card h4{margin:0 0 6px;font:700 12.5px var(--mono);padding:3px 6px;border-radius:6px;display:inline-block}
.card p{margin:4px 0}
.card .hid{display:inline-block;font-size:11px;background:#f1f5f9;color:#475569;border-radius:4px;padding:0 5px;margin-top:4px}
.c1 h4{background:#ede9fe;color:#5b21b6}
.c2 h4{background:#ffedd5;color:#9a3412}
.c3 h4{background:#fee2e2;color:#991b1b}
.c4 h4{background:#e0f2fe;color:#075985}
.c5{border:2px solid var(--pub)} .c5 h4{background:#dbeafe;color:#1e40af}
.sub3{margin:8px 0 0;padding-left:16px}
.sub3 li{margin:2px 0}
.chain{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:14px;justify-content:flex-end}
.chain .n{background:#fff;border:1px solid #bfdbfe;border-radius:8px;padding:6px 10px;font-size:12.5px}
.chain .arr{color:var(--pub);font-weight:700}
.err{margin-top:12px;background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:10px 14px;font-size:13px}

/* ---------- Fig 4: stdin close ---------- */
.flow{display:grid;grid-template-columns:1fr 1.6fr;gap:14px;align-items:start}
.q{background:#fff;border:2px solid var(--int);border-radius:12px;padding:12px;font-size:13.5px;grid-column:1/3;text-align:center}
.no,.yes{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px;font-size:13px}
.no h4,.yes h4{margin:0 0 6px;font-size:13.5px}
.no h4{color:#047857}.yes h4{color:var(--warn)}
.yes ol{margin:6px 0 0;padding-left:18px}.yes li{margin:4px 0}
.end{grid-column:1/3;text-align:center;background:#f0fdfa;border:2px solid var(--tr);border-radius:12px;padding:8px;font-size:13.5px}

.judge li{margin:6px 0}
.scope{font-size:13px;color:var(--sub);background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 14px}
@media (max-width:820px){.map{grid-template-columns:1fr}.fan{grid-template-columns:1fr 1fr}.fan:before,.card:before{display:none}.flow{grid-template-columns:1fr}.q,.end{grid-column:1}}
</style>
</head>
<body>
<main>

<h1>claude-agent-sdk-python: 저장소 지도와 <code>query()</code> 흐름</h1>
<div class="meta">
  <span class="badge">SDK 0.2.189</span><span class="badge">번들 CLI 2.1.332</span>
  출처: <code>materials/claude-agent-sdk-python</code> (<span class="ref">_version.py:3 · _cli_version.py:3 · pyproject.toml:7</span>)
</div>

<div class="tldr">
  <p><b>결론.</b> <code>query()</code>는 얇은 껍데기입니다. 실제 일은 세 층이 나눠 맡습니다.</p>
  <p>① <code>InternalClient</code>가 <code>SubprocessCLITransport</code>로 <b>claude CLI를 자식 프로세스로 띄웁니다.</b>
     ② <code>Query</code>가 그 stdin/stdout 위에서 <b>줄 단위 JSON(NDJSON) 제어 프로토콜</b>을 돌립니다. initialize 핸드셰이크, 권한·훅·SDK MCP 콜백 응답이 여기서 처리됩니다.
     ③ 일반 메시지는 <code>parse_message</code>를 거쳐 타입이 붙은 <code>Message</code>로 바뀌고, 사용자 쪽으로 <code>yield</code>됩니다.</p>
  <p>문자열 프롬프트를 넘겨도 내부는 항상 스트리밍 모드입니다(<code>--input-format stream-json</code>).</p>
</div>

<!-- ================= Fig 1 ================= -->
<h2>그림 1. 저장소 지도: 누가 무엇을 맡나</h2>
<p class="cap">주황 테두리는 <code>query()</code> 한 번이 실제로 지나가는 파일입니다. 괄호 안 숫자는 줄 수입니다.</p>

<div class="map">
  <div class="pkg">
    <div class="t">src/claude_agent_sdk/</div>

    <div class="layer l-pub">
      <div class="lt">공개 API: 사용자가 import 하는 것</div>
      <div class="files">
        <div class="f hot"><b>query.py</b> (132)<small><code>query()</code>: 단방향·일회성 호출</small></div>
        <div class="f"><b>client.py</b> (631)<small><code>ClaudeSDKClient</code>: 양방향 대화·interrupt</small></div>
        <div class="f hot"><b>types.py</b> (3024)<small><code>ClaudeAgentOptions</code>, Message 타입, 권한·훅 타입</small></div>
        <div class="f"><b>__init__.py</b> (824)<small><code>tool</code> :277 · <code>create_sdk_mcp_server</code> :517</small></div>
        <div class="f"><b>_errors.py</b> (134)<small><code>ProcessError</code> · <code>ResultError</code> · <code>CLINotFoundError</code></small></div>
      </div>
    </div>
    <div class="down">▼ query() → InternalClient.process_query()</div>

    <div class="layer l-int">
      <div class="lt">_internal/: 오케스트레이션과 제어 프로토콜</div>
      <div class="files">
        <div class="f hot"><b>client.py</b> (211)<small><code>InternalClient</code>: 조립·수명 관리</small></div>
        <div class="f hot"><b>query.py</b> (1283)<small><code>Query</code>: 읽기 루프, control_request/response, stdin 닫는 시점</small></div>
        <div class="f hot"><b>message_parser.py</b> (401)<small>dict → <code>AssistantMessage</code>, <code>ResultMessage</code> …</small></div>
        <div class="f"><b>sdk_mcp_bridge.py</b> (384)<small>같은 프로세스 안의 MCP 서버 연결</small></div>
        <div class="f"><b>_task_compat.py</b> (188)<small><code>spawn_detached</code>: asyncio/trio 공통 태스크</small></div>
      </div>
    </div>
    <div class="down">▼ Transport 인터페이스</div>

    <div class="layer l-tr">
      <div class="lt">_internal/transport/: 바이트 입출력</div>
      <div class="files">
        <div class="f"><b>__init__.py</b> (87)<small><code>Transport</code> ABC: connect · write · read_messages · end_input · close · is_ready</small></div>
        <div class="f hot"><b>subprocess_cli.py</b> (1193)<small>CLI 찾기, 명령줄·env 조립, 프로세스 기동·종료</small></div>
      </div>
    </div>

    <div class="layer l-aux">
      <div class="lt">세션 저장 계열 (이번에 읽지 않음, 이름과 연결만 확인)</div>
      <div class="files">
        <div class="f dim"><b>sessions.py</b> (2252)</div>
        <div class="f dim"><b>session_mutations.py</b> (962)</div>
        <div class="f dim"><b>session_resume.py</b> (623)<small>resume 시 store → 임시 CLAUDE_CONFIG_DIR</small></div>
        <div class="f dim"><b>transcript_mirror_batcher.py</b> (219)</div>
        <div class="f dim"><b>session_store / _import / _summary / _validation</b></div>
        <div class="f dim"><b>testing/</b><small>SessionStore 적합성 테스트</small></div>
      </div>
    </div>

    <div class="cli">
      <b>_bundled/</b>: 저장소에는 <code>.gitignore</code>만 있습니다. 휠을 빌드할 때 <code>scripts/build_wheel.py</code>가 <code>_bundled/claude</code>(Windows는 <code>claude.exe</code>)를 넣습니다(<span class="ref">build_wheel.py:480-481</span>).
      <code>_find_cli</code>는 이 번들 바이너리를 먼저 쓰고, 없으면 <code>PATH</code>의 <code>claude</code>를 찾습니다(<span class="ref">subprocess_cli.py:272-292</span>).
    </div>
  </div>

  <div class="side">
    <div class="box"><b>tests/</b><br>단위 테스트. <code>test_query.py</code>, <code>test_transport.py</code>, <code>test_message_parser.py</code> 등 40여 개입니다.</div>
    <div class="box"><b>e2e-tests/</b><br>실제 CLI를 띄우는 테스트입니다. 훅, 권한, SDK MCP, structured output 등을 다룹니다.</div>
    <div class="box"><b>examples/</b><br><code>quick_start.py</code>, <code>hooks.py</code>, <code>mcp_calculator.py</code>, <code>tool_permission_callback.py</code>, <code>session_stores/</code>(Postgres·Redis·S3) 등이 있습니다.</div>
    <div class="box"><b>scripts/</b><br><code>build_wheel.py</code>, <code>download_cli.py</code>, <code>update_cli_version.py</code>: 번들 CLI를 받아 휠에 넣는 스크립트입니다.</div>
    <div class="box"><b>.github/workflows/</b><br>test, lint, build-and-publish, changelog 등이 있습니다. Claude를 부르는 job에는 방화벽 러너와 <code>--permission-mode auto</code> 규칙이 걸려 있습니다(<span class="ref">CLAUDE.md:29-77</span>).</div>
    <div class="legend"><span></span> query() 경로에 있는 파일</div>
  </div>
</div>

<!-- ================= Fig 2 ================= -->
<h2>그림 2. <code>query(prompt="…")</code> 한 번의 시퀀스</h2>
<p class="cap">문자열 프롬프트 기준입니다. 위에서 아래로 시간이 흐르고, 화살표 아래 회색 글씨가 코드 위치입니다. <code>client.py</code>는 <code>_internal/client.py</code>를 뜻합니다.</p>
<div class="seqwrap">
<svg class="seq" viewBox="0 0 1010 1358" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="query() 호출 시퀀스">
<defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#374151"/></marker>
<marker id="ahv" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#b45309"/></marker>
</defs>
<rect x="0" y="84" width="1010" height="180" fill="#f3f4f6"/>
<text x="8" y="103" class="ph">A. 준비</text>
<rect x="0" y="264" width="1010" height="180" fill="#ecfdf5"/>
<text x="8" y="283" class="ph">B. CLI 프로세스 기동</text>
<rect x="0" y="444" width="1010" height="230" fill="#f5f3ff"/>
<text x="8" y="463" class="ph">C. 초기화 핸드셰이크</text>
<rect x="0" y="674" width="1010" height="380" fill="#eff6ff"/>
<text x="8" y="693" class="ph">D. 대화</text>
<rect x="0" y="1054" width="1010" height="280" fill="#fff7ed"/>
<text x="8" y="1073" class="ph">E. 종료</text>
<line x1="95" y1="70" x2="95" y2="1348" stroke="#6b7280" stroke-width="1.4" stroke-dasharray="5 5" opacity="0.55"/>
<rect x="3" y="12" width="184" height="54" rx="8" fill="#fff" stroke="#6b7280" stroke-width="2"/>
<text x="95" y="35" text-anchor="middle" class="lh" fill="#6b7280">사용자 코드</text>
<text x="95" y="54" text-anchor="middle" class="ls">async for m in query(...)</text>
<line x1="300" y1="70" x2="300" y2="1348" stroke="#2563eb" stroke-width="1.4" stroke-dasharray="5 5" opacity="0.55"/>
<rect x="208" y="12" width="184" height="54" rx="8" fill="#fff" stroke="#2563eb" stroke-width="2"/>
<text x="300" y="35" text-anchor="middle" class="lh" fill="#2563eb">query() · InternalClient</text>
<text x="300" y="54" text-anchor="middle" class="ls">query.py · _internal/client.py</text>
<line x1="505" y1="70" x2="505" y2="1348" stroke="#7c3aed" stroke-width="1.4" stroke-dasharray="5 5" opacity="0.55"/>
<rect x="413" y="12" width="184" height="54" rx="8" fill="#fff" stroke="#7c3aed" stroke-width="2"/>
<text x="505" y="35" text-anchor="middle" class="lh" fill="#7c3aed">Query</text>
<text x="505" y="54" text-anchor="middle" class="ls">_internal/query.py</text>
<line x1="710" y1="70" x2="710" y2="1348" stroke="#0d9488" stroke-width="1.4" stroke-dasharray="5 5" opacity="0.55"/>
<rect x="618" y="12" width="184" height="54" rx="8" fill="#fff" stroke="#0d9488" stroke-width="2"/>
<text x="710" y="35" text-anchor="middle" class="lh" fill="#0d9488">SubprocessCLITransport</text>
<text x="710" y="54" text-anchor="middle" class="ls">transport/subprocess_cli.py</text>
<line x1="915" y1="70" x2="915" y2="1348" stroke="#ea580c" stroke-width="1.4" stroke-dasharray="5 5" opacity="0.55"/>
<rect x="823" y="12" width="184" height="54" rx="8" fill="#fff" stroke="#ea580c" stroke-width="2"/>
<text x="915" y="35" text-anchor="middle" class="lh" fill="#ea580c">claude CLI 프로세스</text>
<text x="915" y="54" text-anchor="middle" class="ls">stdin ⇄ stdout (NDJSON)</text>
<line x1="98" y1="139.0" x2="297" y2="139.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="197.5" y="132.0" text-anchor="middle" class="al" fill="#374151">query(prompt=..., options=...)</text>
<text x="197.5" y="154.0" text-anchor="middle" class="ar">query.py:11 · options 없으면 ClaudeAgentOptions() :124</text>
<rect x="169.0" y="169.0" width="262" height="40" rx="6" fill="#fffbea" stroke="#2563eb" stroke-width="1.2"/>
<text x="300" y="186.0" text-anchor="middle" class="nt">옵션 검증 · resume 준비</text>
<text x="300" y="202.0" text-anchor="middle" class="ns">client.py:44 · :51 (store 있을 때만)</text>
<rect x="169.0" y="219.0" width="262" height="40" rx="6" fill="#fffbea" stroke="#2563eb" stroke-width="1.2"/>
<text x="300" y="236.0" text-anchor="middle" class="nt">_configure_can_use_tool</text>
<text x="300" y="252.0" text-anchor="middle" class="ns">prompt tool → &quot;stdio&quot; · types.py:2406</text>
<line x1="303" y1="319.0" x2="707" y2="319.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="505.0" y="312.0" text-anchor="middle" class="al" fill="#374151">SubprocessCLITransport(prompt, options).connect()</text>
<text x="505.0" y="334.0" text-anchor="middle" class="ar">_internal/client.py:92, :98</text>
<rect x="579.0" y="349.0" width="262" height="40" rx="6" fill="#fffbea" stroke="#0d9488" stroke-width="1.2"/>
<text x="710" y="366.0" text-anchor="middle" class="nt">_find_cli → _build_command</text>
<text x="710" y="382.0" text-anchor="middle" class="ns">_bundled/claude → PATH · :272, :519</text>
<line x1="713" y1="419.0" x2="912" y2="419.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="812.5" y="412.0" text-anchor="middle" class="al" fill="#374151">anyio.open_process(cmd, stdin/stdout=PIPE)</text>
<text x="812.5" y="434.0" text-anchor="middle" class="ar">subprocess_cli.py:828</text>
<line x1="303" y1="499.0" x2="502" y2="499.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="402.5" y="492.0" text-anchor="middle" class="al" fill="#374151">Query(is_streaming_mode=True)</text>
<text x="402.5" y="514.0" text-anchor="middle" class="ar">client.py:140</text>
<rect x="374.0" y="529.0" width="262" height="40" rx="6" fill="#fffbea" stroke="#7c3aed" stroke-width="1.2"/>
<text x="505" y="546.0" text-anchor="middle" class="nt">start(): _read_messages 백그라운드</text>
<text x="505" y="562.0" text-anchor="middle" class="ns">query.py:419 → :442</text>
<line x1="508" y1="599.0" x2="912" y2="599.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="710.0" y="592.0" text-anchor="middle" class="al" fill="#374151">control_request {subtype:&quot;initialize&quot;, hooks, agents…}</text>
<text x="710.0" y="614.0" text-anchor="middle" class="ar">initialize() query.py:339 → _send_control_request :761</text>
<line x1="912" y1="649.0" x2="508" y2="649.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="710.0" y="642.0" text-anchor="middle" class="al" fill="#374151">control_response (request_id 일치 → Event.set)</text>
<text x="710.0" y="664.0" text-anchor="middle" class="ar">query.py:452 · 대기 상한 ≥60s client.py:132-135</text>
<line x1="303" y1="729.0" x2="912" y2="729.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="607.5" y="722.0" text-anchor="middle" class="al" fill="#374151">write {&quot;type&quot;:&quot;user&quot;, &quot;message&quot;:{role, content}}</text>
<text x="607.5" y="744.0" text-anchor="middle" class="ar">client.py:181-197 (str) · AsyncIterable이면 stream_input :201</text>
<rect x="169.0" y="759.0" width="262" height="40" rx="6" fill="#fffbea" stroke="#2563eb" stroke-width="1.2"/>
<text x="300" y="776.0" text-anchor="middle" class="nt">spawn wait_for_result_and_end_input</text>
<text x="300" y="792.0" text-anchor="middle" class="ns">client.py:198 · 그림 4</text>
<line x1="912" y1="829.0" x2="508" y2="829.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="710.0" y="822.0" text-anchor="middle" class="al" fill="#374151">stdout 한 줄씩: system · assistant · stream_event …</text>
<text x="710.0" y="844.0" text-anchor="middle" class="ar">transport.read_messages() subprocess_cli.py:1056</text>
<line x1="912" y1="879.0" x2="508" y2="879.0" stroke="#b45309" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ahv)"/>
<text x="710.0" y="872.0" text-anchor="middle" class="al" fill="#b45309">(선택) control_request: can_use_tool · hook_callback · mcp_message</text>
<text x="710.0" y="894.0" text-anchor="middle" class="ar">query.py:466 → _handle_control_request :631</text>
<line x1="508" y1="929.0" x2="912" y2="929.0" stroke="#b45309" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ahv)"/>
<text x="710.0" y="922.0" text-anchor="middle" class="al" fill="#b45309">control_response {behavior: allow|deny …}</text>
<text x="710.0" y="944.0" text-anchor="middle" class="ar">query.py:735-759 (transport.write)</text>
<line x1="502" y1="979.0" x2="303" y2="979.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="402.5" y="972.0" text-anchor="middle" class="al" fill="#374151">memory stream (버퍼 100)</text>
<text x="402.5" y="994.0" text-anchor="middle" class="ar">query.py:259, :560</text>
<line x1="297" y1="1029.0" x2="98" y2="1029.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="197.5" y="1022.0" text-anchor="middle" class="al" fill="#374151">yield parse_message(data)</text>
<text x="197.5" y="1044.0" text-anchor="middle" class="ar">client.py:204-207 · message_parser.py:50</text>
<line x1="912" y1="1109.0" x2="508" y2="1109.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="710.0" y="1102.0" text-anchor="middle" class="al" fill="#374151">result 프레임</text>
<text x="710.0" y="1124.0" text-anchor="middle" class="ar">query.py:509 → _maybe_end_run → _run_ended_event</text>
<line x1="508" y1="1159.0" x2="707" y2="1159.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="607.5" y="1152.0" text-anchor="middle" class="al" fill="#374151">end_input() = stdin 닫기</text>
<text x="607.5" y="1174.0" text-anchor="middle" class="ar">query.py:1146 · subprocess_cli.py:1044</text>
<line x1="912" y1="1209.0" x2="508" y2="1209.0" stroke="#374151" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#ah)"/>
<text x="710.0" y="1202.0" text-anchor="middle" class="al" fill="#374151">stdout EOF · 종료코드 ≠0 → ProcessError</text>
<text x="710.0" y="1224.0" text-anchor="middle" class="ar">subprocess_cli.py:1105-1118 · {&quot;type&quot;:&quot;end&quot;} :628</text>
<line x1="303" y1="1259.0" x2="502" y2="1259.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="402.5" y="1252.0" text-anchor="middle" class="al" fill="#374151">finally: query.close() (shield)</text>
<text x="402.5" y="1274.0" text-anchor="middle" class="ar">client.py:209-211 · query.py:1204</text>
<line x1="713" y1="1309.0" x2="912" y2="1309.0" stroke="#374151" stroke-width="1.8" marker-end="url(#ah)"/>
<text x="812.5" y="1302.0" text-anchor="middle" class="al" fill="#374151">transport.close(): 5s 대기 → terminate → kill</text>
<text x="812.5" y="1324.0" text-anchor="middle" class="ar">subprocess_cli.py:917, :984-1001</text>
</svg>
</div>
<div class="keys"><i></i>호출·쓰기 <i class="d"></i>응답·stdout 읽기 <i class="o"></i>CLI가 SDK에 되묻는 제어 요청 (hooks·can_use_tool·SDK MCP가 있을 때만)</div>

<div class="cmd"><span class="c"># _build_command()가 만드는 명령줄 뼈대 (subprocess_cli.py:519-744)</span>
claude <span class="k">--output-format stream-json --verbose</span> <span class="c">:523</span>
       --system-prompt "" <span class="c">← system_prompt가 None이면 빈 문자열을 넘깁니다 :525-526</span>
       [--model …] [--permission-prompt-tool stdio] [--permission-mode …] <span class="c">:572, :582, :586</span>
       [--mcp-config '{"mcpServers":{…}}'] <span class="c">← type:"sdk" 서버는 instance만 빼고 넘깁니다 :616-638</span>
       <span class="k">--input-format stream-json</span> <span class="c">:742</span>

<span class="c"># 환경변수 (connect() :764-816)</span>
CLAUDECODE 제거 · CLAUDE_CODE_ENTRYPOINT=sdk-py (options.env가 덮어쓸 수 있음)
CLAUDE_AGENT_SDK_VERSION=0.2.189 · CLAUDE_CODE_SDK_READS_SESSION_STATE=1 (호출자가 정하지 않았을 때)</div>

<div class="why"><b>왜 문자열 프롬프트도 스트리밍인가.</b> 코드 주석은 두 가지 이유를 듭니다. agents 같은 큰 설정을 명령줄 대신 <code>initialize</code> 요청으로 보내기 위해서이고, TypeScript SDK와 동작을 맞추기 위해서입니다(<span class="ref">subprocess_cli.py:247-249 · _internal/client.py:138-139, 177</span>). 그래서 프롬프트는 initialize 응답을 받은 <em>뒤에</em> stdin으로 갑니다.</div>
<div class="why"><b>왜 close()를 shield로 감싸나.</b> 취소 경로(<code>__aexit__</code> 등)에서 정리가 첫 await에서 끊기면 CLI 자식 프로세스가 새어 나갑니다(<span class="ref">query.py:1207-1209 · subprocess_cli.py:920-925</span>). 대신 <code>SubprocessCLITransport.close()</code>는 await마다 상한을 둡니다. 5초 대기 → <code>terminate</code> → 5초 → <code>kill</code> 순서입니다(<span class="ref">:984-1001</span>). 첫 5초 대기는 CLI가 세션 파일을 다 쓰게 하려는 것입니다(<span class="ref">:979-983</span>).</div>

<!-- ================= Fig 3 ================= -->
<h2>그림 3. 읽기 루프: stdout 한 줄이 어디로 가나</h2>
<p class="cap">그림 2의 D 단계를 확대한 것입니다. <code>Query._read_messages()</code>는 <code>type</code> 필드 하나로 분기합니다(<span class="ref">_internal/query.py:442-560</span>).</p>

<div class="src"><code>transport.read_messages()</code>: stdout을 줄 단위로 잘라 <code>json.loads</code>한 dict를 하나씩 줍니다<br>
<span class="ref">subprocess_cli.py:1056 · '{'로 시작하지 않는 줄은 건너뜀 :213-229 · 한 줄 상한 기본 1MB(max_buffer_size) :42</span></div>

<div class="fan">
  <div class="card c1"><h4>control_response</h4>
    <p>SDK가 보낸 요청의 답입니다. <code>request_id</code>로 <code>pending_control_responses</code>의 Event를 찾아 깨웁니다.</p>
    <p class="ref">:452-464</p><span class="hid">사용자에게 안 보임</span></div>
  <div class="card c2"><h4>control_request</h4>
    <p>CLI가 SDK에 되묻습니다. 별도 태스크로 <code>_handle_control_request</code>를 실행합니다.</p>
    <ul class="sub3">
      <li><code>can_use_tool</code> → <code>options.can_use_tool</code> :640</li>
      <li><code>hook_callback</code> → <code>hook_callbacks[callback_id]</code> :695</li>
      <li><code>mcp_message</code> → <code>SdkMcpBridge</code> :711</li>
    </ul>
    <p>결과는 <code>control_response</code>(success/error)로 stdin에 씁니다.</p>
    <p class="ref">:466-472, :631-759</p><span class="hid">사용자에게 안 보임</span></div>
  <div class="card c3"><h4>control_cancel_request</h4>
    <p>CLI가 포기한 요청입니다. 처리 중인 태스크를 cancel하고 응답은 쓰지 않습니다.</p>
    <p class="ref">:474-480, :745-748</p><span class="hid">사용자에게 안 보임</span></div>
  <div class="card c4"><h4>transcript_mirror</h4>
    <p><code>session_store</code>가 있을 때 batcher에 넣습니다. <code>result</code>를 내보내기 전에 flush합니다.</p>
    <p class="ref">:482-489, :513-514</p><span class="hid">사용자에게 안 보임</span></div>
  <div class="card c5"><h4>그 외 전부</h4>
    <p><code>system</code> · <code>assistant</code> · <code>user</code> · <code>stream_event</code> · <code>result</code> …</p>
    <p><code>system</code>에서는 task 수명과 <code>session_state_changed</code>를 기록합니다. <code>result</code>에서는 run 종료 판단을 합니다(그림 4).</p>
    <p class="ref">:493-557</p></div>
</div>
<div class="chain">
  <span class="n"><code>_message_send.send()</code> <span class="ref">:560</span></span><span class="arr">→</span>
  <span class="n">memory stream (버퍼 100) <span class="ref">:259</span></span><span class="arr">→</span>
  <span class="n"><code>receive_messages()</code> <span class="ref">:1190</span></span><span class="arr">→</span>
  <span class="n"><code>parse_message()</code>; 모르는 type은 <code>None</code>으로 버림 <span class="ref">message_parser.py:396-400</span></span><span class="arr">→</span>
  <span class="n"><b>yield Message</b></span>
</div>
<div class="err"><b>에러 경로.</b> 읽기 루프에서 예외가 나면 대기 중인 control 요청을 모두 그 예외로 즉시 깨웁니다. 이어서 <code>{"type":"error"}</code>를 스트림에 넣고, <code>receive_messages()</code>가 그것을 다시 raise합니다(<span class="ref">:593-608, :1196-1200</span>).
CLI는 <code>is_error</code> result를 낸 뒤 일부러 0이 아닌 코드로 끝납니다. 이때 생기는 뜻 없는 <code>ProcessError</code>는 마지막 result 내용을 담은 <code>ResultError</code>로 바뀝니다(<span class="ref">:566-589</span>).
끝나면 <code>finally</code>가 항상 <code>{"type":"end"}</code>를 넣어 소비자 루프를 끝냅니다(<span class="ref">:609-629</span>).</div>

<!-- ================= Fig 4 ================= -->
<h2>그림 4. stdin은 언제 닫히나: <code>wait_for_result_and_end_input()</code></h2>
<p class="cap">CLI는 stream-json 모드에서 stdin EOF를 받아야 끝납니다(<span class="ref">:944-946</span>). 그런데 CLI의 제어 요청에 답하는 길도 stdin입니다. 그래서 닫는 시점이 이 SDK의 핵심 설계 지점입니다(<span class="ref">_internal/query.py:1096-1146</span>).</p>
<div class="flow">
  <div class="q"><code>_has_bidirectional_needs()</code> = <code>sdk_mcp_servers</code> 또는 <code>hooks</code> 또는 <code>can_use_tool</code>이 있나? <span class="ref">:1096-1106</span></div>
  <div class="no"><h4>없음 → 바로 닫음</h4>
    프롬프트를 쓴 직후 기다리지 않고 <code>end_input()</code>을 부릅니다. CLI는 입력이 끝난 상태로 답을 마저 내보내고 종료합니다(추정). <span class="ref">:1135, :1144-1146</span></div>
  <div class="yes"><h4>있음 → <code>_run_ended_event</code>가 켜질 때까지 기다림</h4>
    아래 중 하나면 이벤트가 켜집니다.
    <ol>
      <li><code>result</code>를 받았고, session state가 <code>"idle"</code>이거나 보고되지 않았고(<code>None</code>), 추적 중인 background task(<code>local_agent</code>·<code>local_workflow</code>)가 없음 <span class="ref">:525-529, :979-984, :995-1012, :57</span></li>
      <li><code>result</code> 뒤 새 턴 없이 <code>"running"</code>만 계속되고 상한이 지남. 상한은 <code>CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS</code>, 기본 600000ms이고 <code>0</code>이면 무제한입니다. 이 경우에도 추적 중인 task가 있으면 닫지 않습니다. <span class="ref">:61-62, :1030-1088</span></li>
      <li>읽기 루프가 끝남(CLI 종료·에러). <code>finally</code>에서 항상 켜집니다. <span class="ref">:617-620</span></li>
    </ol>
    너무 일찍 닫으면 이후 훅이 조용히 꺼지고 SDK MCP 호출은 <code>"Stream closed"</code>로 실패한다고 코드가 적고 있습니다 <span class="ref">:998-1000 (#1088)</span>.</div>
  <div class="end"><code>transport.end_input()</code>: write lock을 잡고 stdin 스트림을 닫습니다 <span class="ref">subprocess_cli.py:1044-1050</span></div>
</div>

<!-- ================= Judgement ================= -->
<h2>판단: 읽으면서 걸린 점</h2>
<ul class="judge">
  <li><b>custom <code>transport</code>를 넘기면 CLI 플래그 옵션이 안 먹습니다.</b> model, cwd, permission_mode, tools처럼 <code>_build_command</code>가 플래그로 바꾸는 옵션은 적용되지 않습니다. store 기반 resume도 건너뜁니다. initialize로 가는 hooks·agents 등만 전달됩니다(<span class="ref">query.py:63-70 · _internal/client.py:51-53</span>). docstring에 적혀 있지만 놓치기 쉽습니다.</li>
  <li><b>코드가 스스로 밝힌 한계가 있습니다.</b> session state를 보고하지 않는 CLI에 <code>AsyncIterable</code> 프롬프트를 쓰면 문제가 생길 수 있습니다. 앞 프롬프트의 result가 run을 끝내 버려서, 뒤 턴의 제어 요청이 닫힌 stdin을 만날 수 있습니다. 문자열·단일 메시지 프롬프트는 문제없다고 적혀 있습니다(<span class="ref">_internal/query.py:1129-1133</span>).</li>
  <li><code>ClaudeSDKClient.connect()</code>도 같은 <code>Query(is_streaming_mode=True, …)</code>를 만듭니다(<span class="ref">client.py:208</span>). 두 진입점의 차이는 스트림 수명과 입력을 쓰는 방식이고, 제어 프로토콜 계층은 같다고 판단합니다(판단: <code>ClaudeSDKClient</code>는 connect 부분만 읽었습니다).</li>
</ul>

<h2>읽은 범위</h2>
<div class="scope">
  읽은 파일: <code>query.py</code>, <code>_internal/client.py</code>, <code>_internal/query.py</code>(1-90, 176-1283), <code>_internal/transport/__init__.py</code>, <code>_internal/transport/subprocess_cli.py</code>(213-337, 515-554, 615-644, 735-1119), <code>_internal/message_parser.py</code>(50-95와 분기 목록), <code>types.py:2383-2425</code>, <code>client.py:200-225</code>, <code>CLAUDE.md</code>, 버전 파일.<br>
  이름과 줄 수만 확인: <code>sessions.py</code>와 <code>session_*</code> 계열, <code>sdk_mcp_bridge.py</code> 내부, <code>types.py</code>의 나머지, <code>client.py</code>의 나머지, <code>tests/</code>·<code>e2e-tests/</code>·<code>examples/</code> 본문, CLI 바이너리 쪽 동작.
</div>

</main>
</body>
</html>
