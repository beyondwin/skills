# korean-writing-editor testing

Activation is explicit-only. No live run covers the current version, so current host
behavior is `not_measured`.

Offline fixtures (fixed examples that lock the rules without a model) live in
`tests/products/korean-writing-editor/offline/`. Keep the thirty-seven property
cases (`normative=10 preservation=9 noop=7 voice=4 trigger=7`) and the mutation
checks in its `cases.json` and `run.py`. A mutation check confirms that a
deliberately broken candidate fails.

## Payload checks

`--scope full` also reads `README.md` and `README.ko.md` as required payload
(installed files) files. It then checks that every local link in a copied
standalone payload leads to a real file inside that payload. Repository doc
links are absolute GitHub URLs, so their status is not checked over the
network.

The product package regression tests check `release.toml`, `SKILL.md`, the
dated CHANGELOG entry, and rejection of a broken README link together.
They also check that the description is trigger-only: it starts with
"Use when" or "Use only when", and every sentence starts with "Use" or
"Do not use".

## Deterministic fixtures

- Trigger work needs both a positive record and a near-miss (a similar,
  out-of-scope request) record.
- Mode, output, and preservation work need matching `expected_mode` and
  `expected_noop` records.
- A triggered record's `request` contains its `source`, so a reference
  candidate never relies on text the request did not supply.
- `expected_noop: true` means the candidate equals the source;
  `expected_noop: false` means it differs. A near-miss candidate is a short
  handoff line, never the echoed source.
- Voice cases protect a small span of tone or attitude. Do not require the
  whole candidate string to match the source.
- Mixed normative cases may protect an already-correct obligation or modality
  span in the same record as a local spelling fix.
- A candidate with a process preamble must fail the replaced
  `norm-spacing-can-01` properties.
- `norm-grammar-particle-correct-09` and `norm-grammar-particle-polish-10`
  check that the same obvious duplicated-particle error is fixed in both
  modes. A candidate that leaves the source error, and one that turns the
  ambivalent final clause into certainty, must each fail their own mutation
  check.
- `trigger-diagnose-05` is `diagnose` findings. It fails if it has a rewritten
  draft, the unchanged source, or a process preamble.
- `trigger-diagnose-clean-07` is `diagnose` on clean text: one "nothing to
  fix" line. Returning the unchanged source fails.
- `trigger-explicit-no-text-06` is an explicit call with no source text. The
  reply asks once for the text; a no-op handoff fails.
- `meaning-quote-07` keeps the speaker, the quoted words, and the reporting
  verb. Swapping the reporting verb fails its mutation check.
- Each of these mutations must also fail: the English and Korean skill-usage
  preambles on `norm-spacing-can-01`, the possibility-to-maybe substitution on
  `meaning-negation-01`, and refuse-then-translate on
  `trigger-translation-03`.
- `--self-test` runs the evaluator's own unit tests and combines with
  `--scope`; the package tests run that combination.
- A fixture pass proves only the offline oracle (answer checker) contract. It
  does not prove live model quality.

## Live evidence limits

The 2.0.8 offline additions are `meaning-scoped-edit-09` and
`noop-context-patterns-07`. The former repairs a selected paragraph while
retaining an error elsewhere; mutations also test lost context and date drift.
The latter rejects needless terminology, contrast, and register changes.
The live `noop-repetition-voice` control now combines deliberate repetition,
technical language, and a typo outside the requested span. Its unit test
accepts the unchanged body and rejects four altered candidates. These are oracle
checks and prepared live inputs, not before/after model measurements.

`tests/products/korean-writing-editor/live/` holds 14 synthetic cases and `judge.py`,
which judges one saved response.
`tests/products/korean-writing-editor/live/README.md` owns the procedure and status
names. The judge makes no model call: the runner that planned, reserved, resumed, and reviewed 122 calls
was removed on 2026-12-17 without a recorded baseline
([case](../../../learning/cases/2026-12-17-retire-korean-live-runner.md)).

When you change a live case or a judge rule, update `live_cases.json`, `judge.py`,
`tests/products/korean-writing-editor/test_judge.py`, and that README together. Live cases
are synthetic. Do not put private manuscripts or full transcripts in these files.

Near-miss live cases forbid markers of the excluded task's output, and edit
cases fail on skill or mode narration (`process_narration`).

## Past checks

Runs from October 2026 (2.0.5 to 3.0.1) are in the
[dated record](../../../research/2026-10-korean-writing-editor-checks/README.md). In short,
n = 2 per cell unless the record says otherwise:

- Codex CLI 0.157.1, `gpt-6-astra`, effort high: the 2.0.6 output contract held in all six
  synthetic cases, and both explicit call forms loaded the skill.
- The preservation probe kept every protected meaning in 12 of 12 runs on 2.0.6 and 2.0.7.
- The implicit-activation results predate the explicit-only policy and no longer apply.
- Claude Code 2.1.351, 3.0.2, on 2026-12-18: the model could not invoke the skill even when
  told to, and did when `disable-model-invocation` was removed (n = 1 each,
  [case](../../../learning/cases/2026-12-17-repository-renewal.md)).
  This checks the invocation policy only and does not make Claude Code a supported host.
- Nothing after 2.0.7 has a live run on Codex.

## Commands

```bash
python3 scripts/verify.py --skill korean-writing-editor
python3 scripts/verify.py
python3 tests/products/korean-writing-editor/offline/run.py --self-test --scope full
python3 tests/products/korean-writing-editor/live/judge.py prompts
git diff --check
```

A live canary (a small real-call check) is optional and reported separately.
Do not describe offline fixture results as evidence of live calls or model
quality. Do not put provider IDs in `SKILL.md`. Live runs are local, explicit,
optional, may cost money, and are not required by CI.
