# how-it-works checks, October 2026

Dated checks of versions 3.0.1 to 4.0.1, moved unchanged from the product's
[testing guide](../../maintainers/products/how-it-works/testing.md) on 2026-12-17. They do
not describe current behavior: the skill has been explicit-only since 2026-10-24.

## Instruction cleanup, 2026-10-28

Version 4.0.1 removes repeated routing/runtime prose, per-rung visual overlays,
and source-policy paragraphs. The inline skeleton mirror remains: its presence
addresses the recorded small-model formatting failures below. The six required
parts, explicit-only policy, rung precedence, diagram counts, and same-turn default
remain unchanged.

A scope question no longer requires inventing unknown intent-template fields.
The forced negative-definition slot, isolated pizza prohibition, and unused
mind-map instruction are removed; misconceptions are explained only when relevant.
Those instructions had no recorded regression evidence in the reviewed history.
Static fixtures and reference-ownership checks do not establish a quality or cost
improvement, or behavior equivalence on a live host.

## Explicit-only fixture repair, 2026-10-28

The live `implicit-dns-path` prompt now expects non-activation, matching the
2026-10-24 explicit-only policy. Both that case and `near-miss-debug` keep all
output dimensions unmeasured. A regression test rejects a record that marks
implicit invocation as passing while claiming observed skill loading. This is
validation of declared evidence, not a new host observation.

## Live record, 2026-10-01

Format probe for the inlined reply skeleton (3.0.2), on macOS with Claude Code 2.1.284.
Each run used a fresh Git repo with the skill copied to `<repo>/.claude/skills/how-it-works/`
and `claude -p --setting-sources project --strict-mcp-config` (a pilot with a marker line
confirmed that only the project copy loads). Before = the shipped 3.0.1 text
(`SKILL.md` `be952cba`). P1 and P2 "after" ran an intermediate 3.0.2 text
(`e00d4e05`) whose skeleton printed Korean / English labels side by side; Haiku
echoed both, so the skeleton was made one-language with the intent line first. P3
"after" ran that text (`e589d7bb`, the 3.0.2 text before the version bump; the
shipped 3.0.2 `SKILL.md` also changes the Runtime line to read the EXPLAIN list). Scoring: `observe_text` (fence,
hop ids), the `# … · <rung>` title, the four section headings, the next-move line,
reference reads from the stream, and sentence endings.

| Set | Model | Prompt | Before | After |
| --- | --- | --- | --- | --- |
| P1 | opus, effort high | Korean "how does DNS work" ×3, English path-depth rebase ×2 | 5/5 all checks | 5/5 all checks |
| P2 | opus, effort high | a long technical answer, then a Korean "I don't get it, explain it simply with how-it-works" turn (`--resume`) ×3 | 3/3 | 3/3 |
| P3 | sonnet | Korean DNS ×3 (after: + English ×1) | hop ids 2/3 (the run that skipped the references failed) | hop ids 4/4; references read 3/3 Korean |
| P3 | haiku | Korean DNS ×3 (after: + English ×1) | title 1/3, headings 1/3, next line 2/3, hop ids 0/3 | title 4/4, headings 4/4, next line 4/4, hop ids 2/4 |

All Korean replies in both arms used the polite-informal register the skill asks for. Claude Code cost per call was $0.16-0.21
(opus), $0.42-0.55 (two-turn opus), about $0.08 (sonnet), and about $0.03 (haiku).

Limits: n is small (3-5 per cell). Opus 5.5 kept the format with the old text too, so
the gain shows only on smaller models; the failures in the real 3.0.0 runs came from an
earlier model mid-conversation. Haiku still skipped the reference reads and missed hop
ids in 2/4. Skill loading was observed from the stream (`Skill` tool_use and the
injected body), not recorded as a schema 2 file. Codex and implicit activation were not
run.

## Implicit activation, 2026-10-02

Claude Code 2.1.284, `claude -p`, Opus 5.5 at effort high, the 3.0.2 skill copied into
a fresh repository's `.claude/skills/` with `--setting-sources project` (`SKILL.md`
`4a5751e95195`). No skill name in the prompt.

| Request | Skill tool called |
| --- | --- |
| Historical `implicit-positive` case (DNS path, Korean) | 2/2, a path-rung reply |
| "I don't get how the TCP handshake works; start from the principle" (Korean, using two of the description's cue phrases) | 2/2, a picture-rung reply |
| `near-miss-debug` from `cases.json` (fix a failing DNS resolver test) | 0/2; looked for the code instead |

The description's bounds hold on Opus 5.5 in both directions, so the trigger stays as
it is. The four real activations so far all came mid-conversation after an earlier
answer; no real request is known to have been missed, so there is no evidence for a
wider trigger. n = 2 per row; about $1.0 in all.

## Trigger eval and format probe, 2026-10-02

Recorded in full in the [skill trigger eval](../2026-10-skill-trigger-eval/README.md).

**Trigger eval.** It ran with the user's whole skill set installed, on two hosts:
- Claude Code: every enabled skill, the eli5, claude-md-management and commit-commands
  plugins, and the superpowers hook, on opus/high.
- Codex: every installed skill and plugin, on gpt-6-astra/high.

The 3.0.2 text (`4a5751e9`) loaded for 24 of 24 positives on each host and for 0 of 24
near-misses. The near-misses were a one-line lookup, debugging, ELI5, review, translation,
implementation, a child-register request, a summary, a decision, and a data chart. eli5 took
the ELI5 request and dataviz took the chart. There were 12 prompts per kind with 4 held out,
two repeats each. All prompts were single-turn in fresh sessions, so the real
mid-conversation path ("I don't get it") is covered by only one pasted-context prompt. The
description stays as it is.

**Format probe, 3.0.2 against 3.0.3.** Claude Code, `/how-it-works`, a fresh repository
holding only this skill, `--setting-sources project`, n = 4 per cell (3 Korean DNS, 1
English rebase).

| Model | Text | Mermaid, hop ids, title, headings, next line | `references/output.md` read |
| --- | --- | --- | --- |
| opus/high | 3.0.2 / 3.0.3 (`91fa3aa9`) | 4/4 / 4/4 | 0/4 / 0/4 |
| sonnet | 3.0.2 / 3.0.3 | 4/4 / 4/4 | 3/4 / 4/4 |
| haiku | 3.0.2 / 3.0.3 | 4/4 / 4/4 | 0/4 / 3/4 |

Removing the Dump gate table and the restated rung rules cost nothing measurable. Haiku
matched hop ids in all 8 runs here, against 2 of 4 on 2026-10-01, which is within run-to-run
spread at this n. About $2.9 in all.
