# korean-writing-editor release

The version source is `skills/korean-writing-editor/release.toml`. The
`metadata.version` in `SKILL.md` is a checked copy. The user-facing history is
`CHANGELOG.md` in the same directory. The shared decision table is in
[Versioning](../../repository/versioning.md).

## Version rules

Follow the shared version rules for every installed-file change. Changes to
`SKILL.md` or runtime references require at least a PATCH, including wording
cleanup; installed README or package information changes also require a PATCH.
Changes confined to tests, the live harness, dated reports, or maintainer docs
are not installed and do not bump the skill version.

- PATCH: fixing a broken relative link, correcting an installed README, or a
  defect fix that restores the documented `correct` branch
- MINOR: a new optional argument that keeps `polish` as the default
- MAJOR: changing the default mode to `diagnose`, or implicitly activating a
  near-miss (a similar, out-of-scope request) that used to do nothing
- None: live-harness-only changes, dated-report format changes, and maintainer
  docs that are not installed

When installed files change, the version decision in `release.toml` and
`SKILL.md` and the product CHANGELOG entry must be in the same change.

## Release evidence

Release evidence must include all of:

- `python3 scripts/verify.py --skill korean-writing-editor`
- the thirty-seven offline cases (`normative=10 preservation=9 noop=7 voice=4 trigger=7`)
- a README relative-link check on a copied standalone payload

`release.toml` sets the current standalone version. Local preparation alone
does not publish a new GitHub tag or Release.

## Check and tag

For the shared steps and failure recovery, see
[`docs/maintainers/repository/release.md`](../../repository/release.md). The check before a
tag is `python3 scripts/release.py check --product korean-writing-editor`. The product tag
is `korean-writing-editor-v<version>`.
