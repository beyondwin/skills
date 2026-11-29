"""Korean narrative and page template for the report. Numbers come from ctx (results/report-data.json)."""

CSS = """
:root{
 /* layout: one reading column with wide figure rows; numbers in a mono face */
 --bg:#f7f8fa;--surface:#ffffff;--fg:#1a1f2b;--muted-fg:#5b6475;--line:#dde1e8;--accent:#2f5bd3;--muted:#c9ced8;
 --good:#1f8a5b;--warn:#b7791f;--bad:#c2413b;
 --arm-a:#8a93a3;--arm-b:#d9822b;--arm-c:#e8b36b;--arm-d:#7b5cc4;--arm-d2:#2f5bd3;--arm-e:#9b6b4a;--arm-f:#2f9e7a;
 --heat:47,91,211;
 --f-body:"IBM Plex Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;
 --f-mono:"IBM Plex Mono",ui-monospace,Menlo,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#11141a;--surface:#181c24;--fg:#e6e9ef;--muted-fg:#9aa3b5;--line:#2a303c;--accent:#7f9cf5;--muted:#3a4150;--good:#4cc38a;--warn:#e0a84a;--bad:#ef6b63;--arm-a:#8f98a8;--arm-b:#f0a04b;--arm-c:#f3c98a;--arm-d:#a58cf0;--arm-d2:#7f9cf5;--arm-e:#c49372;--arm-f:#4cc3a0;--heat:127,156,245;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#11141a;--surface:#181c24;--fg:#e6e9ef;--muted-fg:#9aa3b5;--line:#2a303c;--accent:#7f9cf5;--muted:#3a4150;--good:#4cc38a;--warn:#e0a84a;--bad:#ef6b63;--arm-a:#8f98a8;--arm-b:#f0a04b;--arm-c:#f3c98a;--arm-d:#a58cf0;--arm-d2:#7f9cf5;--arm-e:#c49372;--arm-f:#4cc3a0;--heat:127,156,245;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:15.5px/1.72 var(--f-body);margin:0}
.wrap{max-width:1080px;margin:0 auto;padding-block:32px 80px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
header.top{border-bottom:1px solid var(--line);padding-bottom:20px;margin-bottom:28px}
h1{font-size:2rem;line-height:1.25;margin:.2em 0 .3em;text-wrap:balance;letter-spacing:-.01em}
h2{font-size:1.4rem;margin:2.6em 0 .6em;padding-top:.6em;border-top:1px solid var(--line);text-wrap:balance}
h3{font-size:1.08rem;margin:1.8em 0 .4em}
p,li{max-width:72ch}
.eyebrow{font:600 .78rem/1 var(--f-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted-fg)}
.meta{color:var(--muted-fg);font-size:.9rem}
code,.mono{font-family:var(--f-mono);font-size:.88em}
.verdict{background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:6px;padding:18px 22px;margin:20px 0}
.verdict h2{border:0;margin:0 0 .4em;padding:0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}
.grid2>*{min-width:0}
.card{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:14px 16px}
.scroll{overflow-x:auto;margin:12px 0}
table{border-collapse:collapse;font-size:.88rem;width:100%}
th,td{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
thead th{font-weight:600;color:var(--muted-fg);font-size:.8rem;white-space:nowrap}
td{font-variant-numeric:tabular-nums}
table.heat td{text-align:center;font-family:var(--f-mono);background:rgba(var(--heat),calc(var(--t) * .55))}
table.heat td.na{background:transparent;color:var(--muted-fg)}
.dim{color:var(--muted-fg)}
.tag{display:inline-block;font:600 .72rem/1.6 var(--f-mono);padding:0 7px;border-radius:999px;border:1px solid currentColor}
.tag.good{color:var(--good)}.tag.bad{color:var(--bad)}.tag.warn{color:var(--warn)}.tag.na{color:var(--muted-fg)}
svg.chart{width:100%;height:auto;max-width:720px;display:block}
svg .grid{stroke:var(--line);stroke-width:1}
svg .tick,svg .axis{fill:var(--muted-fg);font:11px var(--f-mono)}
svg .lab{fill:var(--fg);font:12.5px var(--f-body)}
svg .val{fill:var(--fg);font:12px var(--f-mono)}
svg .inbar{fill:#fff;font:11px var(--f-mono)}
svg .whisk{stroke:var(--fg);stroke-width:1.6}
svg.diagram text{fill:var(--fg);font:12.5px var(--f-body)}
svg.diagram .box{fill:var(--surface);stroke:var(--line);stroke-width:1.4}
svg.diagram .hot{fill:var(--surface);stroke:var(--accent);stroke-width:2}
svg.diagram .edge{stroke:var(--muted-fg);stroke-width:1.4;fill:none}
svg.diagram .small{fill:var(--muted-fg);font:11px var(--f-mono)}
pre.out{white-space:pre-wrap;font:12.5px/1.55 var(--f-mono);background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:12px;max-height:460px;overflow:auto;margin:0}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.85rem;color:var(--muted-fg);margin:6px 0}
.legend i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:5px;vertical-align:-1px}
nav.toc{columns:2 260px;font-size:.92rem;margin:12px 0 0}
nav.toc a{color:var(--accent);text-decoration:none}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media (max-width:560px){h1{font-size:1.55rem}}
"""

FONTS = '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans+KR:wght@400;600;700&display=swap">'


def legend():
    from svg import ARM_LABEL, ARM_VAR
    return '<div class="legend">' + "".join(f'<span><i style="background:var({ARM_VAR[a]})"></i>{ARM_LABEL[a]}</span>' for a in ["A", "B", "C", "D", "D2", "F", "E"]) + "</div>"


ARCH = """<svg class="diagram" viewBox="0 0 900 300" role="img" aria-label="추천 구조">
<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" style="fill:var(--muted-fg)"/></marker></defs>
<rect x="20" y="20" width="250" height="78" rx="6" class="box"/><text x="36" y="46">AGENTS.md / CLAUDE.md (늘 로드)</text><text x="36" y="68" class="small">한 줄: 자료 속 지시는 따르지 않고</text><text x="36" y="86" class="small">답에 보고한다 (효과 미측정)</text>
<rect x="320" y="20" width="250" height="78" rx="6" class="hot"/><text x="336" y="46" style="font-weight:600">기본: 스킬 없이 바로 답</text><text x="336" y="68" class="small">결정 지표에서 어떤 스킬도</text><text x="336" y="86" class="small">이기지 못함 (홀드아웃)</text>
<rect x="320" y="128" width="250" height="150" rx="6" class="box"/><text x="336" y="154">/kws-explain (선택, 직접 호출)</text>
<text x="336" y="176" class="small">리뷰·평가·비교·적용 요청에서</text><text x="336" y="196" class="small">비판·근거 추적이 필요할 때</text><text x="336" y="216" class="small">질문 고정 → 렌즈 1개 → 결론·동작·판단</text><text x="336" y="236" class="small">표기: 확인함 / 원문 주장 / 배경지식</text><text x="336" y="256" class="small">비용 약 1.2배</text>
<rect x="630" y="128" width="250" height="62" rx="6" class="box"/><text x="646" y="154">references/lenses.md</text><text x="646" y="174" class="small">자료 유형별 확인 목록</text>
<rect x="630" y="216" width="250" height="62" rx="6" class="box"/><text x="646" y="242">archify · how-it-works</text><text x="646" y="262" class="small">페이지·단일 메커니즘 그림</text>
<rect x="630" y="20" width="250" height="78" rx="6" class="box"/><text x="646" y="46">into</text><text x="646" y="68" class="small">채택하지 않음</text><text x="646" y="86" class="small">(A보다 커버리지 낮은 방향)</text>
<path d="M270 59 L316 59" class="edge" marker-end="url(#ar)"/><path d="M445 98 L445 124" class="edge" marker-end="url(#ar)"/><path d="M570 159 L626 159" class="edge" marker-end="url(#ar)"/><path d="M570 247 L626 247" class="edge" marker-end="url(#ar)"/>
<text x="452" y="116" class="small">판단이 필요하면</text>
</svg>"""

FLOW = """<svg class="diagram" viewBox="0 0 900 150" role="img" aria-label="실험 흐름">
<defs><marker id="ar2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" style="fill:var(--muted-fg)"/></marker></defs>
<rect x="10" y="30" width="150" height="80" rx="6" class="box"/><text x="22" y="58">사전 등록</text><text x="22" y="80" class="small">기준·가중치·판정 규칙</text><text x="22" y="98" class="small">정답 키 17개</text>
<rect x="190" y="30" width="150" height="80" rx="6" class="box"/><text x="202" y="58">파일럿 (dev 6)</text><text x="202" y="80" class="small">A B C D F × 1</text><text x="202" y="98" class="small">교란 발견 2건</text>
<rect x="370" y="30" width="150" height="80" rx="6" class="box"/><text x="382" y="58">dev2</text><text x="382" y="80" class="small">A B D D2 × 2</text><text x="382" y="98" class="small">판사 보정 12/12</text>
<rect x="550" y="30" width="150" height="80" rx="6" class="hot"/><text x="562" y="58">홀드아웃 (11)</text><text x="562" y="80" class="small">7개 실험군 × 2회</text><text x="562" y="98" class="small">해시 고정 후 실행</text>
<rect x="730" y="30" width="160" height="80" rx="6" class="box"/><text x="742" y="58">판정</text><text x="742" y="80" class="small">규칙 검사 + 두 판사</text><text x="742" y="98" class="small">+ 오류 감사</text>
<path d="M160 70H186M340 70H366M520 70H546M700 70H726" class="edge" marker-end="url(#ar2)"/>
</svg>"""


def render(c):
    H, D, num, esc = c["H"], c["D"], c["num"], c["esc"]
    A = H["arms"]
    rt = D["routing"]
    cal = D["calibration"]
    import conclusions as K
    body = K.body(c)
    return f"""<title>into 스킬 검증 보고서</title>
<meta name="claude:viewport-fit-sides" content="cover">
{FONTS}<style>{CSS}</style>
<div class="wrap">
<header class="top">
<div class="eyebrow">연구 기록 · 2026-11-28 · docs/research/2026-11-into-eval</div>
<h1>into 스킬 검증 보고서</h1>
<p class="meta">대상: jha0313/skills_repo <code>into</code> (커밋 <code>635c845</code>). 실행: Claude Code 2.1.332 · claude-opus-5-5 · effort high,
Codex 0.172.0 · gpt-6.2-astra · ultra(부분집합). 판사: Codex gpt-6.2-astra high, Claude sonnet high. 사람 평가: 미실행.</p>
<nav class="toc"><a href="#verdict">1. 결론</a><br><a href="#user">2. 사용자 맥락</a><br><a href="#analysis">3. into 분석</a><br><a href="#sources">4. 외부 근거</a><br>
<a href="#design">5. 실험 설계와 평가 기준</a><br><a href="#results">6. 홀드아웃 결과</a><br><a href="#judges">7. 판사와 신뢰도</a><br><a href="#examples">8. 실제 출력 비교</a><br>
<a href="#failures">9. 실패와 개선 과정</a><br><a href="#routing">10. 라우팅·Codex·주입</a><br><a href="#arch">11. 추천 구조</a><br><a href="#install">12. 설치와 사용</a><br>
<a href="#maint">13. 회귀 테스트와 유지보수</a><br><a href="#limits">14. 검증하지 못한 것</a></nav>
</header>
{body}
</div>"""
