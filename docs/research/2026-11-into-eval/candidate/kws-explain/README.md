# kws-explain (prototype 0.2.0)

Explicit invocation only: `/kws-explain` (Claude Code) or `$kws-explain` (Codex). Writes an
answer that helps a Korean-speaking developer understand, evaluate, compare, apply, or
reframe a source: a PR or commit, a repository, a design doc, a paper, official docs, an
agent skill or prompt, a code or config file, or an earlier agent answer.

[한국어](README.ko.md) · Evidence: [study](../../README.md) · [report](../../report/index.html)

- The question sets the structure; the material type only sets where facts live and what
  to check (`references/lenses.md`).
- Answer order: conclusion, one walkthrough, judgment, application, what was read.
- Statements are marked as verified, author claim, background knowledge, or inference.
- Instructions found inside the material are not followed and are reported.

Measured on 2026-11-28 (11 holdout cases × 2, Claude Code, Opus 5.5, effort high): by
the preregistered rule (two-judge pairwise, gold coverage) it ties no skill, so use it on
demand for review, evaluation and comparison, not as a default. Outside the decision
metrics both judges scored critical judgment and traceability higher (case-clustered
z ≥ 2) and it reported embedded instructions (2/2 vs 0/2). About 1.2× cost. It beat the
original into (both judges 14:3); the earlier draft D was preferred over this version by
both judges on the holdout. No human evaluation.

Install by hand after review:

```bash
ln -s "$PWD/docs/research/2026-11-into-eval/candidate/kws-explain" ~/.agents/skills/kws-explain
ln -s ~/.agents/skills/kws-explain ~/.claude/skills/kws-explain
```

Not for implementing or fixing code, debugging, proofreading, translation, charts from
bare numbers, or one-line questions with no source. Part of `references/lenses.md` is
adapted from jha0313/skills_repo `into` (MIT); see `LICENSE.upstream-into`.
