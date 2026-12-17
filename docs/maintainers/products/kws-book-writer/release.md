# kws-book-writer release

The version source is `skills/kws-book-writer/release.toml`. `SKILL.md`
`metadata.version` is a verified copy. The change history is `CHANGELOG.md` in the same
directory. The shared decision table is in [versioning](../../repository/versioning.md).

A published version is one with a `kws-book-writer-v<version>` tag. There are no GitHub Releases for
single products.

## SemVer examples

- PATCH: a broken reference link, a report-only check fix, a README install fix
- MINOR: a new optional phase or report-only check, or an optional output format such as
  EPUB
- MAJOR: changing the workspace layout, the phase order, a hard-fail check, or the
  `book.json` schema, or adding a required host tool
- No bump: tests or maintainer docs only

## Check and tag

For the shared steps, see
[`docs/maintainers/repository/release.md`](../../repository/release.md). The check before a
tag is `python3 scripts/release.py check --product kws-book-writer`. The product tag is
`kws-book-writer-v<version>`.

This command does not create a tag or a GitHub Release.
