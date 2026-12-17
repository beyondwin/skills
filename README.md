# beyondwin/skills

[한국어](README.ko.md)

[![CI](https://github.com/beyondwin/skills/actions/workflows/verify.yml/badge.svg)](https://github.com/beyondwin/skills/actions/workflows/verify.yml)
[![Release](https://img.shields.io/github/v/release/beyondwin/skills)](https://github.com/beyondwin/skills/releases)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

Four skills for AI coding tools: Codex and Claude Code. Install only
the ones you want; each one stands alone.

The supported OS is macOS only. Windows and Linux are unsupported. A passing Ubuntu CI
run is not Linux support and is not macOS support evidence.

## Skills

These are the current standalone products. A host is the tool that runs the skill.

| Skill | What it does | Hosts |
| --- | --- | --- |
| [`korean-writing-editor`](skills/korean-writing-editor/README.md) | Fixes spelling and sentences in Korean text you already have, keeping the meaning. | Codex |
| [`how-it-works`](skills/how-it-works/README.md) | Explains how something works, with a diagram, at the depth you pick. | Codex, Claude Code |
| [`kws-api-guide`](skills/kws-api-guide/README.md) | Checks new or changed APIs against server code and writes an integration guide as a Claude artifact or local HTML file. | Claude Code |
| [`kws-book-writer`](skills/kws-book-writer/README.md) | Drafts a Korean technical or nonfiction book from an approved plan, chapter by chapter, with fact and acceptance checks. | Claude Code |

Each skill README shows how to install it and make the first call.

## Install

In Codex, install Korean Writing Editor with
`$skill-installer` ([Codex install](docs/users/en/install-codex.md)):

```text
$skill-installer https://github.com/beyondwin/skills/tree/main/skills/korean-writing-editor
```

How It Works links from a clone of this repo
([Local links](docs/users/en/install-local.md)):

- https://github.com/beyondwin/skills/tree/main/skills/how-it-works

API Guide and KWS Book Writer run in Claude Code only. They also link from a clone
([Local links](docs/users/en/install-local.md)):

- https://github.com/beyondwin/skills/tree/main/skills/kws-api-guide
- https://github.com/beyondwin/skills/tree/main/skills/kws-book-writer

Updates, removal, and every option are in [Installation](docs/users/en/installation.md).

## Verify

Run this command from the repository root with Python 3.11 or newer.
It checks repository contracts offline without credentials or model calls.
See [what a pass means](docs/users/en/verification.md) for the limits of these checks.

```bash
python3 scripts/verify.py
```

## Docs

- [Documentation index](docs/README.md): user guides, maintainer docs, research, decisions
- [Compatibility](docs/users/en/compatibility.md) and [Safety and privacy](docs/users/en/safety-and-privacy.md) (no telemetry)
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Code of conduct](CODE_OF_CONDUCT.md)

## License

Apache-2.0. See [LICENSE](LICENSE).
