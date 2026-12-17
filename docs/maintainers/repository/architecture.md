# Repository architecture

This repository holds four skills that install separately. This doc says where to look
and what to check when you change something. Apache-2.0 applies to the root and to
each skill.

## At a glance

The current products are the ones in `products.toml`: `korean-writing-editor`,
`how-it-works`, `kws-api-guide`, and `kws-book-writer`. Each has
its own version and [installation method](../../users/en/installation.md).

```mermaid
flowchart TB
  R["products.toml<br/>name · paths · hosts"]
  subgraph live ["Current products"]
    K[korean-writing-editor]
    H[how-it-works]
    A[kws-api-guide]
    B[kws-book-writer]
  end
  R --> live
  live --> SK["skills/ payload"]
  live --> T["tests/products/"]
  live --> D["docs/maintainers/products/"]
```

Install individual skills from a GitHub path or a local clone.
The root does not own plugin metadata. There is no `.codex-plugin/` at the root.

Where to look:

| Task | Doc |
| --- | --- |
| Install or choose a skill | [User guide](../../users/en/installation.md), each product README |
| Change product behavior | That product's `contract.md` and `SKILL.md` |
| Tree boundaries and check scope | This doc |
| Versions and tags | [Versioning](versioning.md) |

## Terms

Contract identifiers stay as written. `SKILL.md` and runtime `references/` are
English because agents run them. Product `README.md` and product maintainer docs are
English; the Korean guide is `README.ko.md`
([products registry](products-registry.md#doc-languages)).

| Term | Meaning |
| --- | --- |
| payload | The skill folder users install: `skills/<name>/` |
| development evidence | Tests and maintainer docs. Never installed |
| standalone product | A skill listed in `products.toml` that installs on its own |
| host | The program that runs a skill: Codex or Claude Code. Each product's `supported_hosts` in `products.toml` decides |
| supported OS | macOS only. Windows and Linux are unsupported. Passing Ubuntu CI is not OS support |
| selector | An option that narrows which checks run: `--skill <name>` |
| digest | The SHA-256 fingerprint of a payload. Tests never pin docs this way; they check phrases and facts |
| fixture | A prepared test example |
| smoke | One real install-and-run check |
| `not_measured` | Not yet checked in this environment |
| `current-bounded` | Tied to a version and hash only. Does not prove a real run |

## Payload and development evidence

Each installation exposes one `skills/<name>/` folder. Files needed at run time and user
guides go there. Tests, maintainer docs, live evidence, and repository tools stay
outside the payload.

In the payload:

| Path | Role |
| --- | --- |
| `skills/<name>/SKILL.md`, `references/`, `agents/`, `LICENSE.txt`, runtime `scripts/` | Run contract and runtime |
| `skills/<name>/README.md` (English), `README.ko.md` (Korean) | Product user guide |
| `skills/<name>/CHANGELOG.md` | Product change history |
| `skills/<name>/release.toml` | Product version source |

Repository only, never installed:

| Path | Role |
| --- | --- |
| `products.toml` | Current standalone product list. See [products registry](products-registry.md) |
| `tests/repository/` | Manifest, links, packaging, public doc facts |
| `tests/products/korean-writing-editor/offline/` | Deterministic trigger, mode, preservation, and output fixtures |
| `tests/products/korean-writing-editor/live/` | Synthetic live cases and a judge for one saved response. Makes no model call |
| `tests/products/how-it-works/` | Synthetic DNS and rebase fixtures and payload tests |
| `tests/products/kws-api-guide/` | Payload contract tests for frontmatter, references, and the page skeleton |
| `tests/products/kws-book-writer/` | Payload contract tests and synthetic `book_check.py` fixtures |
| `docs/README.md` | Routes to install, use, maintain, research, and decisions |
| `docs/users/` | Shared install, compatibility, safety, and verification guides |
| `docs/maintainers/` | Architecture, registry, versioning, release, product rules |
| `docs/research/` | Measured studies of skills and workflows, including retired products, and their harnesses. Does not define the current contract. Live-call code is not verified |
| `docs/learning/` | Durable decision cases and conditional insights. See [learning](../../learning/README.md). Historical names are evidence, not supported products or aliases |
| `scripts/verify.py` | Model-free checks |
| `scripts/changed_targets.py` | Picks the CI check scope from changed paths |
| `scripts/release.py` | Version check for every product and the pre-tag check. See [release](release.md) |

The learning index, cases, insights, and templates are Korean originals. They have
no parallel English copy; product and maintainer documentation keep their existing
language rules.

Temporary designs and plans stay in the working branch. Record significant choices
and outcomes in a learning case before removing the plan; Git history retains it.

Payload folder rules:

- No `CHANGE_PROTOCOL.md`, `evals/`, `tests/`, `test_*.py`, or `cases.json`.
- `README.md`, `README.ko.md`, `CHANGELOG.md`, and `release.toml` are allowed and
  required.

Each product's `testing.md` owns its fixture path details.

## Invocation policy

Every product requires explicit invocation. Each payload carries
`agents/openai.yaml` with `policy.allow_implicit_invocation: false`, which Codex reads.
Each `SKILL.md` also carries `disable-model-invocation: true`, which Claude Code reads.
It is required even for products that do not support Claude Code, because a local skill
hub can link every product into `~/.claude/skills`. It does not add a supported host.
Other host-specific frontmatter fields remain rejected for multi-host products.

## Interfaces

- Skill identity: the folder name, `SKILL.md` `name`, and the product's `release.toml`
  name must match. The `release.toml` version must equal `SKILL.md`
  `metadata.version`. `license: Apache-2.0` is top-level frontmatter.
- Public facts: Korean and English user docs must agree on commands, support status,
  and limits. The product's `release.toml` owns the current version literal.

## Verification scope

Repository tools require Python 3.11 or newer for standard-library `tomllib`.
Installed skill use does not require these development tools; product runtime
scripts retain compatibility with stock macOS Python 3.9.

Required local check:

```bash
python3 scripts/verify.py
```

It runs with no credentials and no provider calls. To narrow it to one product, add
the selector: `python3 scripts/verify.py --skill <name>`.

In CI, [changed_targets.py](../../../scripts/changed_targets.py) uses the
[event and path rules](../../../scripts/lib/change_routing.py) to select checks.

- Pull requests that touch only `owned_paths` in `products.toml` run one
  `--skill <name>` job per affected product, plus a `--repository` job. That job runs the
  repository contract, because a product change can break links or public guides.
- Shared paths, unknown paths, an empty diff, or a failed diff run the full check
  without a selector. A push to `main` or a manual run also checks the whole repository.

Local verification uses the arguments you pass. Run the full check before merging.

Live evaluation is an explicit local task; no repository tool starts one.

Product protocols:
[korean-writing-editor](../products/korean-writing-editor/contract.md),
[how-it-works](../products/how-it-works/contract.md),
[kws-api-guide](../products/kws-api-guide/contract.md),
[kws-book-writer](../products/kws-book-writer/contract.md).
