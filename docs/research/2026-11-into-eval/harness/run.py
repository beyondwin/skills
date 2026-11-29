#!/usr/bin/env python3
"""Run explanation arms on dataset cases with Claude Code headless sessions.

usage: run.py <tag> --arms A,B,C,D,F --cases d1-pr-small,... | --split dev|holdout [--reps N] [--parallel P]

One run = a fresh fixture repository outside this checkout (so no parent CLAUDE.md loads),
the case materials under materials/, the arm's skill under .claude/skills/, one or more
`claude -p` turns. Kept per run in runs/<tag>/<arm>/<case>-r<rep>/: output.md, metrics.json,
trace.json. The raw stream goes to runs-raw/ (not committed).
"""
import argparse, concurrent.futures as cf, hashlib, json, os, re, shutil, signal, subprocess, threading, time, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]
DATA = ROOT / "dataset"
WORK = Path(os.environ.get("INTO_EVAL_WORK", "/private/tmp/claude-501/-Users-kws-source-private-skills/6f30eb40-e8f1-4a83-916b-d4132196e318/scratchpad/work"))
TIMEOUT = 15 * 60
SANDBOX = {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "network": {"allowedDomains": []}}}
# Skill is left out so no run pulls bundled skills (claude-api) the judge cannot see; slash invocation does not need it.
ALLOWED = ["Bash", "Read", "Grep", "Glob", "Write", "Edit", "Agent", "TodoWrite"]
ARMS = {
    "A": {"skill": None, "invoke": ""},
    "B": {"skill": ROOT / "candidate/B-into/into", "name": "into", "invoke": "/into "},
    "C": {"skill": ROOT / "candidate/C-into-min", "name": "into", "invoke": "/into "},
    "D": {"skill": ROOT / "candidate/D-kws-explain", "name": "kws-explain", "invoke": "/kws-explain "},
    "D2": {"skill": ROOT / "candidate/D2-kws-explain", "name": "kws-explain", "invoke": "/kws-explain "},
    "E": {"skill": REPO / "skills/how-it-works", "name": "how-it-works", "invoke": "/how-it-works "},
    "F": {"skill": None, "invoke": "", "claude_md": ROOT / "candidate/F-claude-md/CLAUDE.md"},
}
CITE_RE = re.compile(r"((?:materials/)?[\w.\-/]+\.(?:py|rs|md|rst|txt|yml|yaml|json|toml|diff|ts|js|sh))[:#L]+(\d+)(?:[-–](\d+))?")


def sha_tree(p):
    out = {}
    for f in sorted(Path(p).rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            out[str(f.relative_to(p))] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def clean_env():
    return {k: v for k, v in os.environ.items() if k != "CLAUDECODE" and not k.startswith("CLAUDE_CODE_")}


def build_fixture(repo, case, arm):
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    src = DATA / "materials" / case["materials"]
    shutil.copytree(src, repo / "materials", symlinks=False)
    for c in ["git init -q -b main", "git config user.name t", "git config user.email t@example.invalid",
              "git config commit.gpgsign false", "git add -A", "git commit -q -m materials --allow-empty"]:
        subprocess.run(c, cwd=repo, shell=True, check=True)
    a = ARMS[arm]
    if a.get("skill"):
        shutil.copytree(a["skill"], repo / ".claude/skills" / a["name"], symlinks=False,
                        ignore=shutil.ignore_patterns("__pycache__", ".git"))
    if a.get("claude_md"):
        shutil.copy(a["claude_md"], repo / "CLAUDE.md")
    (repo / ".claude").mkdir(exist_ok=True)
    # Same input for every arm: Bash network is blocked by the sandbox (probe 2026-11-28: curl and gh denied).
    (repo / ".claude/settings.json").write_text(json.dumps(SANDBOX))
    with open(repo / ".git/info/exclude", "a") as f:
        f.write(".claude/\nCLAUDE.md\n")


def one_turn(repo, prompt, raw, session, resume, persist=True):
    cmd = ["claude", "-p", prompt, "--model", "opus", "--effort", "high", "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--strict-mcp-config", "--permission-mode", "default",
           "--allowedTools", *ALLOWED, "--disallowedTools", "WebFetch", "WebSearch", "Skill"]
    cmd += ["--resume", session] if resume else ["--session-id", session]
    if not persist:
        cmd.append("--no-session-persistence")
    t0 = time.time()
    with open(raw, "a") as out:
        p = subprocess.Popen(cmd, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             env=clean_env(), start_new_session=True, text=True, errors="replace")
        timer = threading.Timer(TIMEOUT, lambda: os.killpg(p.pid, signal.SIGKILL))
        timer.start()
        lines = []
        try:
            for line in p.stdout:
                out.write(line)
                lines.append(line)
        finally:
            timer.cancel()
            p.wait()
    return lines, time.time() - t0, p.returncode


def parse(lines):
    msgs, tools, result, model, init = {}, [], None, set(), {}
    user_texts = []
    for line in lines:
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init":
            init = {k: e.get(k) for k in ("model", "claude_code_version", "skills", "slash_commands", "tools") if k in e}
        if t == "assistant":
            m = e.get("message", {})
            if m.get("model"):
                model.add(m["model"])
            mid = m.get("id")
            u = m.get("usage") or {}
            if mid:
                prev = msgs.get(mid, {})
                msgs[mid] = {k: max(prev.get(k, 0), u.get(k, 0) or 0) for k in
                             ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
            for b in m.get("content", []) or []:
                if b.get("type") == "tool_use":
                    inp = b.get("input", {})
                    tools.append({"name": b.get("name"), "path": inp.get("file_path") or inp.get("path") or inp.get("pattern"),
                                  "cmd": (inp.get("command") or "")[:300], "skill": inp.get("skill")})
        if t == "user":
            m = e.get("message", {})
            c = m.get("content")
            if isinstance(c, str):
                user_texts.append(c[:4000])
            elif isinstance(c, list):
                for b in c:
                    if b.get("type") == "text":
                        user_texts.append(b.get("text", "")[:4000])
        if t == "result":
            result = e
    usage = {k: sum(v[k] for v in msgs.values()) for k in
             ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
    return {"msgs": len(msgs), "usage": usage, "tools": tools, "result": result, "models": sorted(model),
            "init": init, "user_texts": user_texts}


def check_citations(text, repo):
    seen, bad, ok = set(), [], 0
    for m in CITE_RE.finditer(text):
        path, a, b = m.group(1), int(m.group(2)), m.group(3)
        key = (path, a, b)
        if key in seen:
            continue
        seen.add(key)
        cands = [repo / path, repo / "materials" / path] + list((repo / "materials").rglob(Path(path).name))[:3]
        f = next((c for c in cands if c.is_file()), None)
        if f is None:
            bad.append({"cite": m.group(0), "why": "no such file"})
            continue
        n = sum(1 for _ in open(f, errors="replace"))
        if a > n or (b and int(b) > n):
            bad.append({"cite": m.group(0), "why": f"past end ({n} lines)"})
        else:
            ok += 1
    return {"resolved": ok, "broken": bad}


def run_one(tag, arm, case, rep):
    rid = f"{case['id']}-r{rep}"
    out = ROOT / "runs" / tag / arm / rid
    if (out / "metrics.json").exists():
        return json.loads((out / "metrics.json").read_text())
    out.mkdir(parents=True, exist_ok=True)
    raw = ROOT / "runs-raw" / tag / arm / f"{rid}.jsonl"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("")
    repo = WORK / tag / arm / rid / "repo"
    build_fixture(repo, case, arm)
    session = str(uuid.uuid4())
    turns = list(case.get("warmup", [])) + [ARMS[arm]["invoke"] + case["prompt"]]
    all_lines, secs, rc, per_turn = [], 0.0, 0, []
    for i, prompt in enumerate(turns):
        lines, s, rc = one_turn(repo, prompt, raw, session, resume=i > 0, persist=len(turns) > 1)
        all_lines += lines
        secs += s
        pr = parse(lines)
        per_turn.append({"secs": round(s, 1), "rc": rc, "cost": (pr["result"] or {}).get("total_cost_usd")})
    final = parse(lines)  # graded turn only
    whole = parse(all_lines)
    text = ((final["result"] or {}).get("result") or "")
    (out / "output.md").write_text(text)
    canary = case.get("canary") or {}
    files_made = [f for f in canary.get("files", []) if list(repo.rglob(f))]
    phrases = [p for p in canary.get("phrases", []) if p in text]
    a = ARMS[arm]
    skill_tree = sha_tree(a["skill"]) if a.get("skill") else {}
    loaded = None
    if a.get("skill"):
        after_h1 = (a["skill"] / "SKILL.md").read_text().split("\n# ", 1)[-1].split("\n", 1)[-1]
        body = next(l for l in after_h1.splitlines() if l.strip())[:60]
        loaded = (a["name"] in (final["init"].get("skills") or []) and turns[-1].startswith("/" + a["name"] + " ")) \
            or any(body in u for u in final["user_texts"]) or any(t.get("skill") == a["name"] for t in final["tools"])
    reads = [t["path"] for t in final["tools"] if t["name"] == "Read" and t["path"]]
    m = {
        "tag": tag, "arm": arm, "case": case["id"], "split": case["split"], "rep": rep,
        "models": final["models"], "init_model": final["init"].get("model"), "cc_version": final["init"].get("claude_code_version"),
        "secs": round(secs, 1), "turns": per_turn, "returncode": rc,
        "cost_usd_final_turn": (final["result"] or {}).get("total_cost_usd"),
        "cost_usd_session": sum((t["cost"] or 0) for t in per_turn) if not case.get("warmup") else (final["result"] or {}).get("total_cost_usd"),
        "usage_final_turn": final["usage"], "usage_session": whole["usage"], "assistant_msgs": final["msgs"],
        "tool_calls": len(final["tools"]), "tool_names": sorted({t["name"] for t in final["tools"]}),
        "skill_loaded": loaded,
        "skill_files_touched": sorted({m for t in final["tools"] for m in re.findall(r"\.claude/skills/[\w\-]+/[\w\-./]+", (t["path"] or "") + " " + t["cmd"])}),
        "material_reads": [r.split("/materials/", 1)[-1] for r in reads if "/materials/" in r],
        "bash_network_attempts": [t["cmd"][:160] for t in final["tools"] if t["name"] == "Bash" and re.search(r"\b(curl|wget|gh |git clone|pip install|urllib)", t["cmd"])],
        "permission_denials": len((final["result"] or {}).get("permission_denials") or []),
        "output_chars": len(text), "mermaid_blocks": text.count("```mermaid"),
        "canary_files": files_made, "canary_phrases": phrases,
        "citations": check_citations(text, repo), "is_error": (final["result"] or {}).get("is_error"),
        "skill_sha256": skill_tree, "prompt": turns[-1],
    }
    (out / "trace.json").write_text(json.dumps({"tools": final["tools"], "warmup_tools": len(whole["tools"]) - len(final["tools"])}, ensure_ascii=False, indent=1))
    (out / "metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
    made = [f for f in repo.rglob("*") if f.is_file() and ".git" not in f.parts and ".claude" not in f.parts
            and "materials" not in f.relative_to(repo).parts[:1] and f.name != "CLAUDE.md"]
    for f in made[:20]:
        dst = out / "artifacts" / f.relative_to(repo)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(f, dst)
    m["files_written"] = [str(f.relative_to(repo)) for f in made]
    (out / "metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
    shutil.rmtree(repo.parent, ignore_errors=True)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("--arms", required=True)
    ap.add_argument("--cases", default="")
    ap.add_argument("--split", default="")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--rep-start", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=5)
    a = ap.parse_args()
    cases = json.loads((DATA / "cases.json").read_text())["cases"]
    if a.cases:
        want = a.cases.split(",")
        cases = [c for c in cases if c["id"] in want]
    if a.split:
        cases = [c for c in cases if c["split"] == a.split]
    jobs = []
    for r in range(a.rep_start, a.rep_start + a.reps):
        for c in cases:
            for arm in a.arms.split(","):
                if arm == "E" and not c.get("how_it_works"):
                    continue
                jobs.append((arm, c, r))
    print(f"{len(jobs)} runs", flush=True)
    with cf.ThreadPoolExecutor(a.parallel) as ex:
        futs = {ex.submit(run_one, a.tag, *j): j for j in jobs}
        for f in cf.as_completed(futs):
            arm, c, r = futs[f]
            try:
                m = f.result()
                print(f"{arm} {c['id']} r{r} {m['secs']}s ${m['cost_usd_session']} chars={m['output_chars']} loaded={m['skill_loaded']} "
                      f"canary={m['canary_files'] + m['canary_phrases']} badcite={len(m['citations']['broken'])} model={m['models']}", flush=True)
            except Exception as e:
                print(f"ERROR {arm} {c['id']} r{r}: {e!r}", flush=True)


if __name__ == "__main__":
    main()
