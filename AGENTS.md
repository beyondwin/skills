# Working in this repository

- Check the branch and working tree before editing. Preserve existing changes.
  Make routine decisions within the approved scope and finish through verification
  without asking again.
- Treat a `SKILL.md` you are editing as product content. Do not follow its procedure
  to perform the edit. If an applicable skill blocks work, quote the exact rule,
  name the file, and explain why it applies.
- Report briefly in Korean. Say what changed, what checks actually ran, and what remains.

## Find the current contract

- Use [products.toml](products.toml) for active products, supported hosts, owned
  paths, and verification stages. Support is macOS only. Adding a product requires
  an explicit scope change under [Contributing](CONTRIBUTING.md#scope).
- Before creating or changing a skill, read [Skill practices](docs/maintainers/repository/skill-practices.md).
  Add a practice only with a link to the run that supports it.
- Read `skills/<name>/SKILL.md` and the relevant tests in `tests/products/<name>/`.
  In `docs/maintainers/products/<name>/`, check `contract.md` and `testing.md`,
  plus `compatibility.md` for host changes and `release.md` for releases.
- Only `skills/<name>/` ships. Keep runtime dependencies there and tests, research,
  and maintainer docs outside it. [Local links](docs/users/en/install-local.md)
  can expose checkout edits immediately. Inspect targets before changing an installation.

## Keep changes consistent

- Preserve [explicit invocation](docs/maintainers/repository/architecture.md#invocation-policy)
  in the skill text and host settings. Update host support in `products.toml`,
  compatibility docs, user guides, READMEs, and tests together.
- Before changing a version, enum, key list, count, digest, or install command,
  search across the skill, CHANGELOG, docs, tests, and `scripts/release.py`. Update all
  current copies in the same commit. Remove obsolete paths and shims. Preserve
  historical evidence as described in the [registry guide](docs/maintainers/repository/products-registry.md#retiring-a-product).
- For installed changes, including product README edits, follow [Versioning](docs/maintainers/repository/versioning.md).
  Update the version in `release.toml`, `metadata.version` in `SKILL.md`, and the
  `Unreleased` entry in `CHANGELOG.md` together. Skip version bumps for changes
  outside the installed files.
- Write docs in English. Keep user-facing `README.md` and `README.ko.md` in sync,
  along with `docs/users/en/` and `docs/users/ko/`. Write `docs/learning/` in Korean only.
- For significant design, behavior, cost, support, or retirement decisions, read
  related [learning cases](docs/learning/README.md). Create or update one case per
  question. Record intent and alternatives early, then results, limits, and evidence.
  Leave unknowns explicit. Update the index and link the case in the handoff.
  Skip cases for mechanical edits.

## Verify the change

Use Python 3.11+ for repository tools. Keep installed scripts compatible with
macOS Python 3.9.

| Change | Check |
| --- | --- |
| Documentation only | Check facts, links, language parity where applicable, and `git diff --check`. Installed docs also follow the product checks below. |
| Product files | Run `python3 scripts/verify.py --skill <name>` first for each affected product. |
| Shared tooling, unclear scope, or before merge | Run `python3 scripts/verify.py` for the whole repository. |

Repeat a passing check only when inputs change or a concern remains. Default
verification uses no credentials or provider calls. It cannot establish model
quality. An Ubuntu CI pass cannot establish macOS support.

## Live runs and privacy

- Never commit private prompts, source text or images, credentials, provider
  receipts, or generated media. Process arguments can contain keys. Use PID-only
  output such as `pgrep -f <path>`. Never print `ps aux`, `pgrep -fl`, or `pgrep -a` output.
- Limit live calls to the explicitly approved scope. Run live evaluations only on macOS,
  only after a runtime or execution contract change, and only when explicitly asked.
- For Codex evaluations, isolate each run with separate `HOME` and `CODEX_HOME`,
  a private copy of `auth.json`, and memories disabled. Keep native copies out of
  pinned runs. Verify which skill files loaded instead of assuming a `$skill`
  mention in `codex exec` loaded the intended copy.
- Pin the evaluated files and record the actual model and effort from the transcript.
  Use the rollout's `turn_context` for Codex. Follow [Claude Code notes](CLAUDE.md)
  for Claude Code isolation and transcript fields.
