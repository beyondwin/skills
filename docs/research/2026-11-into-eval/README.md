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
| `dataset/materials/` | Case materials as the agent saw them; `fetch.sh` and `checksums.txt` rebuild and check them. Not committed: `raw/`, the two repository copies (`h3`, `h10`), the arXiv texts, and the Claude Code docs page copy (no open licence stated); `fetch.sh` lays them out |
| `candidate/` | B (into, unchanged), C, D, D2, F, and the final prototype `kws-explain/` |
| `harness/` | `run.py` (Claude Code runs), `codex_run.py`, `route.py` (implicit routing), `judge.py` (Codex and Claude judges), `audit.py` (error audit), `score.py`, `report_data.py`, `build_report.py`, `prepare_human.py`, `test_candidate.py` |
| `runs/<tag>/<arm>/<case>-r<n>/` | Per run: `output.md`, `metrics.json`, `trace.json`. Removed from the tree on 2026-12-17; read them [at `2f0ee9d`](https://github.com/beyondwin/skills/tree/2f0ee9d/docs/research/2026-11-into-eval/runs). Raw transcripts in `runs-raw/` were never committed |
| `judge/<tag>/` | Every judge verdict: `score`, `score-claude`, `pair`, `pair-claude`, `audit`. Also removed; read them [at `2f0ee9d`](https://github.com/beyondwin/skills/tree/2f0ee9d/docs/research/2026-11-into-eval/judge) |
| `routing/` | Implicit-routing probe results |
| `results/` | Aggregates the report reads, the freeze hashes, the gate adjudication, the planted-error calibration |
| `human/` | Blind pairwise sheet for the user (not yet filled in). It holds 30 full responses, as an exception to the [retention rule](../README.md), because the evaluation needs them |

## Recompute the results without model calls

The harness reads `runs/` and `judge/`. Restore them from the last commit that had them,
fetch the case files, and run the current harness. Use a throwaway clone: `git restore`
adds 2,603 files.

```bash
git restore --source 2f0ee9d -- docs/research/2026-11-into-eval/runs docs/research/2026-11-into-eval/judge
cd docs/research/2026-11-into-eval/dataset && sh ./fetch.sh
cd ../harness
for tag in pilot dev2 holdout codex-holdout probe-page; do python3 score.py "$tag"; done
python3 stats.py holdout && python3 report_data.py && python3 build_report.py
git diff --stat -- ..
```

Checked this way in a fresh clone on 2026-12-17. `report/` came out byte-identical. Four
files in `results/` differed, for known reasons:

- `holdout-runs.json` and `report-data.json`: the Claude Code docs page has no pinned
  revision and has changed, so one citation (`h6`, line 1255) now counts as broken. With
  the page as fetched on 2026-11-28, both files match.
- `codex-holdout-runs.json`: the restored runs contain a local work path that the committed
  copy masks as `<scratchpad>`.
- `pilot-runs.json`: three always-empty error fields appear, because the script gained them
  after the pilot.

## Run the experiment again

The harness is a record of how the study ran on 2026-11-28. It predates the current run
rules in `AGENTS.md`: `judge.py` does not give every run its own home, and it records the
configured model when it cannot read the actual one. Fix both before relying on new runs.

```bash
cd docs/research/2026-11-into-eval/dataset && sh ./fetch.sh   # also lays out the uncommitted case files
cd ../harness
python3 run.py holdout --arms A,B,C,D,D2,F,E --split holdout --reps 2 --parallel 6
python3 judge.py score holdout && python3 judge.py score holdout --judge claude
python3 judge.py pair holdout --pairs B:A,C:B,D2:B,D2:A,D2:F,D2:D,E:D2
python3 judge.py pair holdout --pairs B:A,C:B,D2:B,D2:A,D2:F,D2:D,E:D2 --judge claude
python3 audit.py holdout && python3 score.py holdout
python3 report_data.py && python3 build_report.py
```

Runs need the user's Claude Code and Codex logins, block Bash network with the project
sandbox, and never use `bypassPermissions`. Work directories default to
`/private/tmp/into-eval`; set `INTO_EVAL_WORK` to change it.
