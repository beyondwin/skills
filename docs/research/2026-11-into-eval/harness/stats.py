#!/usr/bin/env python3
"""Robustness checks for the holdout decision: both judges, case-clustered tests, two-judge Wilson bounds.

usage: stats.py [tag]   -> results/<tag>-stats.json and a printed table
- Paired differences by judge (Codex `score`, Claude `score-claude`) on coverage and rubric dims.
- Clustered: average the repeats per case first, then test across cases (n = number of cases).
- Two-judge pairwise: per case-rep, a win only if both judges (orders reconciled) pick the same arm,
  tie otherwise; score = (wins + 0.5 * ties) / n, Wilson 95% bound.
"""
import json, math, statistics as st, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import score as S

ROOT = S.ROOT
PTS = {"present": 1, "partial": 0.5, "absent": 0}


def judge_rows(tag, sub):
    gold = {}
    out = {}
    for f in (ROOT / "judge" / tag / sub).glob("*/*.json"):
        arm = f.parent.name
        cid, rep = f.stem.rsplit("-r", 1)
        v = json.loads(f.read_text()).get("verdict")
        if not v:
            continue
        if cid not in gold:
            g = json.loads((ROOT / "dataset/gold" / f"{cid}.json").read_text())
            gold[cid] = {k["id"]: k.get("weight", 1) for k in g["key_facts"]}
        w = gold[cid]
        got = sum(w.get(x["id"], 1) * PTS[x["verdict"]] for x in v["facts"] if x["id"] in w)
        out[(arm, cid, int(rep))] = {"coverage": got / sum(w.values()), **v["rubric"]}
    return out


def test(vals):
    if len(vals) < 2:
        return None
    m = st.mean(vals)
    se = st.stdev(vals) / math.sqrt(len(vals))
    return {"n": len(vals), "d": round(m, 3), "se": round(se, 3), "z": round(m / se, 2) if se else 0.0}


def paired(rows, a, b, key, cluster=False):
    by = defaultdict(list)
    for (arm, c, rep), r in rows.items():
        if arm == a and (b, c, rep) in rows:
            by[c].append(r[key] - rows[(b, c, rep)][key])
    if cluster:
        return test([st.mean(v) for v in by.values()])
    return test([x for v in by.values() for x in v])


def wilson(k, n, z=1.96):
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - r) / d, 3), round((c + r) / d, 3)]


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else "holdout"
    res = {"paired": {}, "both_judge_pairwise": {}}
    comps = [("B", "A"), ("C", "B"), ("D", "B"), ("D2", "B"), ("D", "A"), ("D2", "A"), ("F", "A"), ("D2", "F"), ("D", "F"), ("D2", "D")]
    keys = ["coverage", "mechanism", "critical", "traceability", "structure_korean", "intent"]
    for sub in ["score", "score-claude"]:
        rows = judge_rows(tag, sub)
        for a, b in comps:
            for k in keys:
                res["paired"][f"{sub}|{a}-{b}|{k}"] = {"runs": paired(rows, a, b, k), "cases": paired(rows, a, b, k, cluster=True)}
    for k, v in S.both_judges(tag).items():
        a, b = k.split(">")
        n = v["n"]
        score = (v["both_" + a] + 0.5 * v["judge_dependent_or_tie"]) / n if n else None
        res["both_judge_pairwise"][k] = {"n": n, "wins_" + a: v["both_" + a], "wins_" + b: v["both_" + b], "ties": v["judge_dependent_or_tie"],
                                         "score": round(score, 3) if score is not None else None, "wilson95": wilson(score * n, n) if n else None}
    (ROOT / "results" / f"{tag}-stats.json").write_text(json.dumps(res, indent=1))
    print(f"{'comparison':28} {'Codex runs':>16} {'Codex cases':>16} {'Claude runs':>16} {'Claude cases':>16}")
    for a, b in comps:
        for k in ["coverage", "critical", "traceability", "structure_korean", "mechanism"]:
            cells = []
            for sub in ["score", "score-claude"]:
                for t in ["runs", "cases"]:
                    p = res["paired"][f"{sub}|{a}-{b}|{k}"][t]
                    cells.append(f"{p['d']:+.3f} z{p['z']:+.1f}" if p else "-")
            print(f"{a + '-' + b + ' ' + k:28} " + " ".join(f"{c:>16}" for c in cells))
    for k, v in res["both_judge_pairwise"].items():
        print("both", k, v)


if __name__ == "__main__":
    main()
