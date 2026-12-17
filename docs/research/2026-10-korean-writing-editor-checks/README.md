# korean-writing-editor checks, October 2026

Dated checks of versions 2.0.5 to 3.0.1, moved unchanged from the product's
[testing guide](../../maintainers/products/korean-writing-editor/testing.md) on 2026-12-17.
They do not describe current behavior: the skill has been explicit-only since 2026-10-24,
and "runner 18" was [removed](../../learning/cases/2026-12-17-retire-korean-live-runner.md)
in December.

## Instruction cleanup, 2026-10-28

Version 3.0.1 consolidates repeated hold, voice, and genre rules. Diagnosis has
its own branch; the editorial guide defers to the main preservation rules and
keeps the concrete examples. Decision classes are visible in diagnosis but only
on request for edit output. An authoritative normative basis does not require a
citation in every edit, and a permitted alternative is distinct from an uncertain
norm that needs a hold.

Source review checks those distinctions; package checks do not prove how a
model follows them. The 37-case offline oracle, its mutation checks, live
fixtures, runner identity, and budgets are unchanged. No before/after model
run or quality measurement was performed for 3.0.1.

## Codex smoke, 2026-10-01

A direct probe on macOS with Codex CLI 0.157.1, `codex exec --json`, model
`gpt-6-astra` with `model_reasoning_effort="high"` (the config default model is
refused for `codex exec` on a ChatGPT account). It is not a runner 18 baseline: no
reservation, receipt, or reviewer step, and the responses were judged by reading
them. Prompts were synthetic and are not stored.

Output contract, before and after the 2.0.6 text. Each run used a fresh empty
working directory and a copy of the skill passed by path (`SKILL.md` `3b8fca30` for
2.0.5; `b655ab67` for 2.0.6, the text before the version bump and before the last
Preservation Gate and hold-line wording fixes), so no repository `AGENTS.md` was
loaded. Two runs per
cell; every run read the pinned `SKILL.md`.

| Case | 2.0.5 | 2.0.6 |
| --- | --- | --- |
| `diagnose` on clean text | a free-form "no problem" sentence (2/2) | the one-line no-issue reply `SKILL.md` names (2/2) |
| high-stakes contract clause, no mode | corrected text only (2/2) | corrected text, then a needs-check line (2/2) |
| explicit call with no text | asks for the text (2/2) | asks for the text (2/2) |
| `polish` keeps a reporting verb | kept (2/2) | kept (2/2) |
| `correct` on an obligation sentence | exact expected sentence (2/2) | exact expected sentence (2/2) |
| explicit call asking for translation | refuses, no English (2/2) | refuses, no English (2/2) |

Discovery and activation, with the installed skill (`~/.agents/skills` link to
this checkout, 2.0.5 text; the activation bounds did not change in 2.0.6):

- explicit `$korean-writing-editor`: the rollout carries the installed `SKILL.md`
  as an injected skill block, and the reply is the corrected sentence (1/1 checked
  in a saved rollout, 2/2 replies correct);
- explicit `/korean-writing-editor`: the agent reads the installed `SKILL.md` and
  replies with the corrected sentence (2/2);
- implicit spelling request with no skill name: the skill loads and the reply is
  the corrected sentence (2/2);
- near-miss translation request with no skill name: the skill does not load and
  Codex translates normally (2/2).

Limits: n = 2 per cell; one model and effort; the 2.0.5-to-2.0.6 difference shows
in two of six cases, and the other four already passed on 2.0.5. Those four guard
against regressions; they do not tell the texts apart. The runner 18 baseline has
still not been executed.

## Claude Code activation probe, 2026-10-02

Claude Code 2.1.284, `claude -p`, Opus 5.5 at effort high, with the 2.0.6 skill
copied into a fresh repository's `.claude/skills/` and `--setting-sources project`
(`SKILL.md` `16ce16cb3964`). No skill name in the prompt. Prompts were synthetic and
are not stored.

| Request | Skill tool called | Reply |
| --- | --- | --- |
| spelling and spacing check of one Korean sentence | 2/2 | the corrected sentence only (2/2) |
| translate one Korean sentence into English | 0/2 | a normal translation (2/2) |

This matches the Codex result above, so implicit activation is right on both hosts
with the English-only description. Real use is still 0 on both hosts, so there is
no missed request to justify Korean trigger words in the description. n = 2 per
cell; about $0.25 in all.

## Codex trigger eval and preservation probe, 2026-10-02

Recorded in full in the [skill trigger eval](../2026-10-skill-trigger-eval/README.md).

**Trigger eval.** Codex gpt-6-astra/high with every installed skill and plugin. The 2.0.6 text
(`16ce16cb`) loaded for 24 of 24 proofreading requests: spelling and spacing, polishing an
email, typos only, a report paragraph, a notice, a PR description, and so on. It loaded for
0 of 24 near-misses: translation, drafting, summary, a spelling-rule question (doe vs dwae), AI detection,
author imitation, code review, small talk, detector evasion, and expansion. There were 12
prompts per kind with 4 held out, two repeats each. The description stays as it is.

**Preservation probe, 2.0.6 against 2.0.7.** Codex, an isolated home holding only this skill,
`$korean-writing-editor` with a short Korean request to fix spelling and spacing, on six
synthetic sentences. Each
sentence carries one invariant:
- negated obligation ("need not")
- modality ("it seems it may")
- a quantity with attribution ("about 30%, it said")
- partial negation ("not all")
- a limit ("not more than twice")
- negation with attribution ("said it did not oppose")

Both texts kept every invariant in 12 of 12 runs (two repeats each). In 1 of the 12 runs on
2.0.7 the model answered without opening SKILL.md. Stating the invariant list once
(`d8ccefa5`) cost nothing measurable at this n.
