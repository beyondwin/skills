# kws-api-guide release

The version source is `skills/kws-api-guide/release.toml`. `SKILL.md` `metadata.version` is a
verified copy. The change history is `CHANGELOG.md` in the same directory. The shared
decision table is in [versioning](../../repository/versioning.md).

A published version is one with a `kws-api-guide-v<version>` tag. There are no GitHub Releases for
single products.

## SemVer examples

- PATCH: a broken reference link, a template style fix, a README install fix
- MINOR: a new optional input or an optional page section
- MAJOR: changing the default scope, the page skeleton or card order, the publish target,
  or adding a required host tool
- No bump: tests or maintainer docs only

## Check and tag

For the shared steps, see
[`docs/maintainers/repository/release.md`](../../repository/release.md). The check before a
tag is `python3 scripts/release.py check --product kws-api-guide`. The product tag is
`kws-api-guide-v<version>`.

This command does not create a tag or a GitHub Release.
