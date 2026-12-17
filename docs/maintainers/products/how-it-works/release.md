# how-it-works release

This document sets when to bump how-it-works' version and how to check a release. The
version source is `skills/how-it-works/release.toml`. `SKILL.md` `metadata.version` is
a verified copy. The human-readable change history is `CHANGELOG.md` in the same
directory. The shared decision table is in [versioning](../../repository/versioning.md).

A published version is one with a `how-it-works-v<version>` tag. There are no GitHub
Releases for single products.

The README still says live runs are `not_measured`, although a study loaded these files
([Testing](testing.md#past-checks)). Correct it with the next installed-file change; the
wording alone does not justify a version.

## SemVer examples

- PATCH: a broken relative link, an install README fix, a defect fix that restores a
  documented rule
- MINOR: a new optional alias that keeps the default picture rung
- MAJOR: dropping the numbered hop list from the required output, requiring a host
  tool, activating on `/eli5`, or changing the default rung
- No bump: fixture comments that are not installed, or maintainer-doc-only changes

3.0.0 was a MAJOR: it made picture the default rung and removed the depth question.
3.0.1 is a PATCH: English-first docs and English instruction text, same behavior.
3.0.2 is a PATCH: the reply skeleton is inlined in `SKILL.md`, references are read
whenever the host can, and the rung rules contradicting each other are aligned.
3.0.3 is a PATCH: a requested analogy follows the mapped-analogy rule `output.md`
already documented instead of being refused, and `SKILL.md` drops restated rules.

Rules:

- Bump SemVer when behavior changes. Don't bump for wording-only changes outside the
  installed files.
- When installed files change, the `release.toml` and `SKILL.md` versions and the
  product CHANGELOG entry must be in the same change.

## Check and tag

For the shared steps and failure recovery, see
[`docs/maintainers/repository/release.md`](../../repository/release.md). The check before a
tag is `python3 scripts/release.py check --product how-it-works`. The product tag is
`how-it-works-v<version>`.

This command does not create a tag or a GitHub Release.
