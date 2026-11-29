[채팅 답]
저장소 루트에 `repo-map.html`을 만들었습니다. 다만 화면에 띄워 보지는 못했습니다. 헤드리스 Chrome으로 렌더링하려 했는데 샌드박스가 Chrome의 프로필 폴더 접근을 막았습니다. 마크업이 제대로 닫혔는지만 파서로 확인했고, 실제 모양은 직접 열어 봐 주세요: `open repo-map.html`

**페이지 구성**
- **한 줄 요약:** 이 SDK는 Claude Code CLI를 자식 프로세스로 띄우고, stdin/stdout으로 JSON 줄을 주고받아 결과를 `Message` 객체로 돌려줍니다. 모델 API를 직접 부르지 않습니다. `src/`에는 HTTP 클라이언트가 없습니다.
- **구조 그림 (SVG 한 장, 상자 5개):**
  - 상자는 하는 일 기준입니다: 입구 `query()` → 준비·번역 `InternalClient` → 교통정리 `Query` → 통로 `SubprocessCLITransport` → 일하는 쪽 `claude CLI`.
  - 가는 길은 위쪽 화살표, 돌아오는 길은 아래쪽 화살표입니다. 선마다 오가는 것(prompt, initialize, JSON 한 줄, dict, Message)을 적었습니다.
  - 점선은 CLI가 거꾸로 묻는 길입니다. 권한 확인·훅·MCP 요청(`control_request`)이 오면 파이썬 콜백을 돌리고 `control_response`를 돌려준 뒤 다시 ⑤로 갑니다.
- **요청 하나 따라가기 (5단계):** `query.py` 독스트링에 있는 `query(prompt="What is the capital of France?")`를 따라갑니다. 단계 번호는 그림의 화살표 번호와 같습니다. 단계는 입구 → CLI 띄우기 → initialize 악수 → stdin에 질문 쓰기 → stdout 받아 `parse_message` 순서이고, 단계마다 파일:줄을 달았습니다.
- **기억할 것 3가지:**
  1. `query()`도 안에서는 늘 스트리밍 모드입니다. 문자열 프롬프트도 CLI 인자가 아니라 stdin JSON 한 줄로 보냅니다.
  2. 권한 콜백·훅·SDK MCP 도구는 파이썬 쪽에서 돕니다. 그래서 이 중 하나라도 있으면 run이 끝날 때까지 stdin을 닫지 않습니다.
  3. `transport=`를 직접 넘기면 CLI 플래그가 되는 옵션(model, cwd, permission mode 등)이 적용되지 않고, 저장된 세션 이어 가기도 건너뜁니다.

**읽은 범위:** `query()` 경로에 있는 파일(`query.py`, `_internal/client.py`, `_internal/query.py`, `subprocess_cli.py`, `message_parser.py`)의 해당 부분만 읽었습니다. 세션 저장소 쪽 파일, `sdk_mcp_bridge.py`, `types.py` 본문, tests·examples는 읽지 않았고, 페이지 맨 아래에도 그렇게 적어 두었습니다.

기본 단계인 '간단히'로 만들었습니다. 폴더·파일별로 "X는 어디 있나"를 찾는 코드 지도 표와 상황별 동작 표가 필요하면 '자세히'로 다시 만들 수 있습니다. 그 부분은 접어 둔 칸으로 들어갑니다.

[작성한 HTML 파일 repo-map.html 원문]
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>claude-agent-sdk-python 지도 — query() 한 번 따라가기</title>
<style>
  :root {
    --ink: #1f2328; --muted: #57606a; --line: #d0d7de; --bg: #f6f8fa;
    --a: #0969da; --a-bg: #ddf4ff; --b: #8250df; --b-bg: #fbefff;
    --c: #bf3989; --c-bg: #ffeff7; --d: #1a7f37; --d-bg: #dafbe1;
    --e: #9a6700; --e-bg: #fff8c5;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", sans-serif; color: var(--ink); background: #fff; }
  main { max-width: 1120px; margin: 0 auto; padding: 32px 20px 48px; }
  h1 { font-size: 22px; margin: 0 0 6px; }
  h2 { font-size: 17px; margin: 36px 0 12px; padding-bottom: 6px; border-bottom: 1px solid var(--line); }
  .lead { font-size: 17px; margin: 0 0 4px; }
  .sub { color: var(--muted); margin: 0; }
  code, .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em; }
  code { background: var(--bg); padding: 1px 5px; border-radius: 4px; }
  .figure { border: 1px solid var(--line); border-radius: 10px; padding: 12px; background: #fff; overflow-x: auto; }
  svg { display: block; width: 100%; min-width: 860px; height: auto; }
  .caption { color: var(--muted); font-size: 13px; margin: 8px 4px 0; }

  .steps { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
  @media (max-width: 900px) { .steps { grid-template-columns: 1fr; } }
  .step { border: 1px solid var(--line); border-radius: 10px; padding: 12px; background: var(--bg); }
  .step .n { display: inline-flex; width: 26px; height: 26px; border-radius: 50%; align-items: center; justify-content: center; color: #fff; font-weight: 700; font-size: 14px; margin-right: 6px; }
  .step h3 { font-size: 15px; margin: 0 0 6px; display: flex; align-items: center; }
  .step p { margin: 0 0 8px; font-size: 14px; }
  .step .where { font-size: 12px; color: var(--muted); margin: 0; word-break: break-all; }
  .ex { border-left: 3px solid var(--a); background: var(--a-bg); padding: 8px 12px; border-radius: 0 8px 8px 0; margin: 0 0 12px; font-size: 14px; }

  .remember { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
  .remember li { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
  .remember b { display: block; margin-bottom: 2px; }
  .remember .where { font-size: 12px; color: var(--muted); }
  footer { margin-top: 36px; font-size: 13px; color: var(--muted); border-top: 1px solid var(--line); padding-top: 12px; }
</style>
</head>
<body>
<main>

<h1>claude-agent-sdk-python 지도</h1>
<p class="lead">파이썬 코드에서 Claude Code CLI를 자식 프로세스로 띄우고, 그 프로세스와 JSON 줄을 주고받아 결과를 <code>Message</code> 객체로 돌려주는 라이브러리입니다.</p>
<p class="sub">이 SDK는 모델 API를 직접 부르지 않습니다. <code>src/</code>에는 HTTP 클라이언트가 없고, 모델과 이야기하는 일은 CLI 프로세스가 맡습니다.</p>

<!-- ───────────── 전체 구조 ───────────── -->
<h2>전체 구조: 다섯 상자</h2>
<div class="figure">
<svg viewBox="0 0 1240 400" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system, 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif">
  <defs>
    <marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="#57606a"/>
    </marker>
    <marker id="ahc" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="#bf3989"/>
    </marker>
  </defs>

  <!-- lane labels -->
  <text x="20" y="22" font-size="12" fill="#57606a">가는 길 →  (위쪽 화살표)</text>
  <text x="20" y="388" font-size="12" fill="#57606a">← 돌아오는 길 (아래쪽 화살표) · 점선 = CLI가 거꾸로 묻는 일</text>

  <!-- SDK boundary -->
  <rect x="8" y="34" width="958" height="226" rx="12" fill="none" stroke="#d0d7de" stroke-dasharray="4 4"/>
  <text x="18" y="50" font-size="11" fill="#57606a">파이썬 프로세스 안 (src/claude_agent_sdk/)</text>

  <!-- Box 1: 입구 -->
  <rect x="20" y="62" width="150" height="160" rx="10" fill="#ddf4ff" stroke="#0969da" stroke-width="1.5"/>
  <text x="95" y="88" text-anchor="middle" font-size="15" font-weight="700" fill="#0969da">입구</text>
  <text x="95" y="112" text-anchor="middle" font-size="14" font-family="ui-monospace, Menlo, monospace">query()</text>
  <text x="95" y="136" text-anchor="middle" font-size="12" fill="#1f2328">옵션 기본값을 채우고</text>
  <text x="95" y="152" text-anchor="middle" font-size="12" fill="#1f2328">Message를 하나씩 yield</text>
  <text x="95" y="182" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">query.py</text>
  <text x="95" y="200" text-anchor="middle" font-size="10" fill="#57606a">(대화형은 client.py의</text>
  <text x="95" y="213" text-anchor="middle" font-size="10" fill="#57606a">ClaudeSDKClient)</text>

  <!-- Box 2: 준비 -->
  <rect x="282" y="62" width="150" height="160" rx="10" fill="#fbefff" stroke="#8250df" stroke-width="1.5"/>
  <text x="357" y="88" text-anchor="middle" font-size="15" font-weight="700" fill="#8250df">준비 · 번역</text>
  <text x="357" y="112" text-anchor="middle" font-size="13" font-family="ui-monospace, Menlo, monospace">InternalClient</text>
  <text x="357" y="136" text-anchor="middle" font-size="12">옵션 검사, 부품 조립,</text>
  <text x="357" y="152" text-anchor="middle" font-size="12">dict → Message 변환</text>
  <text x="357" y="168" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">(parse_message)</text>
  <text x="357" y="194" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">_internal/client.py</text>
  <text x="357" y="209" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">_internal/message_parser.py</text>

  <!-- Box 3: 교통정리 -->
  <rect x="544" y="62" width="150" height="160" rx="10" fill="#ffeff7" stroke="#bf3989" stroke-width="1.5"/>
  <text x="619" y="88" text-anchor="middle" font-size="15" font-weight="700" fill="#bf3989">교통정리</text>
  <text x="619" y="112" text-anchor="middle" font-size="14" font-family="ui-monospace, Menlo, monospace">Query</text>
  <text x="619" y="136" text-anchor="middle" font-size="12">initialize 악수,</text>
  <text x="619" y="152" text-anchor="middle" font-size="12">control_* 는 가로채고</text>
  <text x="619" y="168" text-anchor="middle" font-size="12">나머지는 큐(100칸)로</text>
  <text x="619" y="200" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">_internal/query.py</text>

  <!-- Box 4: 통로 -->
  <rect x="806" y="62" width="150" height="160" rx="10" fill="#dafbe1" stroke="#1a7f37" stroke-width="1.5"/>
  <text x="881" y="88" text-anchor="middle" font-size="15" font-weight="700" fill="#1a7f37">통로</text>
  <text x="881" y="112" text-anchor="middle" font-size="11.5" font-family="ui-monospace, Menlo, monospace">SubprocessCLITransport</text>
  <text x="881" y="136" text-anchor="middle" font-size="12">CLI를 찾아 띄우고</text>
  <text x="881" y="152" text-anchor="middle" font-size="12">stdin에 쓰고</text>
  <text x="881" y="168" text-anchor="middle" font-size="12">stdout을 줄로 읽음</text>
  <text x="881" y="194" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">_internal/transport/</text>
  <text x="881" y="209" text-anchor="middle" font-size="11" fill="#57606a" font-family="ui-monospace, Menlo, monospace">subprocess_cli.py</text>

  <!-- Box 5: CLI -->
  <rect x="1068" y="62" width="150" height="160" rx="10" fill="#fff8c5" stroke="#9a6700" stroke-width="1.5" stroke-dasharray="6 3"/>
  <text x="1143" y="88" text-anchor="middle" font-size="15" font-weight="700" fill="#9a6700">일하는 쪽</text>
  <text x="1143" y="112" text-anchor="middle" font-size="14" font-family="ui-monospace, Menlo, monospace">claude CLI</text>
  <text x="1143" y="136" text-anchor="middle" font-size="12">자식 프로세스.</text>
  <text x="1143" y="152" text-anchor="middle" font-size="12">모델 호출·도구 실행은</text>
  <text x="1143" y="168" text-anchor="middle" font-size="12">여기서 함</text>
  <text x="1143" y="194" text-anchor="middle" font-size="11" fill="#57606a">번들(_bundled/) 먼저,</text>
  <text x="1143" y="209" text-anchor="middle" font-size="11" fill="#57606a">없으면 PATH</text>

  <!-- forward arrows (y=100) -->
  <g stroke="#57606a" stroke-width="1.6" fill="none" marker-end="url(#ah)">
    <line x1="172" y1="100" x2="280" y2="100"/>
    <line x1="434" y1="100" x2="542" y2="100"/>
    <line x1="696" y1="100" x2="804" y2="100"/>
    <line x1="958" y1="100" x2="1066" y2="100"/>
  </g>
  <g font-size="11" fill="#1f2328" text-anchor="middle">
    <text x="226" y="82">① prompt, options</text>
    <text x="488" y="76">② transport,</text>
    <text x="488" y="90">콜백·hooks·MCP</text>
    <text x="750" y="76">③ initialize 요청</text>
    <text x="750" y="90">④ user 메시지</text>
    <text x="1012" y="62">② 띄우기(플래그)</text>
    <text x="1012" y="76">③④ stdin에</text>
    <text x="1012" y="90">JSON 한 줄씩</text>
  </g>

  <!-- return arrows (y=190) -->
  <g stroke="#57606a" stroke-width="1.6" fill="none" marker-end="url(#ah)">
    <line x1="1066" y1="190" x2="958" y2="190"/>
    <line x1="804" y1="190" x2="696" y2="190"/>
    <line x1="542" y1="190" x2="434" y2="190"/>
    <line x1="280" y1="190" x2="172" y2="190"/>
  </g>
  <g font-size="11" fill="#1f2328" text-anchor="middle">
    <text x="1012" y="208">⑤ stdout 한 줄</text>
    <text x="1012" y="222">(NDJSON)</text>
    <text x="750" y="208">⑤ dict</text>
    <text x="488" y="208">⑤ dict (큐에서)</text>
    <text x="226" y="208">⑤ Message</text>
  </g>

  <!-- control loop: CLI asks back (dashed) -->
  <g fill="none" stroke="#bf3989" stroke-width="1.6" stroke-dasharray="5 4">
    <path d="M1143,224 L1143,292 L629,292 L629,226" marker-end="url(#ahc)"/>
    <path d="M609,226 L609,336 L1133,336 L1133,224" marker-end="url(#ahc)"/>
  </g>
  <rect x="700" y="278" width="370" height="26" rx="6" fill="#fff"/>
  <text x="885" y="296" text-anchor="middle" font-size="12" fill="#bf3989">control_request: can_use_tool · hook_callback · mcp_message</text>
  <rect x="660" y="322" width="450" height="26" rx="6" fill="#fff"/>
  <text x="885" y="340" text-anchor="middle" font-size="12" fill="#bf3989">파이썬 콜백을 돌린 뒤 control_response → 다시 ⑤로</text>
  <text x="619" y="365" text-anchor="middle" font-size="11" fill="#57606a">(이 길도 통로를 지납니다)</text>
</svg>
</div>
<p class="caption">번호는 아래 「요청 하나 따라가기」의 단계 번호와 같습니다. <code>ClaudeSDKClient</code>도 같은 <code>Query</code>와 <code>SubprocessCLITransport</code>를 씁니다(<span class="mono">client.py:163, 208</span>).</p>

<!-- ───────────── 요청 하나 따라가기 ───────────── -->
<h2>요청 하나 따라가기</h2>
<p class="ex">따라갈 예: <code>async for m in query(prompt="What is the capital of France?"): print(m)</code> — <span class="mono">query.py</span> 독스트링에 있는 예입니다.</p>

<div class="steps">
  <div class="step">
    <h3><span class="n" style="background:#0969da">1</span>입구</h3>
    <p><code>options</code>가 없으니 <code>ClaudeAgentOptions()</code> 기본값을 만들고, <code>InternalClient().process_query()</code>에 넘깁니다.</p>
    <p class="where">query.py:124–132</p>
  </div>
  <div class="step">
    <h3><span class="n" style="background:#8250df">2</span>준비하고 CLI 띄우기</h3>
    <p>세션 저장소 옵션을 검사하고, <code>SubprocessCLITransport</code>를 만들어 <code>connect()</code>합니다. CLI를 찾아 <code>claude --output-format stream-json --verbose … --input-format stream-json</code>으로 띄웁니다.</p>
    <p class="where">_internal/client.py:44–98 · subprocess_cli.py:272, 523, 742, 828</p>
  </div>
  <div class="step">
    <h3><span class="n" style="background:#bf3989">3</span>악수</h3>
    <p><code>Query.start()</code>가 stdout 읽기 작업을 띄우고, <code>initialize()</code>가 hooks·agents 등을 control_request로 보낸 뒤 답을 기다립니다. 기다리는 한도는 60초 이상입니다.</p>
    <p class="where">_internal/client.py:132–178 · _internal/query.py:339, 419</p>
  </div>
  <div class="step">
    <h3><span class="n" style="background:#1a7f37">4</span>질문 보내기</h3>
    <p>문자열 프롬프트를 <code>{"type":"user", "message":{…}}</code> JSON 한 줄로 stdin에 씁니다. 그다음 result가 오면 stdin을 닫는 작업을 따로 띄웁니다.</p>
    <p class="where">_internal/client.py:181–198 · _internal/query.py:1108</p>
  </div>
  <div class="step">
    <h3><span class="n" style="background:#9a6700">5</span>답 받기</h3>
    <p>CLI가 stdout에 쓴 줄을 통로가 dict로 바꿉니다. <code>Query</code>는 control_* 를 빼고 큐에 넣습니다. <code>parse_message</code>가 <code>AssistantMessage</code>, <code>ResultMessage</code> 같은 객체로 바꿔 yield합니다. 모르는 type은 건너뜁니다. 끝나면 <code>query.close()</code>가 프로세스를 닫습니다.</p>
    <p class="where">subprocess_cli.py:1056 · _internal/query.py:442, 1190 · message_parser.py:50, 400 · _internal/client.py:204–211</p>
  </div>
</div>

<!-- ───────────── 기억할 것 ───────────── -->
<h2>기억할 것</h2>
<ul class="remember">
  <li>
    <b>query()도 안에서는 늘 스트리밍 모드입니다.</b>
    문자열 프롬프트도 CLI 인자로 넘기지 않고, initialize 뒤에 stdin으로 JSON 한 줄을 씁니다. 그래서 agents 같은 큰 설정도 initialize 요청에 실려 갑니다.
    <div class="where">_internal/client.py:137–142, 181–197 · subprocess_cli.py:740–742</div>
  </li>
  <li>
    <b>권한 콜백·훅·SDK MCP 도구는 파이썬 쪽에서 돕니다.</b>
    CLI가 control_request를 보내면 <code>Query</code>가 콜백을 돌리고 control_response를 돌려줍니다(그림의 점선). 그래서 이 셋 중 하나라도 있으면 result가 와도 run이 끝날 때까지 stdin을 닫지 않습니다.
    <div class="where">_internal/query.py:466–471, 631–760, 1096–1146</div>
  </li>
  <li>
    <b><code>transport=</code>를 직접 넘기면 옵션 일부가 빠집니다.</b>
    model, cwd, permission mode처럼 CLI 플래그가 되는 옵션은 직접 만든 transport에 적용되지 않습니다. 저장소에서 세션을 불러와 이어 가기(store-backed resume)도 건너뜁니다.
    <div class="where">query.py 독스트링 · _internal/client.py:51–53</div>
  </li>
</ul>

<footer>
  읽은 것: <span class="mono">query.py</span>, <span class="mono">_internal/client.py</span> 전체, <span class="mono">_internal/query.py</span>의 initialize·읽기 루프·입력 종료 부분, <span class="mono">transport/subprocess_cli.py</span>의 CLI 찾기·명령 조립·입출력 부분, <span class="mono">message_parser.py</span> 입구, <span class="mono">client.py</span> 연결 부분, README·CLAUDE.md 앞부분.
  못 읽은 것: 세션 저장소(<span class="mono">session_*.py</span>, <span class="mono">sessions.py</span>), <span class="mono">sdk_mcp_bridge.py</span>, <span class="mono">types.py</span> 본문, tests·e2e-tests·examples.
</footer>

</main>
</body>
</html>
