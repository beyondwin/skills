# Korean Writing Editor live cases

Fourteen synthetic cases and a judge for one saved response. Nothing here calls a model,
and CI never needs a live run. Run a prompt only within a scope the owner approved; it may
cost money.

## Use

```bash
python3 tests/products/korean-writing-editor/live/judge.py prompts
python3 tests/products/korean-writing-editor/live/judge.py judge <case-id> <response.txt>
python3 tests/products/korean-writing-editor/live/judge.py judge <case-id> <events.jsonl> --codex-json
```

1. Follow the isolation and evidence rules in `AGENTS.md`. Give each call a fresh empty
   directory outside this checkout, so it cannot read the answer key.
2. Save the response, or the output of `codex exec --json`, outside tracked source.
3. Judge it. `judge` exits 1 for `failed` and 2 when it cannot judge, for example when the
   Codex events do not end with a completed turn.
4. Record the skill-text hash, host version, actual model and effort, and counts in a dated
   study under `docs/research/`, and keep a one-line summary with a link in the product's
   `testing.md`. Do not commit responses.

## Status

- `failed`: a declared hard property broke. Examples are a changed number, a lost quote or
  name, a rewritten draft in `diagnose`, skill or mode narration in an edit, an excluded
  task that was performed anyway, or an observed run of the command quoted in the source.
- `partially_verified`: no hard property broke, but meaning, attribution, activation, or
  command execution could not be established by rule. Read the response yourself.
- `verified`: every declared property has a positive canonical form and matched it. This
  never means general writing quality.

Codex events count as partial evidence even after the turn completes, so a missing command
event does not prove that no command ran. The evidence limits for `diagnose` are in the
[product contract](../../../../docs/maintainers/products/korean-writing-editor/contract.md#diagnostic-evidence-limits).

`repeats`, `band`, and `review_axes` are planning fields: how often to repeat a case, what
kind of case it is, and what a human reader should look at.
