#!/usr/bin/env python3
"""Build report/index.html (Korean) from results/report-data.json and the run outputs.

usage: build_report.py      (run report_data.py first)
Every number on the page comes from results/*.json; the narrative is in narrative.py.
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import svg as V
import narrative as N

ROOT = Path(__file__).resolve().parents[1]
D = json.loads((ROOT / "results/report-data.json").read_text())
H = D["holdout"]
ARMS = ["A", "B", "C", "D", "D2", "F", "E"]
esc = V.esc


def num(x, f="{:.3f}"):
    return "–" if x is None else f.format(x)


def arm_rows():
    rows = []
    for a in ARMS:
        v = H["arms"].get(a)
        if not v:
            continue
        rd = v["rubric_by_dim"]
        rows.append(f"<tr><th>{esc(V.ARM_LABEL[a])}</th><td>{v['n']}</td><td>{num(v['coverage_mean'])} ± {num(v['coverage_se'])}</td>"
                    f"<td>{num(v['rubric_mean'], '{:.2f}')}</td>" + "".join(f"<td>{num(rd.get(k), '{:.2f}')}</td>" for k in
                    ["intent", "mechanism", "critical", "structure_korean", "traceability"]) +
                    f"<td>{num(v['errors_per_answer'], '{:.1f}')} / {num(v['contradicted_per_answer'], '{:.1f}')}</td>"
                    f"<td>{num(v['errors_per_kchar'], '{:.2f}')}</td><td>{int(v['chars_median']):,}</td><td>${num(v['cost_median'], '{:.2f}')}</td>"
                    f"<td>{int(v['tokens_median'] or 0):,}</td><td>{num(v['secs_median'], '{:.0f}')}s</td></tr>")
    return "".join(rows)


def pair_chart(tag):
    rows = []
    for k, v in D[tag]["pairs_both"].items():
        a, b = k.split(">")
        rows.append((f"{a} vs {b}", [(f"둘 다 {a}", v[f"both_{a}"], V.ARM_VAR.get(a, "--accent")),
                                    ("판사 의존·동률", v["judge_dependent_or_tie"], "--muted"),
                                    (f"둘 다 {b}", v[f"both_{b}"], V.ARM_VAR.get(b, "--accent"))], v["n"]))
    return V.stack(rows, title="두 판사가 모두 동의한 쌍대 비교")


def pair_table(tag):
    out = []
    for k, v in D[tag]["pairs_both"].items():
        a, b = k.split(">")
        cx = D[tag]["pairs_codex"].get(k, {})
        cl = D[tag]["pairs_claude"].get(k, {})
        out.append(f"<tr><th>{a} vs {b}</th><td>{v['n']}</td><td>{v['both_' + a]}</td><td>{v['both_' + b]}</td><td>{v['judge_dependent_or_tie']}</td>"
                   f"<td>{num(cx.get('score'), '{:.2f}')} [{', '.join(num(x, '{:.2f}') for x in cx.get('wilson95', [None, None]))}]</td>"
                   f"<td>{num(cl.get('score'), '{:.2f}')} [{', '.join(num(x, '{:.2f}') for x in cl.get('wilson95', [None, None]))}]</td></tr>")
    return "".join(out)


def criteria_table(tag, pair):
    rows = []
    a, b = pair.split(":")
    for sub, name in [("pair", "Codex"), ("pair-claude", "Claude")]:
        c = D[tag]["criteria"].get(f"{sub}|{pair}")
        if not c:
            continue
        cells = []
        for k in ["accuracy", "depth", "intent", "readability", "winner"]:
            d = c[k]
            cells.append(f"<td>{d.get(a, 0)} : {d.get(b, 0)} <span class='dim'>({d.get('tie', 0)})</span></td>")
        rows.append(f"<tr><th>{name}</th>{''.join(cells)}</tr>")
    return "".join(rows)


def excerpt(tag, arm, rid, n=1500):
    t = (ROOT / "runs" / tag / arm / rid / "output.md").read_text()
    return esc(t[:n] + ("\n…(이하 생략, 전체는 이전 커밋 2f0ee9d의 runs/)" if len(t) > n else ""))


def per_case_heat():
    pc = H["per_case"]
    cases = sorted(pc)
    return V.heat(cases, ARMS, lambda c, a: pc[c].get(a), title="사례별 정답 사실 커버리지")


def main():
    arms_sorted = [a for a in ["A", "B", "C", "D", "D2", "F", "E"] if a in H["arms"]]
    cov_chart = V.hbar([(a, H["arms"][a]["coverage_mean"], H["arms"][a]["coverage_se"], "") for a in arms_sorted],
                       lo=0.4, hi=0.9, title="정답 사실 커버리지")
    crit_chart = V.hbar([(a, H["arms"][a]["rubric_by_dim"].get("critical"), None, "") for a in arms_sorted], lo=1, hi=5,
                        fmt="{:.2f}", title="비판적 판단 점수")
    trace_chart = V.hbar([(a, H["arms"][a]["rubric_by_dim"].get("traceability"), None, "") for a in arms_sorted], lo=1, hi=5,
                         fmt="{:.2f}", title="근거 추적 점수")
    cost_scatter = V.scatter([(a, H["arms"][a]["cost_median"], H["arms"][a]["coverage_mean"]) for a in arms_sorted if a != "E"],
                             "실행당 비용 중앙값 (USD, 정가 환산)", "커버리지", 0.35, 0.6, 0.6, 0.85, title="비용 대 커버리지")
    ctx = dict(D=D, H=H, V=V, esc=esc, num=num, arm_rows=arm_rows(), pair_chart=pair_chart("holdout"),
               pair_table=pair_table("holdout"), cov_chart=cov_chart, crit_chart=crit_chart, trace_chart=trace_chart,
               cost_scatter=cost_scatter, heat=per_case_heat(), criteria_table=criteria_table, excerpt=excerpt,
               dev2_pair_chart=pair_chart("dev2"), codex_pair_chart=pair_chart("codex-holdout"))
    page = N.render(ctx)
    out = ROOT / "report"
    out.mkdir(exist_ok=True)
    (out / "artifact.html").write_text(page)  # publish source: the Artifact tool adds the document skeleton
    head = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
    (out / "index.html").write_text(head + page.replace("<div class=\"wrap\">", "</head><body><div class=\"wrap\">", 1) + "</body></html>")
    print("wrote", out / "index.html", "and artifact.html", len(page), "bytes")


if __name__ == "__main__":
    main()
