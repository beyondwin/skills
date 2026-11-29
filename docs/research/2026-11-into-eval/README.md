# into skill evaluation (2026-11-28)

Does the external `into` skill (jha0313/skills_repo `635c845`) help this user explain
PRs, repositories, papers, design docs, docs and skills, and what should replace it?
The Korean report is [report/index.html](report/index.html); the decision record is the
[learning case](../../learning/cases/2026-11-28-into-skill-evaluation.md).

## Result in one paragraph

On 11 holdout cases × 2 repeats (Claude Code 2.1.332, `claude-opus-5-5`, effort high),
no arm beat the no-skill baseline on the preregistered decision metrics (two-judge
pairwise, gold coverage), so the default is no skill. `into` covered fewer gold facts than
no skill under both judges (about −0.06; case-clustered z −1.9 and −1.6, so short of 2 SE)
and lost clearly to the intent-first redesign (`kws-explain`, D2: both judges 14:3).
Outside the decision metrics, both judges scored D2 higher than no skill on critical
judgment and traceability (case-clustered z ≥ 2), and it reported embedded instructions
where no skill did not. D2 is therefore kept as an on-demand prototype, on secondary
evidence. The earlier draft D beat D2 on the holdout with both judges: the dev-set
revision did not generalize. No human evaluation was run.

## Layout

| Path | Contents |
| --- | --- |
| `preregistration.md` | Questions, arms, metrics, decision rule, and every dated change made before the holdout |
| `analysis-into.md`, `analysis-user.md` | Static analysis of into; user context (stated, verified, inferred) |
| `sources.md` | External sources with claims, evidence type and limits |
| `dataset/cases.json`, `dataset/gold/` | 6 dev + 11 holdout cases (+1 probe), answer keys written from the materials before C and D |
| `dataset/materials/` | Case materials as the agent saw them; `fetch.sh` and `checksums.txt` rebuild and check them. `raw/`, the arXiv texts, and the Claude Code docs page copy (no open licence stated) are not committed; `fetch.sh` lays them out |
| `candidate/` | B (into, unchanged), C, D, D2, F, and the final prototype `kws-explain/` |
| `harness/` | `run.py` (Claude Code runs), `codex_run.py`, `route.py` (implicit routing), `judge.py` (Codex and Claude judges), `audit.py` (error audit), `score.py`, `report_data.py`, `build_report.py`, `prepare_human.py`, `test_candidate.py` |
| `runs/<tag>/<arm>/<case>-r<n>/` | `output.md`, `metrics.json`, `trace.json` per run. Raw transcripts in `runs-raw/` are not committed |
| `judge/<tag>/` | Every judge verdict: `score`, `score-claude`, `pair`, `pair-claude`, `audit` |
| `routing/` | Implicit-routing probe results |
| `results/` | Aggregates the report reads, the freeze hashes, the gate adjudication, the planted-error calibration |
| `human/` | Blind pairwise sheet for the user (not yet filled in) |

## Reproduce

```bash
cd docs/research/2026-11-into-eval/dataset && ./fetch.sh   # also lays out the uncommitted case files
cd ../harness
python3 run.py holdout --arms A,B,C,D,D2,F,E --split holdout --reps 2 --parallel 6
python3 judge.py score holdout && python3 judge.py score holdout --judge claude
python3 judge.py pair holdout --pairs B:A,C:B,D2:B,D2:A,D2:F,D2:D,E:D2
python3 judge.py pair holdout --pairs B:A,C:B,D2:B,D2:A,D2:F,D2:D,E:D2 --judge claude
python3 audit.py holdout && python3 score.py holdout
python3 report_data.py && python3 build_report.py
```

Runs need the user's Claude Code and Codex logins, block Bash network with the project
sandbox, and never use `bypassPermissions`. Work directories default to the session
scratchpad; set `INTO_EVAL_WORK` to change it.
