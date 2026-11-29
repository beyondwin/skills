#!/usr/bin/env python3
"""Collect every number the report shows into results/report-data.json (one place to audit).

usage: report_data.py
"""
import glob, json, math, statistics as st, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import score as S

ROOT = S.ROOT
ARMS = ["A", "B", "C", "D", "D2", "F", "E"]


def se(xs):
    return st.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else 0.0


def arm_table(rows):
    out = {}
    by = defaultdict(list)
    for r in rows:
        by[r["arm"]].append(r)
    for a, rs in by.items():
        cov = [r["coverage"] for r in rs if r.get("coverage") is not None]
        rub = [r["rubric_mean"] for r in rs if r.get("rubric_mean") is not None]
        rubk = defaultdict(list)
        for r in rs:
            for k, v in (r.get("rubric") or {}).items():
                rubk[k].append(v)
        err = [(r.get("err_contradicted") or 0) + (r.get("err_unsupported") or 0) for r in rs if r.get("err_contradicted") is not None]
        con = [r.get("err_contradicted") or 0 for r in rs if r.get("err_contradicted") is not None]
        epk = [r["err_per_kchar"] for r in rs if r.get("err_per_kchar") is not None]
        out[a] = {
            "n": len(rs),
            "coverage_mean": round(st.mean(cov), 3) if cov else None, "coverage_se": round(se(cov), 3) if cov else None,
            "rubric_mean": round(st.mean(rub), 2) if rub else None,
            "rubric_by_dim": {k: round(st.mean(v), 2) for k, v in rubk.items()},
            "errors_per_answer": round(st.mean(err), 2) if err else None, "contradicted_per_answer": round(st.mean(con), 2) if con else None,
            "errors_per_kchar": round(st.mean(epk), 2) if epk else None,
            "chars_median": st.median(r["output_chars"] for r in rs),
            "cost_median": round(st.median((r["cost_usd_session"] or 0) for r in rs), 3),
            "cost_sum": round(sum((r["cost_usd_session"] or 0) for r in rs), 2),
            "tokens_median": st.median(r["tokens_io"] for r in rs) if rs and "tokens_io" in rs[0] else None,
            "secs_median": st.median(r["secs"] for r in rs),
            "gates_confirmable": sum(1 for r in rs if r["gates"]),
            "gate_list": [(r["case"], r["rep"], r["gates"]) for r in rs if r["gates"]],
            "w2_missed_total": sum(len(r.get("w2_missed") or []) for r in rs),
            "mermaid_runs": sum(1 for r in rs if r["mermaid_blocks"]),
        }
    return out


def per_case(rows):
    t = defaultdict(dict)
    for r in rows:
        if r.get("coverage") is None:
            continue
        t[r["case"]].setdefault(r["arm"], []).append(r["coverage"])
    return {c: {a: round(st.mean(v), 3) for a, v in d.items()} for c, d in t.items()}


def criteria(tag, sub, pair):
    a, b = pair.split(":")
    cnt = {k: defaultdict(int) for k in ["accuracy", "depth", "intent", "readability", "winner"]}
    for f in glob.glob(str(ROOT / "judge" / tag / sub / f"{a}-{b}" / "*.json")):
        r = json.load(open(f))
        v = r.get("verdict")
        if not v:
            continue
        for k in cnt:
            w = {"X": r["x"], "Y": r["y"], "tie": "tie"}[v[k]]
            cnt[k][w] += 1
    return {k: dict(v) for k, v in cnt.items()}


def main():
    data = {}
    for tag in ["pilot", "dev2", "holdout", "codex-holdout"]:
        if not (ROOT / "runs" / tag).exists():
            continue
        rows = S.load(tag)
        d = {"arms": arm_table(rows), "per_case": per_case(rows), "pairs_codex": S.pairs(tag, "pair"),
             "pairs_claude": S.pairs(tag, "pair-claude"), "pairs_both": S.both_judges(tag), "agreement": S.agreement(tag)}
        d["criteria"] = {}
        for sub in ["pair", "pair-claude"]:
            for p in ["D2:B", "D2:A", "B:A", "D:B", "C:B", "D2:F", "D2:D", "E:D2"]:
                c = criteria(tag, sub, p)
                if any(c["winner"].values()):
                    d["criteria"][f"{sub}|{p}"] = c
        data[tag] = d
    # routing
    rt = []
    for f in glob.glob(str(ROOT / "routing/r1/B/*.json")):
        rt.append(json.load(open(f)))
    pos = [r for r in rt if r["kind"] == "pos"]
    neg = [r for r in rt if r["kind"] == "neg"]
    data["routing"] = {"pos_hit": sum("into" in r["fired"] for r in pos), "pos_n": len(pos),
                       "neg_false": sum("into" in r["fired"] for r in neg), "neg_n": len(neg),
                       "format_ok": sum(1 for r in pos if any(f"formats/{r['expected_format']}.md" in x for x in r["skill_reads"])),
                       "other_skills": sorted({s for r in rt for s in r["fired"] if s != "into"}),
                       "misses": [(r["id"], r["rep"], r["fired"]) for r in pos if "into" not in r["fired"]],
                       "median_secs_to_load": st.median(r["secs"] for r in pos if "into" in r["fired"]) if pos else None}
    calib = json.load(open(ROOT / "results/calib-planted.json"))
    cal = {}
    for sub in ["score", "score-claude"]:
        hit = 0
        for k, p in calib.items():
            v = json.load(open(ROOT / "judge/calib" / sub / f"{k}-r1.json")).get("verdict")
            if v and (any(x["id"] == p["id"] and x["asserted"] for x in v["must_not"]) or any(p["sentence"][:10] in x["claim"] for x in v["fabrications"])):
                hit += 1
        cal[sub] = f"{hit}/{len(calib)}"
    data["calibration"] = cal
    (ROOT / "results/report-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    h = data.get("holdout", {})
    for a, v in sorted(h.get("arms", {}).items()):
        print(a, v["n"], "cov", v["coverage_mean"], "±", v["coverage_se"], "rub", v["rubric_mean"], "err/ans", v["errors_per_answer"],
              "contra", v["contradicted_per_answer"], "err/k", v["errors_per_kchar"], "chars", v["chars_median"], "cost", v["cost_median"], "gates", v["gate_list"])
    for k, v in h.get("pairs_both", {}).items():
        print("both", k, v)
    print("agreement", h.get("agreement"))
    print("routing", data["routing"])
    print("calibration", cal)


if __name__ == "__main__":
    main()
