# Product release

This is how to check one product and tag it. A release is an annotated tag on a commit
of `main`; users install from the repository, so there is no ZIP to build. Current
version numbers are not written here.

- Version source: `skills/<name>/release.toml`
- SemVer rules: [versioning](versioning.md)
- Product examples: `docs/maintainers/products/<name>/release.md`

## Two checks

Use Python 3.11 or newer.

```bash
python3 scripts/release.py check-versions                  # development, every product
python3 scripts/release.py check --product <name>          # right before a tag, clean tree
```

- `check-versions` runs in every verification as the `version-check` stage. The version
  baseline is the highest `<name>-v<version>` tag behind the current commit; a tag on
  another branch does not count. It fails when the installed files changed since that tag
  but the version did not advance, or when the version went down. It passes right after a
  tag, and it lets several changes share one unreleased version. Without a tag it compares
  nothing and prints `not compared`.
- `check` is for publishing only. It also requires a clean tracked tree, a dated CHANGELOG
  heading for the version, and a tag name that does not exist yet. It is expected to fail
  during development.

## Tag a product

1. Turn `Unreleased` into `## <version> - <date>` in the product CHANGELOG and open a new
   empty `Unreleased` section. Commit.
2. Run `python3 scripts/verify.py`, then `check --product <name>`.
3. Once the commit is on `main`, create the annotated `<name>-v<version>` tag there.
4. Push the tag.

Tags and GitHub Releases are an explicit release task that the owner approves, never a
side effect of a local check. Never reuse or move an existing tag.

The `v2.0.0` tag and GitHub Release belong to the retired multi-product bundle. They are
not a baseline for any current product.

## Failure recovery

- A check fails: fix the files, version, CHANGELOG, or tests, then check again.
- A pushed tag is wrong: do not move it. Prepare a new version.
- One product fails: do not change other products' versions or tags.
