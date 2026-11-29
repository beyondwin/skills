[채팅 답]
`repo-map.html`을 저장소 루트에 만들었습니다. 외부 의존성 없는 파일 한 개라서 브라우저에서 바로 열면 됩니다.

**구성 (8개 섹션, 대부분 그림)**
1. **계층 구조도**: 사용자 코드 → 공개 API → `_internal` → Transport → Claude Code CLI 자식 프로세스. 각 층이 stdin/stdout NDJSON으로 이어지는 모습을 그렸습니다.
2. **디렉터리 트리 + 파일별 줄 수 막대그래프**: `query()` 경로에 나오는 파일은 ★로 강조했습니다.
3. **`query()` 시퀀스 다이어그램**: 사용자 / `query()` / `InternalClient` / `Query` / `SubprocessCLITransport` / CLI 사이를 22단계로 그렸습니다. 아래 표에 단계별 설명과 `파일:줄` 위치를 달았습니다.
4. **`_read_messages()` 라우팅도**: stdout 한 줄이 `type`에 따라 어디로 가는지 보여 줍니다. control_response, control_request(권한/훅/MCP), cancel, transcript_mirror, result로 갈라지고, 나머지는 사용자에게 가는 Message가 됩니다.
5. **stdin 닫는 시점 결정 흐름**: 훅, 권한 콜백(`can_use_tool`), SDK MCP 서버가 있으면 `idle` 상태가 되거나 10분 상한에 걸릴 때까지 stdin을 닫지 않습니다.
6. **옵션 → CLI 플래그 매핑**: 옵션 대부분은 argv 플래그가 되고, hooks/agents/skills는 initialize 요청으로 따로 보냅니다.
7. **메시지 타입 카드와 에러 클래스 계층**
8. **`query()`와 `ClaudeSDKClient` 비교표**

**확인한 것과 못 한 것**
- 내용은 `query.py`, `_internal/client.py`, `_internal/query.py`, `transport/subprocess_cli.py`, `message_parser.py`, `types.py`, `_errors.py`를 직접 읽고 정리했습니다. 줄 번호는 커밋 `ddbc7c4` 기준입니다.
- 브라우저 렌더링은 확인하지 못했습니다. 샌드박스가 headless Chrome 실행을 막았습니다. 대신 Node로 페이지 스크립트를 돌려 오류가 없는지 보고, 시퀀스 다이어그램 글자가 그림 밖으로 나가는지 근사 계산으로 검사했습니다. 넘친 라벨 1개는 짧게 고쳤습니다.
- 시퀀스 다이어그램과 단계 표, 파일 분량 막대는 페이지 안의 JavaScript로 그리므로 JS를 끄면 이 부분이 보이지 않습니다.

직접 열어 보시려면 이 명령을 쓰시면 됩니다:
```
open repo-map.html
```

[작성한 HTML 파일 repo-map.html 원문]
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-agent-sdk-python · 저장소 지도 & query() 흐름</title>
<style>
  :root{
    --bg:#f7f6f2; --card:#fff; --ink:#1f2328; --mute:#6b7280; --line:#d6d3cc;
    --pub:#2f6fdb; --pub-bg:#e8f0fd;
    --int:#7a4bd1; --int-bg:#f0eafb;
    --tr:#0f8a6a; --tr-bg:#e3f5ef;
    --cli:#c2571a; --cli-bg:#fcebdf;
    --user:#475569; --user-bg:#eef1f5;
    --warn:#b42318;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR","Segoe UI",sans-serif}
  header{padding:36px 40px 20px;max-width:1200px;margin:0 auto}
  header h1{margin:0 0 6px;font-size:28px}
  header p{margin:0;color:var(--mute)}
  nav{max-width:1200px;margin:0 auto;padding:0 40px 10px;display:flex;flex-wrap:wrap;gap:8px}
  nav a{font-size:13px;text-decoration:none;color:var(--ink);background:#fff;border:1px solid var(--line);border-radius:999px;padding:4px 12px}
  nav a:hover{border-color:var(--pub);color:var(--pub)}
  main{max-width:1200px;margin:0 auto;padding:0 40px 60px}
  section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px 28px;margin:22px 0}
  h2{margin:0 0 4px;font-size:20px}
  h2 small{font-weight:400;color:var(--mute);font-size:13px;margin-left:8px}
  .lead{color:var(--mute);margin:0 0 16px;font-size:14px}
  code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em}
  code{background:#f1efe9;padding:1px 5px;border-radius:4px}
  svg{display:block;width:100%;height:auto}
  svg text{font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}
  svg .mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
  .legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--mute);margin-top:10px}
  .legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:22px}
  @media (max-width:900px){.grid2{grid-template-columns:1fr} header,nav,main{padding-left:16px;padding-right:16px}}
  /* tree */
  .tree{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;line-height:1.75}
  .tree .d{font-weight:600}
  .tree .n{color:var(--mute);font-family:-apple-system,"Apple SD Gothic Neo",sans-serif;font-size:12.5px;margin-left:6px}
  .tag{display:inline-block;font-size:11px;padding:0 6px;border-radius:4px;margin-left:6px;font-family:-apple-system,sans-serif;vertical-align:1px}
  .t-pub{background:var(--pub-bg);color:var(--pub)} .t-int{background:var(--int-bg);color:var(--int)}
  .t-tr{background:var(--tr-bg);color:var(--tr)} .t-etc{background:#eee;color:#555}
  /* bars */
  .bars{display:grid;grid-template-columns:auto 1fr auto;gap:5px 10px;align-items:center;font-size:12.5px}
  .bars .f{font-family:ui-monospace,Menlo,monospace;white-space:nowrap}
  .bars .b{height:12px;border-radius:3px}
  .bars .v{color:var(--mute);text-align:right;font-variant-numeric:tabular-nums}
  /* step table */
  table{border-collapse:collapse;width:100%;font-size:13.5px}
  th,td{border-bottom:1px solid #ece9e2;padding:7px 8px;text-align:left;vertical-align:top}
  th{font-size:12px;color:var(--mute);font-weight:600}
  td.num{width:34px}
  .dot{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:var(--ink);color:#fff;font-size:11.5px;font-weight:700}
  td.ref{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--mute);white-space:nowrap}
  /* cards */
  .cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}
  .card{border:1px solid var(--line);border-radius:10px;padding:12px 14px;background:#fcfbf8}
  .card b{font-family:ui-monospace,Menlo,monospace;font-size:13px}
  .card div{font-size:12.5px;color:var(--mute);margin-top:4px}
  .card .wire{font-family:ui-monospace,Menlo,monospace;font-size:11.5px;color:var(--int);margin-top:2px}
  .cmp td:first-child{font-weight:600;width:22%}
  .note{font-size:13px;background:#fff8e6;border:1px solid #f3dfa6;border-radius:8px;padding:10px 14px;margin-top:14px}
  footer{max-width:1200px;margin:0 auto;padding:0 40px 40px;color:var(--mute);font-size:12.5px}
</style>
</head>
<body>

<header>
  <h1>claude-agent-sdk-python 저장소 지도</h1>
  <p><code>materials/claude-agent-sdk-python</code> · 패키지 <code>claude-agent-sdk</code> v0.2.189 · Python ≥ 3.10 · 의존성 <code>anyio</code>, <code>mcp</code></p>
</header>

<nav>
  <a href="#layers">① 계층 구조</a>
  <a href="#tree">② 디렉터리</a>
  <a href="#seq">③ query() 시퀀스</a>
  <a href="#route">④ 메시지 라우팅</a>
  <a href="#stdin">⑤ stdin 닫는 시점</a>
  <a href="#cli">⑥ CLI 명령 조립</a>
  <a href="#types">⑦ 메시지·에러 타입</a>
  <a href="#cmp">⑧ query() vs ClaudeSDKClient</a>
</nav>

<main>

<!-- ============ 1. LAYERS ============ -->
<section id="layers">
  <h2>① 한눈에 보는 계층 구조</h2>
  <p class="lead">SDK 자체는 모델을 직접 부르지 않습니다. <b>Claude Code CLI를 자식 프로세스로 띄우고</b>, stdin/stdout으로 한 줄짜리 JSON(NDJSON)을 주고받는 얇은 래퍼입니다.</p>
  <svg viewBox="0 0 1000 560" role="img" aria-label="계층 구조 다이어그램">
    <defs>
      <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#555"/></marker>
    </defs>
    <!-- user -->
    <rect x="20" y="10" width="960" height="62" rx="10" fill="var(--user-bg)" stroke="var(--user)"/>
    <text x="40" y="36" font-size="14" font-weight="700" fill="var(--user)">사용자 코드</text>
    <text x="40" y="58" font-size="13" class="mono" fill="#333">async for msg in query(prompt="…", options=ClaudeAgentOptions(…))</text>
    <text x="560" y="58" font-size="13" class="mono" fill="#333">async with ClaudeSDKClient(options) as c: …</text>

    <line x1="500" y1="72" x2="500" y2="96" stroke="#555" stroke-width="1.5" marker-end="url(#ah)"/>

    <!-- public -->
    <rect x="20" y="98" width="960" height="118" rx="10" fill="var(--pub-bg)" stroke="var(--pub)"/>
    <text x="40" y="122" font-size="14" font-weight="700" fill="var(--pub)">공개 API  ·  src/claude_agent_sdk/</text>
    <g font-size="12.5">
      <rect x="40" y="134" width="170" height="68" rx="7" fill="#fff" stroke="var(--pub)" stroke-width="2"/>
      <text x="52" y="156" class="mono" font-weight="700">query.py</text>
      <text x="52" y="175" fill="#555">query() 함수</text>
      <text x="52" y="192" fill="#555">단방향 · 1회성 (132줄)</text>

      <rect x="222" y="134" width="170" height="68" rx="7" fill="#fff" stroke="var(--pub)"/>
      <text x="234" y="156" class="mono" font-weight="700">client.py</text>
      <text x="234" y="175" fill="#555">ClaudeSDKClient</text>
      <text x="234" y="192" fill="#555">양방향 · 대화형</text>

      <rect x="404" y="134" width="200" height="68" rx="7" fill="#fff" stroke="var(--pub)"/>
      <text x="416" y="156" class="mono" font-weight="700">__init__.py</text>
      <text x="416" y="175" fill="#555">@tool, create_sdk_mcp_server</text>
      <text x="416" y="192" fill="#555">list/fork/rename_session …</text>

      <rect x="616" y="134" width="170" height="68" rx="7" fill="#fff" stroke="var(--pub)"/>
      <text x="628" y="156" class="mono" font-weight="700">types.py</text>
      <text x="628" y="175" fill="#555">ClaudeAgentOptions,</text>
      <text x="628" y="192" fill="#555">Message, Hook … (3,024줄)</text>

      <rect x="798" y="134" width="164" height="68" rx="7" fill="#fff" stroke="var(--pub)"/>
      <text x="810" y="156" class="mono" font-weight="700">_errors.py</text>
      <text x="810" y="175" fill="#555">CLINotFoundError,</text>
      <text x="810" y="192" fill="#555">ProcessError, ResultError</text>
    </g>

    <line x1="125" y1="202" x2="125" y2="246" stroke="#555" stroke-width="1.5" marker-end="url(#ah)"/>
    <text x="133" y="230" font-size="11.5" fill="#555">InternalClient().process_query()</text>
    <line x1="307" y1="202" x2="307" y2="246" stroke="#555" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#ah)"/>

    <!-- internal -->
    <rect x="20" y="248" width="960" height="150" rx="10" fill="var(--int-bg)" stroke="var(--int)"/>
    <text x="40" y="272" font-size="14" font-weight="700" fill="var(--int)">내부 구현  ·  src/claude_agent_sdk/_internal/</text>
    <g font-size="12.5">
      <rect x="40" y="284" width="190" height="96" rx="7" fill="#fff" stroke="var(--int)"/>
      <text x="52" y="306" class="mono" font-weight="700">client.py</text>
      <text x="52" y="324" fill="#555">InternalClient</text>
      <text x="52" y="342" fill="#555">옵션 검증 → transport 생성</text>
      <text x="52" y="360" fill="#555">→ Query 생성 → 메시지 yield</text>

      <rect x="250" y="284" width="250" height="96" rx="7" fill="#fff" stroke="var(--int)" stroke-width="2.5"/>
      <text x="262" y="306" class="mono" font-weight="700">query.py  ·  Query  (1,283줄)</text>
      <text x="262" y="324" fill="#555">컨트롤 프로토콜의 심장</text>
      <text x="262" y="342" fill="#555">initialize · 읽기 태스크 · 라우팅</text>
      <text x="262" y="360" fill="#555">권한/훅/MCP 콜백 응답 · run 종료 판정</text>

      <rect x="520" y="284" width="140" height="44" rx="7" fill="#fff" stroke="var(--int)"/>
      <text x="532" y="303" class="mono" font-weight="700">message_parser</text>
      <text x="532" y="320" fill="#555">dict → Message</text>
      <rect x="520" y="336" width="140" height="44" rx="7" fill="#fff" stroke="var(--int)"/>
      <text x="532" y="355" class="mono" font-weight="700">sdk_mcp_bridge</text>
      <text x="532" y="372" fill="#555">인프로세스 MCP 서버</text>

      <rect x="680" y="284" width="282" height="96" rx="7" fill="#fff" stroke="var(--int)"/>
      <text x="692" y="306" font-weight="700">세션 관련</text>
      <text x="692" y="324" class="mono" fill="#555">session_resume · transcript_mirror_batcher</text>
      <text x="692" y="342" class="mono" fill="#555">sessions · session_mutations · session_store</text>
      <text x="692" y="360" class="mono" fill="#555">session_import · session_summary</text>
    </g>
    <line x1="230" y1="332" x2="248" y2="332" stroke="#555" stroke-width="1.5" marker-end="url(#ah)"/>
    <line x1="500" y1="306" x2="518" y2="306" stroke="#555" stroke-width="1.2" marker-end="url(#ah)"/>
    <line x1="500" y1="358" x2="518" y2="358" stroke="#555" stroke-width="1.2" marker-end="url(#ah)"/>

    <line x1="375" y1="380" x2="375" y2="424" stroke="#555" stroke-width="1.5" marker-end="url(#ah)"/>
    <text x="383" y="408" font-size="11.5" fill="#555">write() / read_messages() / end_input() / close()</text>

    <!-- transport -->
    <rect x="20" y="426" width="960" height="56" rx="10" fill="var(--tr-bg)" stroke="var(--tr)"/>
    <text x="40" y="450" font-size="14" font-weight="700" fill="var(--tr)">전송 계층  ·  _internal/transport/</text>
    <text x="40" y="470" font-size="12.5" fill="#333"><tspan class="mono">Transport</tspan> (ABC: connect / write / read_messages / end_input / close / is_ready)  ◀─ 구현 ─  <tspan class="mono" font-weight="700">SubprocessCLITransport</tspan> (1,193줄)</text>

    <!-- pipes -->
    <line x1="330" y1="482" x2="330" y2="502" stroke="var(--cli)" stroke-width="2" marker-end="url(#ah)"/>
    <text x="250" y="497" font-size="11.5" fill="var(--cli)" text-anchor="end">stdin  (NDJSON) ▼</text>
    <line x1="670" y1="502" x2="670" y2="484" stroke="var(--cli)" stroke-width="2" marker-end="url(#ah)"/>
    <text x="690" y="497" font-size="11.5" fill="var(--cli)">▲ stdout  (NDJSON)   ·   stderr → options.stderr 콜백</text>

    <!-- cli -->
    <rect x="20" y="504" width="960" height="48" rx="10" fill="var(--cli-bg)" stroke="var(--cli)"/>
    <text x="40" y="526" font-size="14" font-weight="700" fill="var(--cli)">Claude Code CLI  (자식 프로세스)</text>
    <text x="40" y="544" font-size="12.5" fill="#333"><tspan class="mono">_bundled/claude</tspan> 우선 → 없으면 PATH의 <tspan class="mono">claude</tspan> → 알려진 설치 경로.  실제 에이전트 루프·도구 실행·API 호출은 전부 여기서.</text>
  </svg>
  <div class="legend">
    <span><i style="background:var(--pub)"></i>공개 API</span>
    <span><i style="background:var(--int)"></i>내부 구현</span>
    <span><i style="background:var(--tr)"></i>전송 계층</span>
    <span><i style="background:var(--cli)"></i>외부 프로세스</span>
    <span>점선 화살표: ClaudeSDKClient도 같은 Query/Transport를 직접 사용</span>
  </div>
</section>

<!-- ============ 2. TREE ============ -->
<section id="tree">
  <h2>② 디렉터리 구조 <small>무엇이 어디에 있나</small></h2>
  <div class="grid2">
    <div class="tree">
      <div><span class="d">claude-agent-sdk-python/</span></div>
      <div>├─ <span class="d">src/claude_agent_sdk/</span><span class="n">패키지 본체</span></div>
      <div>│  ├─ query.py<span class="tag t-pub">공개</span><span class="n">query()</span></div>
      <div>│  ├─ client.py<span class="tag t-pub">공개</span><span class="n">ClaudeSDKClient</span></div>
      <div>│  ├─ __init__.py<span class="tag t-pub">공개</span><span class="n">export, @tool, MCP 서버 생성</span></div>
      <div>│  ├─ types.py<span class="tag t-pub">공개</span><span class="n">모든 타입 정의</span></div>
      <div>│  ├─ _errors.py · _version.py · _cli_version.py</div>
      <div>│  ├─ _bundled/<span class="n">휠 빌드 시 CLI 바이너리가 들어감</span></div>
      <div>│  ├─ testing/<span class="n">SessionStore 적합성 테스트 도구</span></div>
      <div>│  └─ <span class="d">_internal/</span><span class="tag t-int">내부</span></div>
      <div>│     ├─ client.py<span class="n">InternalClient</span></div>
      <div>│     ├─ query.py<span class="n">Query (컨트롤 프로토콜)</span></div>
      <div>│     ├─ message_parser.py · sdk_mcp_bridge.py</div>
      <div>│     ├─ session_*.py · sessions.py · transcript_mirror_batcher.py</div>
      <div>│     ├─ _mcp_compat.py · _task_compat.py · _client_app.py</div>
      <div>│     └─ <span class="d">transport/</span><span class="tag t-tr">전송</span></div>
      <div>│        ├─ __init__.py<span class="n">Transport ABC</span></div>
      <div>│        └─ subprocess_cli.py<span class="n">CLI 프로세스 관리</span></div>
      <div>├─ <span class="d">tests/</span><span class="tag t-etc">38개</span><span class="n">단위 테스트 (pytest, anyio/trio)</span></div>
      <div>├─ <span class="d">e2e-tests/</span><span class="tag t-etc">실제 CLI</span><span class="n">hooks, 권한, MCP, 세션…</span></div>
      <div>├─ <span class="d">examples/</span><span class="n">quick_start, hooks, mcp_calculator, streaming_mode …</span></div>
      <div>├─ <span class="d">scripts/</span><span class="n">CLI 다운로드, 휠 빌드, 버전 갱신</span></div>
      <div>├─ <span class="d">.github/</span><span class="n">CI, 릴리스, 방화벽 하드닝</span></div>
      <div>└─ pyproject.toml · README.md · CHANGELOG.md · CLAUDE.md</div>
    </div>
    <div>
      <div style="font-size:13px;font-weight:600;margin-bottom:8px">src/ 파일별 코드 분량 (줄 수)</div>
      <div class="bars" id="bars"></div>
      <p class="lead" style="margin-top:12px">총 13,435줄. 타입 정의(<code>types.py</code>)와 세션 관리 코드가 가장 크고, 실제 <code>query()</code> 경로의 핵심은 <code>_internal/query.py</code> + <code>subprocess_cli.py</code> 두 파일입니다.</p>
    </div>
  </div>
</section>

<!-- ============ 3. SEQUENCE ============ -->
<section id="seq">
  <h2>③ <code>query()</code> 호출 시퀀스 <small>문자열 prompt, 기본 subprocess transport 기준</small></h2>
  <p class="lead">번호는 아래 표의 코드 위치와 대응합니다. 실선 = 호출/전송, 점선 = 응답/반환.</p>
  <svg id="seqsvg" role="img" aria-label="query 호출 시퀀스 다이어그램"></svg>
  <table style="margin-top:16px">
    <thead><tr><th></th><th>무엇을 하나</th><th>코드 위치 (materials/claude-agent-sdk-python/src/claude_agent_sdk/…)</th></tr></thead>
    <tbody id="steps"></tbody>
  </table>
</section>

<!-- ============ 4. ROUTING ============ -->
<section id="route">
  <h2>④ <code>Query._read_messages()</code>: stdout 한 줄이 어디로 가는가</h2>
  <p class="lead"><code>query.start()</code>가 띄운 백그라운드 태스크가 CLI stdout을 계속 읽으며 <code>type</code>별로 분기합니다. 사용자에게 보이는 건 맨 아래 경로뿐입니다.</p>
  <svg viewBox="0 0 1000 470" role="img" aria-label="메시지 라우팅 다이어그램">
    <defs>
      <marker id="ah2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#555"/></marker>
    </defs>
    <g font-size="12.5">
      <rect x="10" y="190" width="170" height="70" rx="8" fill="var(--cli-bg)" stroke="var(--cli)"/>
      <text x="95" y="215" text-anchor="middle" font-weight="700">CLI stdout</text>
      <text x="95" y="234" text-anchor="middle" fill="#555">_LineFramer로 줄 분리</text>
      <text x="95" y="250" text-anchor="middle" fill="#555">→ json.loads → dict</text>
      <line x1="180" y1="225" x2="222" y2="225" stroke="#555" stroke-width="1.5" marker-end="url(#ah2)"/>

      <polygon points="270,180 318,225 270,270 222,225" fill="#fff" stroke="#333" stroke-width="1.5"/>
      <text x="270" y="222" text-anchor="middle" font-weight="700">type</text>
      <text x="270" y="238" text-anchor="middle" fill="#555">?</text>

      <!-- branches -->
      <path d="M318,225 C350,225 350,40 380,40" fill="none" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <path d="M318,225 C350,225 350,112 380,112" fill="none" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <path d="M318,225 C350,225 350,196 380,196" fill="none" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <path d="M318,225 C350,225 350,262 380,262" fill="none" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <path d="M318,225 C350,225 350,330 380,330" fill="none" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <path d="M318,225 C350,225 350,420 380,420" fill="none" stroke="var(--pub)" stroke-width="2.2" marker-end="url(#ah2)"/>

      <!-- control_response -->
      <rect x="382" y="18" width="250" height="46" rx="7" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="394" y="37" class="mono" font-weight="700">control_response</text>
      <text x="394" y="55" fill="#555">SDK가 보낸 요청의 응답 (initialize 등)</text>
      <line x1="632" y1="41" x2="672" y2="41" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <rect x="674" y="18" width="310" height="46" rx="7" fill="#fff" stroke="var(--line)"/>
      <text x="686" y="37">pending_control_responses[request_id]</text>
      <text x="686" y="55" fill="#555">.set() → 대기 중인 _send_control_request 깨움</text>

      <!-- control_request -->
      <rect x="382" y="84" width="250" height="56" rx="7" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="394" y="103" class="mono" font-weight="700">control_request</text>
      <text x="394" y="120" fill="#555">CLI가 SDK에 묻는 것</text>
      <text x="394" y="134" fill="#555" font-size="11.5">→ _handle_control_request 태스크 생성</text>
      <line x1="632" y1="112" x2="672" y2="112" stroke="#555" stroke-width="1.3" marker-end="url(#ah2)"/>
      <rect x="674" y="78" width="310" height="70" rx="7" fill="#fff" stroke="var(--line)"/>
      <text x="686" y="96"><tspan class="mono" font-weight="700">can_use_tool</tspan> → options.can_use_tool()</text>
      <text x="686" y="114"><tspan class="mono" font-weight="700">hook_callback</tspan> → 등록된 훅 함수</text>
      <text x="686" y="132"><tspan class="mono" font-weight="700">mcp_message</tspan> → SdkMcpBridge.handle()</text>
      <text x="686" y="145" fill="var(--int)" font-size="11.5">결과를 control_response로 stdin에 씀</text>

      <!-- cancel -->
      <rect x="382" y="174" width="250" height="44" rx="7" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="394" y="193" class="mono" font-weight="700">control_cancel_request</text>
      <text x="394" y="210" fill="#555">진행 중 핸들러 태스크 cancel()</text>

      <!-- mirror -->
      <rect x="382" y="240" width="250" height="44" rx="7" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="394" y="259" class="mono" font-weight="700">transcript_mirror</text>
      <text x="394" y="276" fill="#555">SessionStore 배처에 enqueue (비공개)</text>

      <!-- result -->
      <rect x="382" y="306" width="250" height="50" rx="7" fill="#fff" stroke="#333"/>
      <text x="394" y="325" class="mono" font-weight="700">result <tspan font-weight="400" fill="#555">(+ system 상태 추적)</tspan></text>
      <text x="394" y="343" fill="#555">mirror flush → run 종료 판정 → ⑤</text>
      <line x1="507" y1="356" x2="507" y2="396" stroke="#555" stroke-width="1.3" stroke-dasharray="4 3" marker-end="url(#ah2)"/>
      <text x="515" y="382" font-size="11.5" fill="#555">result 자체도 스트림으로 전달</text>

      <!-- default -->
      <rect x="382" y="398" width="250" height="50" rx="7" fill="var(--pub-bg)" stroke="var(--pub)" stroke-width="2"/>
      <text x="394" y="417" font-weight="700">그 외 전부</text>
      <text x="394" y="435" class="mono" fill="#555" font-size="11.5">assistant · user · system · stream_event…</text>
      <line x1="632" y1="423" x2="672" y2="423" stroke="var(--pub)" stroke-width="2" marker-end="url(#ah2)"/>
      <rect x="674" y="390" width="310" height="66" rx="7" fill="var(--pub-bg)" stroke="var(--pub)"/>
      <text x="686" y="409">anyio 메모리 스트림 (버퍼 100)</text>
      <text x="686" y="427" class="mono" font-size="11.5">→ receive_messages() → parse_message()</text>
      <text x="686" y="445" font-weight="700" fill="var(--pub)">→ 사용자에게 Message yield</text>
    </g>
  </svg>
  <div class="note">읽기 중 예외가 나면 <code>{"type":"error","exception":…}</code>를, 끝나면 <code>{"type":"end"}</code>를 스트림에 넣습니다. <code>receive_messages()</code>는 error를 받으면 원래 예외를 그대로 raise하고, end를 받으면 루프를 끝냅니다. 직전에 <code>is_error</code> result가 왔었다면 뒤따르는 <code>ProcessError(exit 1)</code>는 <code>ResultError</code>로 바꿔서 던집니다.</div>
</section>

<!-- ============ 5. STDIN ============ -->
<section id="stdin">
  <h2>⑤ stdin은 언제 닫히나 <small><code>wait_for_result_and_end_input()</code></small></h2>
  <p class="lead">stdin을 닫으면(EOF) CLI가 종료 단계로 들어갑니다. 하지만 훅·권한 콜백·SDK MCP 서버가 있으면 CLI가 나중에도 <code>control_request</code>를 보낼 수 있으므로 너무 일찍 닫으면 안 됩니다.</p>
  <svg viewBox="0 0 1000 250" role="img" aria-label="stdin 종료 결정 흐름">
    <defs>
      <marker id="ah3" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#555"/></marker>
    </defs>
    <g font-size="12.5">
      <rect x="10" y="95" width="160" height="56" rx="8" fill="#fff" stroke="#333"/>
      <text x="90" y="118" text-anchor="middle" font-weight="700">user 메시지 전송 완료</text>
      <text x="90" y="137" text-anchor="middle" fill="#555">(②번 단계 직후)</text>
      <line x1="170" y1="123" x2="218" y2="123" stroke="#555" stroke-width="1.5" marker-end="url(#ah3)"/>

      <polygon points="320,58 420,123 320,188 220,123" fill="#fff" stroke="#333" stroke-width="1.5"/>
      <text x="320" y="112" text-anchor="middle" font-weight="700">양방향 필요?</text>
      <text x="320" y="130" text-anchor="middle" fill="#555" font-size="11.5">sdk_mcp_servers</text>
      <text x="320" y="145" text-anchor="middle" fill="#555" font-size="11.5">or hooks or can_use_tool</text>

      <path d="M320,58 L320,30 L780,30" fill="none" stroke="#555" stroke-width="1.5" marker-end="url(#ah3)"/>
      <text x="335" y="24" fill="#555">아니오 → 바로 닫음</text>

      <line x1="420" y1="123" x2="468" y2="123" stroke="#555" stroke-width="1.5" marker-end="url(#ah3)"/>
      <text x="430" y="115" fill="#555">예</text>
      <rect x="470" y="70" width="270" height="110" rx="8" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="484" y="92" font-weight="700">_run_ended_event 대기</text>
      <text x="484" y="113" fill="#333">• result 수신 + 세션 상태 <tspan class="mono">idle</tspan></text>
      <text x="484" y="132" fill="#333">• (상태 이벤트 없는 CLI) 추적 중 태스크 0개</text>
      <text x="484" y="151" fill="#333">• 턴 사이 대기 상한 초과 (기본 10분)</text>
      <text x="484" y="170" fill="#555" font-size="11.5" class="mono">CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS</text>
      <line x1="740" y1="123" x2="778" y2="60" stroke="#555" stroke-width="1.5" marker-end="url(#ah3)"/>

      <rect x="780" y="10" width="210" height="64" rx="8" fill="var(--tr-bg)" stroke="var(--tr)"/>
      <text x="885" y="35" text-anchor="middle" font-weight="700">transport.end_input()</text>
      <text x="885" y="55" text-anchor="middle" fill="#555">stdin EOF → CLI 정상 종료</text>

      <rect x="780" y="150" width="210" height="80" rx="8" fill="#fff" stroke="var(--line)"/>
      <text x="792" y="171" font-weight="700">왜 기다리나?</text>
      <text x="792" y="190" fill="#555">result는 "턴" 끝일 뿐 "run" 끝이</text>
      <text x="792" y="207" fill="#555">아님. 백그라운드 에이전트가 다음</text>
      <text x="792" y="224" fill="#555">턴을 깨울 수 있음 (#1088, #1190)</text>
    </g>
  </svg>
</section>

<!-- ============ 6. CLI ============ -->
<section id="cli">
  <h2>⑥ CLI 명령 조립 <small><code>SubprocessCLITransport._build_command()</code></small></h2>
  <p class="lead"><code>ClaudeAgentOptions</code> 필드 대부분은 CLI 플래그로 변환됩니다. 반면 hooks·agents·skills처럼 크거나 콜백이 얽힌 설정은 플래그가 아니라 <b>initialize 컨트롤 요청</b>으로 보냅니다.</p>
  <svg viewBox="0 0 1000 300" role="img" aria-label="옵션에서 CLI 플래그로의 매핑">
    <defs>
      <marker id="ah4" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#888"/></marker>
    </defs>
    <g font-size="12">
      <rect x="10" y="10" width="300" height="280" rx="10" fill="var(--pub-bg)" stroke="var(--pub)"/>
      <text x="26" y="34" font-weight="700" fill="var(--pub)" font-size="13">ClaudeAgentOptions</text>
      <g class="mono" fill="#333">
        <text x="26" y="62">system_prompt</text>
        <text x="26" y="84">model / fallback_model</text>
        <text x="26" y="106">permission_mode</text>
        <text x="26" y="128">allowed_tools / disallowed_tools</text>
        <text x="26" y="150">max_turns / max_budget_usd</text>
        <text x="26" y="172">mcp_servers (외부 + sdk)</text>
        <text x="26" y="194">resume / session_id</text>
        <text x="26" y="216">thinking / effort / output_format</text>
        <text x="26" y="248" fill="var(--int)">hooks · agents · skills</text>
        <text x="26" y="270" fill="var(--int)">can_use_tool</text>
      </g>

      <g stroke="#888" stroke-width="1.1" marker-end="url(#ah4)">
        <line x1="250" y1="58" x2="420" y2="58"/>
        <line x1="250" y1="80" x2="420" y2="80"/>
        <line x1="250" y1="102" x2="420" y2="102"/>
        <line x1="270" y1="124" x2="420" y2="124"/>
        <line x1="250" y1="146" x2="420" y2="146"/>
        <line x1="250" y1="168" x2="420" y2="168"/>
        <line x1="250" y1="190" x2="420" y2="190"/>
        <line x1="270" y1="212" x2="420" y2="212"/>
        <line x1="210" y1="244" x2="690" y2="244"/>
        <line x1="130" y1="266" x2="690" y2="266"/>
      </g>

      <rect x="422" y="10" width="566" height="214" rx="10" fill="var(--cli-bg)" stroke="var(--cli)"/>
      <text x="438" y="34" font-weight="700" fill="var(--cli)" font-size="13">claude 명령행 (argv)</text>
      <g class="mono" fill="#333">
        <text x="438" y="62">--system-prompt / --append-system-prompt / --system-prompt-file</text>
        <text x="438" y="84">--model  --fallback-model</text>
        <text x="438" y="106">--permission-mode</text>
        <text x="438" y="128">--allowedTools  --disallowedTools  --tools</text>
        <text x="438" y="150">--max-turns  --max-budget-usd</text>
        <text x="438" y="172">--mcp-config '{"mcpServers":{…}}'  <tspan fill="#888">(sdk 서버는 instance 제거)</tspan></text>
        <text x="438" y="194">--resume=…  --session-id=…  <tspan fill="#888">(= 형식: 플래그 주입 방지)</tspan></text>
        <text x="438" y="216">--thinking  --effort  --json-schema</text>
      </g>
      <rect x="692" y="232" width="296" height="58" rx="10" fill="var(--int-bg)" stroke="var(--int)"/>
      <text x="706" y="254" font-weight="700" fill="var(--int)">initialize 컨트롤 요청 (stdin)</text>
      <text x="706" y="274" fill="#555">콜백은 SDK에 남고 ID만 CLI로 전달</text>
    </g>
  </svg>
  <div class="note">항상 붙는 고정 플래그: <code>--output-format stream-json --verbose … --input-format stream-json</code>. 그래서 문자열 prompt도 argv가 아니라 stdin의 user 메시지로 들어갑니다. 환경변수로는 <code>CLAUDE_CODE_ENTRYPOINT=sdk-py</code>, <code>CLAUDE_AGENT_SDK_VERSION</code>, (있으면) OTEL <code>TRACEPARENT</code>가 주입되고 상위의 <code>CLAUDECODE</code>는 제거됩니다.</div>
</section>

<!-- ============ 7. TYPES ============ -->
<section id="types">
  <h2>⑦ 사용자가 받는 메시지 타입 · 에러 타입</h2>
  <p class="lead"><code>parse_message()</code>가 wire의 <code>type</code> 필드로 분기해 아래 dataclass 중 하나를 만듭니다. 모르는 type은 <code>None</code>을 반환해 조용히 건너뜁니다(전방 호환).</p>
  <div class="cards">
    <div class="card"><b>AssistantMessage</b><div class="wire">type: "assistant"</div><div>content: TextBlock · ThinkingBlock · ToolUseBlock · ToolResultBlock · ServerToolUse…</div></div>
    <div class="card"><b>UserMessage</b><div class="wire">type: "user"</div><div>사용자 입력, 도구 결과 반영 메시지</div></div>
    <div class="card"><b>SystemMessage</b><div class="wire">type: "system"</div><div>init, 그리고 Task­Started/Progress/Notification/Updated, MirrorError, HookEvent 하위 타입</div></div>
    <div class="card" style="border-color:#333"><b>ResultMessage</b><div class="wire">type: "result"</div><div>한 턴의 끝: 비용·사용량·세션 ID·is_error</div></div>
    <div class="card"><b>StreamEvent</b><div class="wire">type: "stream_event"</div><div>include_partial_messages=True일 때 부분 토큰</div></div>
    <div class="card"><b>RateLimitEvent</b><div class="wire">type: "rate_limit_event"</div><div>레이트 리밋 상태 정보</div></div>
    <div class="card"><b>ConversationResetMessage</b><div class="wire">type: "conversation_reset"</div><div>대화 리셋 알림</div></div>
  </div>

  <svg viewBox="0 0 1000 150" style="margin-top:22px" role="img" aria-label="에러 클래스 계층">
    <g font-size="12.5" class="mono">
      <rect x="400" y="8" width="200" height="34" rx="6" fill="#fff" stroke="var(--warn)"/>
      <text x="500" y="30" text-anchor="middle" font-weight="700">ClaudeSDKError</text>
      <g stroke="#999" fill="none">
        <path d="M500,42 V60 H110 V76"/><path d="M500,60 H370 V76"/><path d="M500,60 H630 V76"/><path d="M500,60 H880 V76"/>
        <path d="M110,110 V122"/><path d="M370,110 V122"/>
      </g>
      <rect x="20" y="76" width="180" height="34" rx="6" fill="#fff" stroke="#bbb"/><text x="110" y="98" text-anchor="middle">CLIConnectionError</text>
      <rect x="280" y="76" width="180" height="34" rx="6" fill="#fff" stroke="#bbb"/><text x="370" y="98" text-anchor="middle">ProcessError</text>
      <rect x="540" y="76" width="180" height="34" rx="6" fill="#fff" stroke="#bbb"/><text x="630" y="98" text-anchor="middle">CLIJSONDecodeError</text>
      <rect x="790" y="76" width="180" height="34" rx="6" fill="#fff" stroke="#bbb"/><text x="880" y="98" text-anchor="middle">MessageParseError</text>
      <rect x="20" y="122" width="180" height="26" rx="6" fill="#fff8f6" stroke="#e5b5ad"/><text x="110" y="140" text-anchor="middle" font-size="11.5">CLINotFoundError</text>
      <rect x="280" y="122" width="180" height="26" rx="6" fill="#fff8f6" stroke="#e5b5ad"/><text x="370" y="140" text-anchor="middle" font-size="11.5">ResultError</text>
    </g>
    <g font-size="11.5" fill="#666">
      <text x="210" y="140">CLI 못 찾음 / spawn 실패</text>
      <text x="470" y="140">is_error result 후 비정상 종료 → 원인 텍스트 포함</text>
    </g>
  </svg>
</section>

<!-- ============ 8. COMPARE ============ -->
<section id="cmp">
  <h2>⑧ <code>query()</code> vs <code>ClaudeSDKClient</code></h2>
  <p class="lead">둘 다 내부적으로는 <b>같은 Query + SubprocessCLITransport</b>를 쓰고 항상 streaming 모드(<code>is_streaming_mode=True</code>)입니다. 차이는 수명 관리와 입력 방식입니다.</p>
  <table class="cmp">
    <tr><th></th><th>query()</th><th>ClaudeSDKClient</th></tr>
    <tr><td>형태</td><td>async generator 함수</td><td>async context manager 객체</td></tr>
    <tr><td>입력</td><td>시작할 때 전부 (str 또는 AsyncIterable)</td><td><code>client.query()</code>로 언제든 추가 전송</td></tr>
    <tr><td>stdin 종료</td><td>run이 끝나면 자동으로 닫음 (⑤)</td><td><code>disconnect()</code> 때까지 열려 있음</td></tr>
    <tr><td>런타임 제어</td><td>없음</td><td>interrupt, set_model, set_permission_mode, rewind_files, get_mcp_status, stop_task …</td></tr>
    <tr><td>종료/정리</td><td>generator finally에서 자동 <code>close()</code></td><td><code>__aexit__</code> / <code>disconnect()</code></td></tr>
    <tr><td>적합한 용도</td><td>일회성 질문, 배치, CI 스크립트</td><td>채팅 UI, 후속 질문, 인터럽트가 필요한 장기 세션</td></tr>
  </table>
</section>

</main>

<footer>
  materials/claude-agent-sdk-python (commit ddbc7c4) 소스를 읽고 정리했습니다. 줄 번호는 이 시점 기준입니다.
</footer>

<script>
/* ---------- 파일 분량 막대 ---------- */
(function(){
  const files = [
    ["types.py",3024,"pub"],["_internal/sessions.py",2252,"int"],["_internal/query.py",1283,"int"],
    ["transport/subprocess_cli.py",1193,"tr"],["_internal/session_mutations.py",962,"int"],
    ["__init__.py",824,"pub"],["client.py",631,"pub"],["_internal/session_resume.py",623,"int"],
    ["_internal/message_parser.py",401,"int"],["_internal/sdk_mcp_bridge.py",384,"int"],
    ["_internal/session_summary.py",232,"int"],["_internal/transcript_mirror_batcher.py",219,"int"],
    ["_internal/client.py",211,"int"],["_internal/session_store.py",194,"int"],
    ["_internal/_task_compat.py",188,"int"],["_internal/session_import.py",162,"int"],
    ["_internal/_mcp_compat.py",154,"int"],["_errors.py",134,"pub"],["query.py",132,"pub"],
    ["_internal/_client_app.py",93,"int"],["transport/__init__.py",87,"tr"]
  ];
  const hot = new Set(["query.py","_internal/client.py","_internal/query.py","transport/subprocess_cli.py","_internal/message_parser.py"]);
  const max = 3024, el = document.getElementById("bars");
  for (const [f,n,k] of files){
    const c = {pub:"var(--pub)",int:"var(--int)",tr:"var(--tr)"}[k];
    el.insertAdjacentHTML("beforeend",
      `<span class="f" style="${hot.has(f)?'font-weight:700':''}">${hot.has(f)?'★ ':''}${f}</span>`+
      `<span><span class="b" style="display:block;width:${(n/max*100).toFixed(1)}%;background:${c};opacity:${hot.has(f)?1:.45}"></span></span>`+
      `<span class="v">${n.toLocaleString()}</span>`);
  }
  el.insertAdjacentHTML("afterend",'<div class="legend"><span>★ = query() 호출 경로에 직접 등장하는 파일</span></div>');
})();

/* ---------- 시퀀스 다이어그램 ---------- */
(function(){
  const A = [
    {id:"U",  name:"사용자 코드",           sub:"async for …",           c:"--user"},
    {id:"Q",  name:"query()",               sub:"query.py",              c:"--pub"},
    {id:"IC", name:"InternalClient",        sub:"_internal/client.py",   c:"--int"},
    {id:"QY", name:"Query",                 sub:"_internal/query.py",    c:"--int"},
    {id:"T",  name:"SubprocessCLITransport",sub:"transport/subprocess_cli.py", c:"--tr"},
    {id:"C",  name:"claude CLI",            sub:"자식 프로세스",          c:"--cli"},
  ];
  const W=1100, x0=85, gap=(W-2*x0)/(A.length-1);
  const X={}; A.forEach((a,i)=>X[a.id]=x0+i*gap);

  // n: 단계 번호, k: call | ret | self | frame | endframe
  const S = [
    {k:"call", f:"U", t:"Q",  n:1, l:"query(prompt=\"…\", options=…)"},
    {k:"call", f:"Q", t:"IC", n:2, l:"InternalClient().process_query()"},
    {k:"self", f:"IC", n:3, l:"validate_session_store_options()"},
    {k:"self", f:"IC", n:4, l:"materialize_resume_session()  — resume+session_store일 때만"},
    {k:"self", f:"IC", n:5, l:"_configure_can_use_tool(options)"},
    {k:"call", f:"IC", t:"T", n:6, l:"SubprocessCLITransport(prompt, options)  →  connect()"},
    {k:"self", f:"T", n:7, l:"_find_cli() → _build_command()", left:true},
    {k:"call", f:"T", t:"C", n:8, l:"spawn: open_process()", c:"--cli"},
    {k:"call", f:"IC", t:"QY", n:9, l:"Query(is_streaming_mode=True, hooks, can_use_tool, sdk_mcp_servers…)"},
    {k:"call", f:"IC", t:"QY", n:10, l:"start()  → _read_messages 백그라운드 태스크"},
    {k:"call", f:"IC", t:"QY", n:11, l:"initialize()"},
    {k:"call", f:"QY", t:"C", n:12, l:"control_request {subtype:\"initialize\", hooks, agents…}", c:"--int"},
    {k:"ret",  f:"C", t:"QY", l:"control_response {subtype:\"success\"}"},
    {k:"call", f:"IC", t:"C", n:13, l:"write({type:\"user\", message:{content: prompt}})", c:"--pub"},
    {k:"call", f:"IC", t:"QY", n:14, l:"spawn_task(wait_for_result_and_end_input())"},
    {k:"frame", l:"loop  CLI가 출력하는 동안", from:"U", to:"C"},
    {k:"ret",  f:"C", t:"T",  n:15, l:"stdout: NDJSON 한 줄"},
    {k:"ret",  f:"T", t:"QY", l:"read_messages() → dict"},
    {k:"ret",  f:"QY", t:"IC", n:16, l:"receive_messages()  (메모리 스트림)"},
    {k:"ret",  f:"IC", t:"U", n:17, l:"parse_message() → Message  yield", c:"--pub", bold:true},
    {k:"endframe"},
    {k:"frame", l:"opt  훅/권한/MCP가 설정된 경우", from:"QY", to:"C"},
    {k:"ret",  f:"C", t:"QY", n:18, l:"control_request (can_use_tool / hook_callback / mcp_message)"},
    {k:"self", f:"QY", l:"사용자 콜백 실행", left:false},
    {k:"call", f:"QY", t:"C", l:"control_response", c:"--int"},
    {k:"endframe"},
    {k:"ret",  f:"C", t:"QY", n:19, l:"result  → run 종료 판정 (⑤)"},
    {k:"call", f:"QY", t:"C", n:20, l:"end_input()  — stdin EOF", c:"--tr"},
    {k:"ret",  f:"C", t:"QY", l:"프로세스 종료 → stdout EOF → {type:\"end\"}"},
    {k:"call", f:"IC", t:"QY", n:21, l:"finally: query.close()"},
    {k:"call", f:"QY", t:"T", l:"transport.close(): 5s 대기 → SIGTERM → SIGKILL"},
    {k:"self", f:"IC", n:22, l:"materialized.cleanup()  (임시 설정 디렉터리 삭제)"},
  ];

  const NS="http://www.w3.org/2000/svg", svg=document.getElementById("seqsvg");
  const mk=(tag,attrs,txt)=>{const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(txt!=null)e.textContent=txt;return e;};
  const top=78, rowH=36;
  let y=top+20;
  const layer=mk("g",{}), frames=mk("g",{}); svg.appendChild(frames); svg.appendChild(layer);
  const defs=mk("defs",{});
  ["#444","var(--pub)","var(--int)","var(--tr)","var(--cli)"].forEach((c,i)=>{
    const m=mk("marker",{id:"sq"+i,viewBox:"0 0 10 10",refX:9,refY:5,markerWidth:7,markerHeight:7,orient:"auto"});
    m.appendChild(mk("path",{d:"M0,0L10,5L0,10z",fill:c})); defs.appendChild(m);
  });
  svg.appendChild(defs);
  const mIdx=c=>({"--pub":1,"--int":2,"--tr":3,"--cli":4})[c]||0;
  const badge=(x,yy,n)=>{ layer.appendChild(mk("circle",{cx:x,cy:yy,r:10,fill:"#1f2328"})); layer.appendChild(mk("text",{x:x,y:yy+4,"text-anchor":"middle","font-size":11,"font-weight":700,fill:"#fff"},n)); };

  const open=[];
  for(const s of S){
    if(s.k==="frame"){ open.push({...s,y:y-6}); y+=22; continue; }
    if(s.k==="endframe"){
      const f=open.pop(), x1=X[f.from]-70, x2=X[f.to]+60, h=y-f.y-10;
      frames.appendChild(mk("rect",{x:x1,y:f.y,width:x2-x1,height:h,rx:6,fill:"rgba(0,0,0,.025)",stroke:"#aaa","stroke-dasharray":"5 4"}));
      const lw=f.l.length*7.4+18;
      frames.appendChild(mk("path",{d:`M${x1},${f.y} h${lw} v14 l-8,8 H${x1} z`,fill:"#ece9e2",stroke:"#aaa"}));
      frames.appendChild(mk("text",{x:x1+8,y:f.y+15,"font-size":11.5,"font-weight":600,fill:"#444"},f.l));
      y+=8; continue;
    }
    const col = s.c ? `var(${s.c})` : "#444";
    if(s.k==="self"){
      const x=X[s.f];
      layer.appendChild(mk("path",{d:`M${x},${y-6} h28 v14 h-26`,fill:"none",stroke:col,"stroke-width":1.4,"marker-end":`url(#sq${mIdx(s.c)})`}));
      if(s.left){
        layer.appendChild(mk("text",{x:x-14,y:y+5,"text-anchor":"end","font-size":12.5,fill:"#222"},s.l));
        if(s.n) badge(x-14-s.l.length*6.6-16,y,s.n);
      } else {
        layer.appendChild(mk("text",{x:x+36+(s.n?24:0),y:y+5,"font-size":12.5,fill:"#222"},s.l));
        if(s.n) badge(x+48,y+1,s.n);
      }
      y+=rowH; continue;
    }
    const x1=X[s.f], x2=X[s.t], dir=x2>x1?1:-1;
    layer.appendChild(mk("line",{x1:x1,y1:y,x2:x2-dir*2,y2:y,stroke:col,"stroke-width":s.bold?2.4:1.5,
      "stroke-dasharray":s.k==="ret"?"6 4":"", "marker-end":`url(#sq${mIdx(s.c)})`}));
    const lx = Math.min(x1,x2)+ (s.n?30:12);
    if(s.n) badge(Math.min(x1,x2)+16,y-11,s.n);
    layer.appendChild(mk("text",{x:lx,y:y-6,"font-size":12.5,fill:"#222","font-weight":s.bold?700:400},s.l));
    y+=rowH;
  }
  const H=y+10;
  // lifelines + headers (drawn under)
  const life=mk("g",{}); svg.insertBefore(life,frames);
  A.forEach(a=>{
    const x=X[a.id];
    life.appendChild(mk("line",{x1:x,y1:top,x2:x,y2:H,stroke:`var(${a.c})`,"stroke-width":1.2,"stroke-dasharray":"2 4",opacity:.8}));
    life.appendChild(mk("rect",{x:x-80,y:14,width:160,height:top-24,rx:8,fill:"#fff",stroke:`var(${a.c})`,"stroke-width":1.8}));
    life.appendChild(mk("text",{x:x,y:38,"text-anchor":"middle","font-size":13,"font-weight":700,fill:`var(${a.c})`},a.name));
    life.appendChild(mk("text",{x:x,y:56,"text-anchor":"middle","font-size":10.5,fill:"#666",class:"mono"},a.sub));
  });
  svg.setAttribute("viewBox",`0 0 ${W} ${H}`);

  /* ---------- 단계 표 ---------- */
  const R = [
    [1,"키워드 전용 인자 prompt / options / transport. options가 없으면 기본 ClaudeAgentOptions().","query.py:11, 124"],
    [2,"InternalClient를 새로 만들고 process_query()의 결과를 그대로 yield.","query.py:127-132 → _internal/client.py:34"],
    [3,"session_store 관련 옵션 조합을 subprocess 띄우기 전에 검증 (fail fast).","_internal/client.py:44"],
    [4,"resume/continue + session_store면 스토어에서 세션을 임시 CLAUDE_CONFIG_DIR로 복원. 커스텀 transport면 생략.","_internal/client.py:51 · session_resume.py:130"],
    [5,"can_use_tool 설정 검증·보정(TypeScript SDK와 동일 규칙).","_internal/client.py:81"],
    [6,"transport 인자가 없으면 SubprocessCLITransport 생성 후 connect().","_internal/client.py:89-98"],
    [7,"CLI 위치 탐색(_bundled → PATH → 알려진 경로) 및 argv 조립(⑥).","subprocess_cli.py:272, 519"],
    [8,"환경변수 병합 후 자식 프로세스 실행. stderr는 콜백이 있을 때만 PIPE.","subprocess_cli.py:746, 828"],
    [9,"mcp_servers 중 type=\"sdk\"만 추려 인프로세스 서버로 등록, agents를 dict로 변환. initialize 타임아웃은 max(CLAUDE_CODE_STREAM_CLOSE_TIMEOUT, 60s).","_internal/client.py:101-156"],
    [10,"stdout 읽기 태스크(_read_messages) 시작 — 이후 모든 수신은 여기서 라우팅(④).","_internal/query.py:419, 442"],
    [11,"훅 콜백마다 hook_N ID를 발급해 보관하고 ID만 CLI에 전달.","_internal/query.py:339-372"],
    [12,"control_request 전송 후 anyio.Event로 응답 대기. 응답은 읽기 태스크가 request_id로 매칭.","_internal/query.py:761-806"],
    [13,"문자열 prompt는 initialize 뒤에 user 메시지 JSON 한 줄로 stdin에 씀. (AsyncIterable이면 stream_input 태스크가 대신 씀)","_internal/client.py:181-201"],
    [14,"stdin을 언제 닫을지 판단하는 태스크를 백그라운드로 띄움(⑤).","_internal/client.py:198 · _internal/query.py:1108"],
    [15,"_LineFramer로 줄 단위 분리, 버퍼 상한 검사, json 파싱, CLI 버전 체크.","subprocess_cli.py:1056-1083"],
    [16,"제어 메시지는 걸러내고 일반 메시지만 메모리 스트림으로. end/error 센티넬 처리.","_internal/query.py:1190"],
    [17,"dict를 타입이 있는 Message dataclass로 변환. 모르는 type이면 None → 건너뜀.","_internal/client.py:204-207 · message_parser.py:50"],
    [18,"CLI가 권한 확인·훅·SDK MCP 도구 호출을 요청하면 콜백을 실행하고 결과를 stdin으로 회신.","_internal/query.py:631-759"],
    [19,"result 수신 시 transcript mirror flush, 세션 상태/진행 중 태스크를 보고 run 종료 이벤트 설정.","_internal/query.py:509-537"],
    [20,"stdin을 닫아 CLI에 입력 끝을 알림 → CLI가 세션 파일을 쓰고 종료.","_internal/query.py:1146 · subprocess_cli.py:1044"],
    [21,"shield된 close(): 자식 태스크 취소, MCP 브리지 종료, 읽기 태스크 정리, transport.close()(최대 ~20초, 단계적 종료).","_internal/client.py:210 · _internal/query.py:1204 · subprocess_cli.py:917"],
    [22,"process_query의 finally에서 inner generator를 먼저 aclose()해 프로세스를 끝낸 뒤 임시 디렉터리(자격증명 복사본 포함) 삭제.","_internal/client.py:58-71"],
  ];
  const tb=document.getElementById("steps");
  for(const [n,d,r] of R) tb.insertAdjacentHTML("beforeend",`<tr><td class="num"><span class="dot">${n}</span></td><td>${d}</td><td class="ref">${r}</td></tr>`);
})();
</script>
</body>
</html>
