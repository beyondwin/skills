# Local links

[한국어](../ko/install-local.md) · [Installation](installation.md) · [Compatibility](compatibility.md) · [Safety and privacy](safety-and-privacy.md) · [Verification](verification.md)

How It Works, API Guide, and KWS Book Writer use a local link. You clone this repo once and add a link (symlink) from each host's skill folder to the skill folder in your clone. A `git pull` in the clone then updates every host at once.

Use the same clone for all the skills you link.

1. Open the root of your existing clone or clone once with the commands below.
2. Run the Python block once for each skill and host you want to link.
3. Start a new conversation and try the first call in the product README.

```bash
git clone https://github.com/beyondwin/skills.git
cd skills
```

## How to run the Python block

The block takes two arguments: the skill folder (source) and where the link goes (target). It checks that the source is a skill folder, treats an identical link as success, and never replaces a different link, a broken link, a file, or a folder. If something appears at the target while it runs, it stops; look at the target, then run it again.

In a terminal, enter the [first line for your skill and host](#first-line-by-skill-and-host) (`python3 - ... <<'PY'`), paste the block unchanged on the next lines, and end with `PY` on its own line. Keep the quotes around both arguments.

<!-- how-it-works-local-links -->
```python
import os
import sys
from pathlib import Path

if len(sys.argv) != 3:
    raise SystemExit("usage: python3 - SOURCE TARGET")
source = Path(sys.argv[1]).expanduser().resolve(strict=True)
target = Path(os.path.abspath(os.path.expanduser(sys.argv[2])))
if not source.is_dir() or not (source / "SKILL.md").is_file():
    raise SystemExit("source must be a skill directory")
if target.is_symlink():
    try:
        same = target.resolve(strict=True) == source
    except (OSError, RuntimeError):
        same = False
    if same:
        print("already linked")
        raise SystemExit(0)
    raise SystemExit("refusing different or dangling link")
if target.exists():
    raise SystemExit("refusing existing file or directory")
target.parent.mkdir(parents=True, exist_ok=True)
try:
    target.symlink_to(source, target_is_directory=True)
except FileExistsError:
    raise SystemExit("target appeared during installation; inspect it before retrying")
print("linked")
```

## First line by skill and host

Choose only the hosts you use. For How It Works on Codex, use
`~/.agents/skills/how-it-works` and avoid a second copy under `~/.codex`.
The Python block creates any missing parent directories.

### [how-it-works](../../../skills/how-it-works/README.md)

- Codex: `python3 - "$PWD/skills/how-it-works" "$HOME/.agents/skills/how-it-works" <<'PY'`
- Claude Code: `python3 - "$PWD/skills/how-it-works" "$HOME/.claude/skills/how-it-works" <<'PY'`

### [kws-api-guide](../../../skills/kws-api-guide/README.md)

- Claude Code: `python3 - "$PWD/skills/kws-api-guide" "$HOME/.claude/skills/kws-api-guide" <<'PY'`

### [kws-book-writer](../../../skills/kws-book-writer/README.md)

- Claude Code: `python3 - "$PWD/skills/kws-book-writer" "$HOME/.claude/skills/kws-book-writer" <<'PY'`

## Update and uninstall

Run `git pull` in your clone to update all linked skills. To remove one link, run the
inspection command in its row first. Only run the removal command if the entry is a
symlink pointing to the expected clone. Stop if it is a regular file or directory.

| Skill and host | Inspect first | Remove just this link |
| --- | --- | --- |
| how-it-works · Codex | `ls -ld ~/.agents/skills/how-it-works` | `unlink ~/.agents/skills/how-it-works` |
| how-it-works · Claude Code | `ls -ld ~/.claude/skills/how-it-works` | `unlink ~/.claude/skills/how-it-works` |
| kws-api-guide · Claude Code | `ls -ld ~/.claude/skills/kws-api-guide` | `unlink ~/.claude/skills/kws-api-guide` |
| kws-book-writer · Claude Code | `ls -ld ~/.claude/skills/kws-book-writer` | `unlink ~/.claude/skills/kws-book-writer` |

Never delete the parent `skills` folder or a home folder. Never pipe a remote script into a shell, and never replace an install you have not inspected.
