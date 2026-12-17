# Codex install

[한국어](../ko/install-codex.md) · [Installation](installation.md) · [Compatibility](compatibility.md) · [Safety and privacy](safety-and-privacy.md) · [Verification](verification.md)

## Install with `$skill-installer`

In Codex, install [`korean-writing-editor`](../../../skills/korean-writing-editor/README.md) with `$skill-installer`:

```text
$skill-installer https://github.com/beyondwin/skills/tree/main/skills/korean-writing-editor
```

The editor lands in `$CODEX_HOME/skills/korean-writing-editor` (`~/.codex/skills` when `CODEX_HOME` is unset). If that folder already exists, the installer stops.

Then start a new turn and try the first call in the product README.

For How It Works, see [Local links](install-local.md) or the
[product README](../../../skills/how-it-works/README.md) for the Codex alternative.
API Guide and KWS Book Writer require Claude Code.

## Optional: third-party installer

For the Korean editor only, you can also use:

```text
npx skills add beyondwin/skills --skill korean-writing-editor
```

This is a third-party tool with its own release and telemetry policy.

## Optional: copy from a git clone

To skip both installers, clone the repo and copy one skill folder yourself:

```bash
git clone https://github.com/beyondwin/skills.git
cd skills
SKILL_SOURCE="$PWD/skills/korean-writing-editor"
SKILL_TARGET="${CODEX_HOME:-$HOME/.codex}/skills/korean-writing-editor"
ls -ld "$SKILL_SOURCE"
ls -ld "$SKILL_TARGET"
```

Copy the folder only if the target is absent. If you find a file, directory, or
symlink (including a broken link), stop and inspect it. Never copy through a link.

## Update and uninstall

First inspect the exact target:

```bash
SKILL_TARGET="${CODEX_HOME:-$HOME/.codex}/skills/korean-writing-editor"
ls -ld "$SKILL_TARGET"
```

Check that:

- the path ends in this skill's name
- it is the kind of entry you expect (a real folder or a link, and where a link points)
- `name` and `metadata.version` in its `SKILL.md` are what you expect

Only then remove that one path, and reinstall with `$skill-installer` if you are updating.

Never delete the parent `skills` folder or a home folder. Never pipe a remote script into a shell, and never replace an install you have not inspected.
