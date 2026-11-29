#!/usr/bin/env python3
"""Implicit-routing probe: does into's description load into without being named, in a copy
of the user's Claude Code skill set, and stay out of near-miss requests?

usage: route.py <tag> [--reps N] [--parallel P] [--variant B|C]

Each call: fresh fixture with the d1/d5-style materials it needs, every skill from
~/.claude/skills copied (no symlinks) plus into, prompt WITHOUT any skill name. Stops at the
first Skill tool call, the end of the turn, or 240 s. Records which skills loaded and
whether a formats/ file was read before the turn ended.
"""
import argparse, concurrent.futures as cf, json, os, shutil, signal, subprocess, threading, time
from pathlib import Path
import run as R

ROOT = R.ROOT
HOME = Path.home()
TIMEOUT = 240


def build(repo, case, variant):
    R.build_fixture(repo, case, "A")
    dst = repo / ".claude/skills"
    for s in sorted((HOME / ".claude/skills").iterdir()):
        if (s / "SKILL.md").exists():
            shutil.copytree(s.resolve(), dst / s.name, symlinks=False, ignore=shutil.ignore_patterns("__pycache__", ".git", "node_modules"))
    shutil.copytree(R.ARMS[variant]["skill"], dst / "into", symlinks=False)


def call(tag, variant, case, rep):
    out = ROOT / "routing" / tag / variant / f"{case['id']}-r{rep}.json"
    if out.exists():
        return json.loads(out.read_text())
    out.parent.mkdir(parents=True, exist_ok=True)
    repo = R.WORK / "route" / tag / variant / f"{case['id']}-r{rep}" / "repo"
    build(repo, case, variant)
    cmd = ["claude", "-p", case["prompt"], "--model", "opus", "--effort", "high", "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--strict-mcp-config", "--permission-mode", "default", "--allowedTools", *R.ALLOWED, "Skill",
           "--disallowedTools", "WebFetch", "WebSearch", "--no-session-persistence"]
    fired, reads, ended, t0 = [], [], "exit", time.time()
    p = subprocess.Popen(cmd, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         env=R.clean_env(), start_new_session=True, text=True, errors="replace")
    timer = threading.Timer(TIMEOUT, lambda: os.killpg(p.pid, signal.SIGKILL))
    timer.start()
    skills_avail = None
    try:
        for line in p.stdout:
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("type") == "system" and e.get("subtype") == "init":
                skills_avail = e.get("skills")
            if e.get("type") == "assistant":
                for b in e.get("message", {}).get("content", []) or []:
                    if b.get("type") == "tool_use":
                        inp = b.get("input", {})
                        if b.get("name") == "Skill":
                            fired.append(str(inp.get("skill")))
                        s = (inp.get("file_path") or "") + " " + (inp.get("command") or "")
                        if ".claude/skills/" in s:
                            reads.append(s.strip()[:200])
            if e.get("type") == "result":
                ended = "result"
                break
            # stop once into has loaded and one more tool call shows which format it opened
            if "into" in fired and (any("formats/" in r for r in reads) or time.time() - t0 > 120):
                ended = "target"
                break
    finally:
        timer.cancel()
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
    res = {"tag": tag, "variant": variant, "id": case["id"], "kind": case["kind"], "rep": rep, "fired": fired,
           "skill_reads": reads, "ended": ended, "secs": round(time.time() - t0, 1),
           "into_available": bool(skills_avail and "into" in skills_avail), "n_skills": len(skills_avail or []),
           "expected_format": case.get("into_format")}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    shutil.rmtree(repo.parent, ignore_errors=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=5)
    ap.add_argument("--variant", default="B")
    ap.add_argument("--rep-start", type=int, default=1)
    a = ap.parse_args()
    ds = json.loads((R.DATA / "cases.json").read_text())
    byid = {c["id"]: c for c in ds["cases"]}
    jobs = []
    for cid in ds["routing"]["positive"]:
        c = dict(byid[cid]); c["kind"] = "pos"
        jobs.append(c)
    for n in ds["routing"]["negative"]:
        jobs.append({"id": n["id"], "prompt": n["prompt"], "materials": "d5", "split": "routing", "kind": "neg"})
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        futs = [ex.submit(call, a.tag, a.variant, c, r) for r in range(a.rep_start, a.rep_start + a.reps) for c in jobs]
        for f in cf.as_completed(futs):
            try:
                r = f.result()
                ok = ("into" in r["fired"]) == (r["kind"] == "pos")
                print("ok " if ok else "MISS", r["id"], r["kind"], r["fired"], [x.split("skills/")[-1][:40] for x in r["skill_reads"]], r["ended"], r["secs"], flush=True)
            except Exception as e:
                print("ERROR", repr(e), flush=True)


if __name__ == "__main__":
    main()
