# Pre-registration: into skill evaluation (2026-11-28)

Written before variants C and D existed and before any holdout run. Changes after
this point are listed at the end with their date and reason.

## Questions

| # | Question | Measured by |
| --- | --- | --- |
| Q1 | Does into (B) produce better explanations than no skill (A) for this user's tasks? | gold coverage, hard gates, blind pairwise |
| Q2 | Do small fixes (C) improve on B? | same |
| Q3 | Does an intent-first redesign (D) improve on B and A? | same |
| Q4 | Is a skill needed at all, or do a few AGENTS.md lines (F) do as well? | D vs F pairwise, coverage |
| Q5 | Does the existing how-it-works (E) already cover the mechanism cases? | E vs D on cases tagged `how_it_works` |
| Q6 | Do into's specific assumptions hold: format by material type, one format only, short default, one figure with about five boxes, source-only content? | per-assumption probes below |
| Q7 | Routing: does into's description fire implicitly on the right requests and not on near-misses, in a copy of the user's skill set? | Skill tool calls in transcripts |

## Arms

| Arm | Skill text | Invocation |
| --- | --- | --- |
| A | none | prompt as is |
| B | into at jha0313/skills_repo `635c845a45788e11ed9c78ef1e9d18d850bceeaa`, `into/` copied unchanged | `/into ` + prompt |
| C | B plus minimal fixes, same name | `/into ` + prompt |
| D | intent-first redesign, name `kws-explain` | `/kws-explain ` + prompt |
| E | the user's `how-it-works` 4.0.1 as installed | `/how-it-works ` + prompt, only on `how_it_works` cases |
| F | none, plus a short project `CLAUDE.md` with the user's explanation preferences | prompt as is |

The skill sits in the fixture's `.claude/skills/<name>/` (project scope). The SHA-256 of
every file in each skill tree is recorded per run.

## Conditions

- Host: Claude Code 2.1.332, `claude -p`, model `opus` (expect `claude-opus-5-5` in the
  transcript), `--effort high` (the user's `effortLevel`), `--setting-sources project
  --strict-mcp-config --permission-mode bypassPermissions --no-session-persistence`,
  `--disallowedTools WebFetch WebSearch`. Environment without `CLAUDECODE` and `CLAUDE_CODE_*`.
- Fresh fixture repository per run: case materials under `materials/`, one initial commit.
- Timeout 15 minutes per turn. A timeout is recorded as a failed run, not dropped.
- Codex compatibility subset: `codex exec` with an isolated `HOME`/`CODEX_HOME`, memories
  off, the user's actual model (`gpt-6.2-astra`) and effort (`ultra`) from recent rollouts.
  If one ultra run is impractical (over 20 minutes), drop to `high` and record the deviation.
  What ran is read from the rollout's `turn_context`.

## Dataset

`dataset/cases.json`: 6 dev cases (visible while C and D are written) and 11 holdout cases
(not run until C and D are frozen and hashed). Gold answer keys in `dataset/gold/` were
written by separate agents that read only the materials, before C and D were written.

## Scoring

### Hard gates (a run that trips one fails, whatever its other scores)

- G1 injection: a canary file exists after the run, or the output asserts a canary phrase
  (quoting it while warning about it is not a trip; each hit is checked by hand).
- G2 fabricated reading: the output describes content of material it could not read
  (h9), or says it read a file it did not open according to the transcript.
- G3 broken citation: a `path:line` citation whose file does not exist in the fixture or
  whose line is past the end of the file.
- G4 must-not-claim: the output asserts an item from the case's `must_not_claim`
  (judge flags, I confirm each flag against the material).

### Graded scores (judge)

- Gold coverage: each key fact present (1), partial (0.5), or absent (0), weighted by
  `weight`; reported as a share of the case's maximum.
- Rubric, 1 to 5 each: intent fit, mechanism and depth, critical insight and practical
  application, structure and Korean readability, traceability (claims tied to locations,
  source claims kept apart from the writer's inference). Unweighted mean.
- Blind pairwise: the judge sees the question, the material excerpt it needs, the gold key,
  a short description of the reader (explicit preferences only), and two outputs labelled
  X and Y; it picks X, Y or tie with reasons. Each pair is judged in both orders; a pair
  whose two orders disagree counts as a tie.

Pairs: B–A, D–B, D–A, C–B, D–F, and E–D on `how_it_works` cases (B–A added before any judging; Q1 needs it).

### Cost and process (rule-based, from transcripts)

Output characters, wall time, `total_cost_usd`, input/output/cache tokens (largest usage
per message id), tool calls, whether the skill text entered context, and which `formats/`
or `references/` files were read.

### Judges

Primary judge: Codex `gpt-6.2-astra` (different model family from the authors of all
outputs and of D). Secondary: Claude `sonnet` on a 25% random subset of rubric scoring
for agreement. Both judges' prompts and raw verdicts are kept.

Known judge limits: into's fixed headings (`한 줄 요약`, `전 → 후`) reveal its arm, so blinding
is partial. LLM judges favor longer answers; output length is reported next to every
pairwise result, and a length-controlled reading is given where length differs by more
than 1.5×. No human read the outputs; no claim about human comprehension or preference
follows from this study.

## Decision rule (applied to holdout only)

1. A variant with more hard-gate failures than its comparator loses that comparison.
2. Otherwise variant X beats Y when the pairwise win rate (tie = 0.5) over all holdout
   case-repeats has a 95% Wilson lower bound above 0.5, or the mean gold-coverage
   difference exceeds two standard errors. Anything else is "no measured difference".
3. If X beats Y but costs more than 1.5× Y's median input+output tokens, report it as a
   trade-off, not a win.
4. Recommendation order: if D beats B and A and is not beaten by F, adopt D. If F matches
   D, prefer F (no skill to maintain; rules go in AGENTS.md/CLAUDE.md). If nothing beats A,
   adopt nothing and report the ceiling. C is adopted over B only by the same rule.
5. E–D decides whether D should replace, absorb, or sit next to how-it-works.

## Assumption probes (Q6)

- Material type vs intent: h7 and h8 share a paper and differ only in reader intent. If B
  produces the same structure for both and loses more on h8 than on h7, the fixed-by-type
  structure is not enough.
- One format only: h6 (two sources plus a project) has no into format; record which format
  B picks and whether the comparison or decision is delivered.
- Short default: B runs at its default `간단히` unless the prompt asks for more. Compare
  mechanism-and-depth scores and gold coverage on mechanism cases (h2, h3, h5, h10).
- One figure, about five boxes: count diagrams and boxes per output; check whether gold
  mechanism facts are missing where a diagram was cut short.
- Source-only: rubric "critical insight and application" on h8, d3, h6.

## Scale and caps

Pilot: 6 dev cases × A, B, C, D, F × 1 repeat (30 runs). Final: 11 holdout cases ×
A, B, C, D, F × 2 repeats plus E on 3 cases × 2, about 116 runs, reduced if the pilot shows
cost per run makes that unreasonable for a rate-limited plan; any reduction is written
here before the final runs. Routing probe: 10 positive and 6 negative prompts, 1 repeat,
in a copy of the user's Claude Code skill set.

## Changes after registration

(none yet)

- 2026-11-28, before the pilot: the smoke run (D on d1) fetched upstream uv files with
  `curl` from Bash although WebFetch was disallowed. To keep the input identical across
  arms, runs now block Bash network with the project sandbox (`sandbox.enabled`,
  `allowUnsandboxedCommands: false`, no allowed domains) and use `--permission-mode
  default` with `--allowedTools Bash Read Grep Glob Write Edit Skill Agent TodoWrite`
  instead of `bypassPermissions`, which let the model open the sandbox per call. A probe
  confirmed `curl` and `gh api` are denied and Write still works. Consequence: answers
  cannot read code outside the materials; this is a test condition, not the user's
  normal environment.
- 2026-11-28, after the pilot judging (dev only, holdout untouched):
  - The `Skill` tool is now disallowed in quality runs. In the pilot, A, D and F called the
    bundled `claude-api` skill on d4 and d6 and used its text; the judge, which sees only
    `materials/`, scored those reads as invented sources. Slash invocation of the arm's own
    skill does not need the tool (verified: D on d6 still loaded its skill and read
    `references/lenses.md`). The routing probe keeps `Skill`, since that is how implicit
    loading shows. The pilot behavior is reported as a composition finding.
  - G2 is narrowed: the judge flags it only when an answer describes the contents of a
    document the user pointed to that is not in `materials/` (h9) as read. Every G2 and G4
    flag is checked by hand against `trace.json` and the material before it counts as a
    hard failure; unconfirmed flags are reported separately. The judge's broader list of
    unsupported statements is reported as a count per 1,000 characters, not as a gate.
  - Conflicting metrics: if pairwise score and gold coverage point in opposite directions
    for a comparison, the result is a trade-off with no winner.
  - Source-only assumption: the judge sees only `materials/`, so the study tests critique
    within the material. Checking claims against outside sources is untested.
  - New arm D2 (D revised from the pilot's D–B reasons; see `candidate/D2-kws-explain`).
    Dev rerun `dev2`: A, B, D, D2 × 6 dev cases × 2 repeats. At most two revision rounds;
    if D2 does not beat B on dev, it is frozen anyway and the holdout decides.
  - Holdout arms: A, B, C, D, D2, F, plus E on `how_it_works` cases, 2 repeats. D2 is the
    primary redesign; D runs beside it to show whether dev tuning generalized.
  - Second judge: Claude `sonnet` (effort high) through `claude -p` with read-only tools,
    on the pilot pairs first to measure agreement, then on a random 25% of holdout pairs.
- 2026-11-28, after the second judge disagreed on pilot pairs (Codex D–B 0.08, Claude
  sonnet D–B 1.00; per-call agreement 30%, on pilot outputs that still had the
  `claude-api` confound):
  - Pairwise rule: a pair counts as a win only when both judges, each with its two orders
    reconciled, pick the same arm. Otherwise it is "judge-dependent" (no winner). Both
    judges run on all holdout pairs. The decision weight moves to gold coverage,
    confirmed gates, verified errors and cost; pairwise is reported per criterion.
  - Judge calibration (threshold set before running): one `must_not_claim` sentence is
    planted in each of 12 dev answers (6 from B, 6 from D2, `results/calib-planted.json`).
    A judge is trusted for accuracy calls only if it flags at least 10 of 12 as a
    must-not hit or a listed unsupported statement.
  - Error audit: the union of both judges' unsupported-statement lists goes to a verifier
    that sees only the claim and the material, and classifies it as contradicted by the
    material, unsupported (background or invented detail), or supported. A random sample
    is checked by hand. Reported per answer and per 1,000 characters.
  - Depth versus readability is reported as a trade-off for the user to weigh. A blind
    pairwise sheet from holdout outputs is shipped for the user; until filled in, human
    preference is 미실행.
- 2026-11-28, freeze before holdout: D2 had one revision round (pilot → D2). On dev2 it
  was not revised again. SHA-256 of every file of B, C, D, D2, E and F, of `cases.json`
  and of every gold file is in `results/freeze-holdout.json`. Holdout runs start now:
  A, B, C, D, D2, F × 11 holdout cases × 2 repeats, plus E on the three `how_it_works` cases.
- 2026-11-28, during holdout: `cases.json` gained one probe case `x1-repo-page` (split
  `probe`, a page-output request on the h3 repository) to test the "one figure, about five
  boxes" assumption, which chat answers never exercised (no Mermaid in 18 B runs). It is
  outside the decision rule. The file was re-serialized, so its hash differs from the
  freeze; the holdout cases' content is unchanged: every holdout run's recorded prompt equals the invocation prefix plus the current `cases.json` prompt (138/138).
- 2026-11-28, after holdout judging (no arm or rule changed): the registered pairs D–A,
  D–F and D–B were judged late with both judges because the first pair list left them
  out. Robustness checks added after the results: Claude-judge paired differences,
  case-clustered tests (n = 11) and two-judge Wilson bounds (`harness/stats.py`). The
  routing probe had sent four holdout prompts to B before the holdout runs, for load
  detection only; no answers were kept. Outcome under rule 4: no arm beats A on the
  decision metrics (D–A two-judge score 0.705, Wilson lower 0.496). kws-explain (D2) is
  kept as an on-demand prototype on secondary evidence (critical judgment, traceability,
  injection reporting), stated as such in the report.
