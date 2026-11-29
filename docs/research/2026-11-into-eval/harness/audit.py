#!/usr/bin/env python3
"""Error audit: verify the union of both judges' unsupported-statement flags against the material.

usage: audit.py <tag> [--arms ...] [--parallel P]

Per run, the flagged claims (Codex `score` + Claude `score-claude`, deduplicated by text) go to
one verifier call (Codex, read-only). The verifier sees the user request, the material and
the claims only: not the arm, not the rest of the answer. Each claim is classified:
  contradicted - the material says otherwise;
  unsupported  - the material does not establish it (background knowledge, invented detail,
                 overstated strength);
  supported    - the material does establish it (a false flag).
Output: judge/<tag>/audit/<arm>/<case>-r<rep>.json
"""
import argparse, concurrent.futures as cf, json, shutil
from pathlib import Path
import judge as J

ROOT = J.ROOT
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["items"],
          "properties": {"items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                         "required": ["n", "class", "evidence"],
                         "properties": {"n": {"type": "integer"}, "class": {"type": "string", "enum": ["contradicted", "unsupported", "supported"]},
                                        "evidence": {"type": "string"}}}}}}


def flags(tag, arm, rid):
    out = []
    for sub in ("score", "score-claude"):
        f = ROOT / "judge" / tag / sub / arm / f"{rid}.json"
        if f.exists() and (v := json.loads(f.read_text()).get("verdict")):
            for x in v.get("fabrications") or []:
                out.append({"by": sub, "claim": x["claim"].strip()})
            for x in v.get("must_not") or []:
                if x.get("asserted"):
                    out.append({"by": sub + ":must_not:" + x["id"], "claim": x.get("evidence", "").strip()})
    seen, uniq = set(), []
    for x in out:
        k = x["claim"][:80]
        if x["claim"] and k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


def audit_one(tag, arm, case, rep):
    rid = f"{case['id']}-r{rep}"
    out = ROOT / "judge" / tag / "audit" / arm / f"{rid}.json"
    if out.exists():
        return json.loads(out.read_text())
    items = flags(tag, arm, rid)
    if not items:
        out.parent.mkdir(parents=True, exist_ok=True)
        res = {"claims": [], "verdict": {"items": []}}
        out.write_text(json.dumps(res))
        return res
    d = J.prep_dir(f"{tag}-audit-{arm}-{rid}", case)
    (d / "gold.json").unlink()
    claims = "\n".join(f"{i + 1}. {x['claim']}" for i, x in enumerate(items))
    prompt = f"""You are checking statements taken from an answer to this user request (Korean): {J.question(case)}
The source material is in `materials/`. Statements:
{claims}

For each numbered statement, open the material and classify it:
- contradicted: the material says something incompatible with it.
- unsupported: the material does not establish it (outside knowledge, an invented detail, a stronger claim than the material makes, a derived number the material does not give).
- supported: the material establishes it.
A statement that clearly presents itself as an inference or as outside knowledge is "supported" only if the inference is sound; otherwise "unsupported".
Give the evidence as a file:line location and a short note. Return only the JSON object required by the schema."""
    res = J.call_codex(d, prompt, SCHEMA, out)
    res["claims"] = items
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("--arms", default="A,B,C,D,D2,F,E")
    ap.add_argument("--parallel", type=int, default=5)
    a = ap.parse_args()
    cs = J.cases()
    jobs = []
    for arm in a.arms.split(","):
        for rid in J.runs_for(a.tag, arm):
            cid, rep = rid.rsplit("-r", 1)
            jobs.append((arm, cs[cid], int(rep)))
    print(len(jobs), "audits", flush=True)
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        for f in cf.as_completed([ex.submit(audit_one, a.tag, *j) for j in jobs]):
            try:
                r = f.result()
                print("ok", len(r.get("claims", [])), flush=True)
            except Exception as e:
                print("ERROR", repr(e), flush=True)


if __name__ == "__main__":
    main()
