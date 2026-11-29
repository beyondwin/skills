#!/usr/bin/env python3
"""Build a blind pairwise sheet for the user from holdout outputs.

usage: prepare_human.py <tag> --pairs D2:B,D2:A [--n 12]

Writes human/sheet.html (answers labelled 1 and 2 in random order; choices saved in the
browser and exported as JSON) and human/key.json (which arm is which; do not open before
judging). The sheet renders Markdown as plain preformatted text so formatting differences
stay visible but no renderer is needed.
"""
import argparse, html, json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag"); ap.add_argument("--pairs", default="D2:B,D2:A"); ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    cases = {c["id"]: c for c in json.loads((ROOT / "dataset/cases.json").read_text())["cases"]}
    rng = random.Random(20261128)
    items = []
    for pr in a.pairs.split(","):
        x, y = pr.split(":")
        rids = sorted({p.name for p in (ROOT / "runs" / a.tag / x).iterdir()} & {p.name for p in (ROOT / "runs" / a.tag / y).iterdir()})
        rids = [r for r in rids if r.endswith("-r1")]
        for rid in rids:
            items.append((x, y, rid))
    rng.shuffle(items)
    items = items[: a.n]
    out = ROOT / "human"
    out.mkdir(exist_ok=True)
    key, blocks = [], []
    for i, (x, y, rid) in enumerate(items, 1):
        first, second = (x, y) if rng.random() < 0.5 else (y, x)
        cid = rid.rsplit("-r", 1)[0]
        key.append({"item": i, "case": cid, "rid": rid, "answer1": first, "answer2": second})
        t1 = (ROOT / "runs" / a.tag / first / rid / "output.md").read_text()
        t2 = (ROOT / "runs" / a.tag / second / rid / "output.md").read_text()
        q = html.escape(cases[cid]["prompt"])
        blocks.append(f"""<section class="item" id="i{i}"><h2>{i}. <span class="q">{q}</span></h2>
<p class="mat">자료: <code>dataset/materials/{cases[cid]['materials']}</code></p>
<div class="pair"><article><h3>답 1</h3><pre>{html.escape(t1)}</pre></article><article><h3>답 2</h3><pre>{html.escape(t2)}</pre></article></div>
<fieldset><legend>어느 답이 나에게 더 쓸모 있나요?</legend>
{''.join(f'<label><input type="radio" name="w{i}" value="{v}"> {l}</label>' for v, l in [("1", "답 1"), ("2", "답 2"), ("tie", "비슷함")])}
<label class="note">이유(선택) <input type="text" name="n{i}" size="60"></label></fieldset></section>""")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>블라인드 비교 시트</title><style>
body{{font:15px/1.6 system-ui,sans-serif;margin:0 auto;max-width:1400px;padding:24px;color:#1b1f24;background:#fafafa}}
.pair{{display:grid;grid-template-columns:1fr 1fr;gap:16px}} article{{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:12px;max-height:70vh;overflow:auto}}
pre{{white-space:pre-wrap;font:13.5px/1.55 ui-monospace,Menlo,monospace}} .item{{margin:40px 0;padding-top:16px;border-top:2px solid #d0d7de}}
fieldset{{margin-top:12px;border:1px solid #d0d7de;border-radius:8px}} label{{margin-right:16px}} .q{{font-weight:600}} button{{font-size:15px;padding:8px 16px}}
@media (prefers-color-scheme: dark){{body{{background:#0d1117;color:#e6edf3}} article{{background:#161b22;border-color:#30363d}}}}
</style></head><body><h1>블라인드 비교 시트 ({len(items)}문항)</h1>
<p>각 문항에서 두 답 중 <b>내가 실제로 쓰고 싶은 쪽</b>을 고르세요. 어느 스킬이 만든 답인지는 <code>key.json</code>에만 있습니다. 다 고른 뒤 아래 버튼으로 결과를 내려받아 <code>human/answers.json</code>으로 저장하세요.</p>
{''.join(blocks)}
<p><button id="dl">결과 JSON 내려받기</button></p>
<script>
const KEY='into-eval-human';const st=JSON.parse(localStorage.getItem(KEY)||'{{}}');
document.querySelectorAll('input').forEach(el=>{{const k=el.name;if(el.type==='radio'){{if(st[k]===el.value)el.checked=true;el.onchange=()=>{{st[k]=el.value;localStorage.setItem(KEY,JSON.stringify(st))}}}}else{{el.value=st[k]||'';el.oninput=()=>{{st[k]=el.value;localStorage.setItem(KEY,JSON.stringify(st))}}}}}});
document.getElementById('dl').onclick=()=>{{const b=new Blob([JSON.stringify(st,null,1)],{{type:'application/json'}});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='answers.json';a.click()}};
</script></body></html>"""
    (out / "sheet.html").write_text(page)
    print(len(items), "items")


if __name__ == "__main__":
    main()
