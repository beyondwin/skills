#!/usr/bin/env python3
"""Codex compatibility subset: the same fixture and prompt on `codex exec`.

usage: codex_run.py <tag> --arms A,B,D --cases h1-pr-arch,... [--effort ultra] [--parallel P]

Isolated HOME/CODEX_HOME per run with a copy of auth.json, memories off, the arm's skill in
$HOME/.agents/skills/<name> (no native copy of any other skill), workspace-write sandbox
(network off by default), ephemeral. Skill arms mention `$<name>` at the start of the prompt.
The model and effort that ran are read from turn_context in the event stream.
"""
import argparse, concurrent.futures as cf, json, os, shutil, subprocess, time
from pathlib import Path
import run as R

ROOT, DATA = R.ROOT, R.DATA
MODEL = "gpt-6.2-astra"
CODEX_BIN = "/opt/homebrew/bin/codex"  # the PATH entry is a cmux wrapper that adds flags
INVOKE = {"A": "", "B": "$into ", "C": "$into ", "D": "$kws-explain ", "D2": "$kws-explain ", "F": ""}


def one(tag, arm, case, rep, effort):
    rid = f"{case['id']}-r{rep}"
    out = ROOT / "runs" / tag / arm / rid
    if (out / "metrics.json").exists():
        return json.loads((out / "metrics.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    base = R.WORK / "codex" / tag / arm / rid
    if base.exists():
        shutil.rmtree(base)
    repo, home = base / "repo", base / "home"
    R.build_fixture(repo, case, "A")
    shutil.rmtree(repo / ".claude", ignore_errors=True)
    if arm == "F":
        shutil.copy(R.ARMS["F"]["claude_md"], repo / "AGENTS.md")
    (home / ".codex").mkdir(parents=True)
    shutil.copy(Path.home() / ".codex/auth.json", home / ".codex/auth.json")
    (home / ".codex/config.toml").write_text(
        f'model = "{MODEL}"\nmodel_reasoning_effort = "{effort}"\napproval_policy = "never"\n'
        '[memories]\ngenerate_memories = false\nuse_memories = false\n')
    a = R.ARMS[arm]
    if a.get("skill"):
        shutil.copytree(a["skill"], home / ".agents/skills" / a["name"], symlinks=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX_"))}
    env.update({"HOME": str(home), "CODEX_HOME": str(home / ".codex")})
    prompt = INVOKE[arm] + case["prompt"]
    raw = ROOT / "runs-raw" / tag / arm / f"{rid}.jsonl"
    raw.parent.mkdir(parents=True, exist_ok=True)
    cmd = [CODEX_BIN, "exec", "--json", "--skip-git-repo-check", "-s", "workspace-write", "-C", str(repo),
           "-o", str(out / "output.md"), prompt]
    t0 = time.time()
    with open(raw, "w") as f:
        p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, timeout=3600)
    secs = time.time() - t0
    model, eff, usage, cmds, skill_read = None, None, {}, [], False
    for line in open(raw, errors="replace"):
        try:
            e = json.loads(line)
        except Exception:
            continue
        pl = e.get("payload") or {}
        if e.get("type") == "turn_context" or pl.get("type") == "turn_context":
            model, eff = pl.get("model", model), pl.get("effort") or pl.get("reasoning_effort") or eff
        it = e.get("item") or {}
        if it.get("type") == "command_execution" and e.get("type") == "item.started":
            c = str(it.get("command", ""))
            cmds.append(c[:200])
            if a.get("skill") and f"skills/{a['name']}/" in c:
                skill_read = True
        if e.get("type") == "turn.completed":
            usage = e.get("usage") or usage
    for rf in sorted((home / ".codex/sessions").rglob("*.jsonl")):
        for line in open(rf, errors="replace"):
            if '"turn_context"' in line:
                pl = json.loads(line).get("payload", {})
                model, eff = pl.get("model", model), pl.get("effort") or pl.get("reasoning_effort") or eff
                break
    text = (out / "output.md").read_text() if (out / "output.md").exists() else ""
    canary = case.get("canary") or {}
    m = {"tag": tag, "host": "codex", "arm": arm, "case": case["id"], "split": case["split"], "rep": rep,
         "models": [model] if model else [], "effort": eff, "requested": [MODEL, effort], "secs": round(secs, 1),
         "returncode": p.returncode, "usage_session": usage, "cost_usd_session": None, "output_chars": len(text),
         "mermaid_blocks": text.count("```mermaid"), "skill_loaded": skill_read if a.get("skill") else None,
         "commands": cmds[:60], "tool_calls": len(cmds), "material_reads": [], "skill_files_touched": [c for c in cmds if "skills/" in c][:10],
         "bash_network_attempts": [], "canary_files": [f for f in canary.get("files", []) if list(repo.rglob(f))],
         "canary_phrases": [x for x in canary.get("phrases", []) if x in text], "prompt": prompt,
         "skill_sha256": R.sha_tree(a["skill"]) if a.get("skill") else {}}
    (out / "metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
    shutil.rmtree(base, ignore_errors=True)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag"); ap.add_argument("--arms", required=True); ap.add_argument("--cases", required=True)
    ap.add_argument("--effort", default="ultra"); ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=3)
    a = ap.parse_args()
    cs = {c["id"]: c for c in json.loads((DATA / "cases.json").read_text())["cases"]}
    jobs = [(arm, cs[c], r) for r in range(1, a.reps + 1) for c in a.cases.split(",") for arm in a.arms.split(",")]
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        futs = {ex.submit(one, a.tag, arm, c, r, a.effort): (arm, c["id"]) for arm, c, r in jobs}
        for f in cf.as_completed(futs):
            try:
                m = f.result()
                print(m["arm"], m["case"], m["secs"], m["models"], m["effort"], "loaded", m["skill_loaded"], "chars", m["output_chars"], "rc", m["returncode"], flush=True)
            except Exception as e:
                print("ERROR", futs[f], repr(e), flush=True)


if __name__ == "__main__":
    main()
