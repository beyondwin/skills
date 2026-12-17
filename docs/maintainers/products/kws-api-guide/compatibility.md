# kws-api-guide compatibility

The supported host is `claude-code` from the product registry, for local or
repository-based use. Live evidence for the current payload is `not_measured`.

- Codex: not supported. Local HTML output uses the same Claude Code workflow.
- Grok, Cursor: not supported.
- Claude.ai, Cowork, Skills API upload, marketplace publishing, and cloud sync are not
  supported.

Terms: `not_measured` means not checked yet.

## Supported OS

The supported OS is macOS only. Windows and Linux are unsupported. A CI pass on Ubuntu is
not Linux support and is not macOS support evidence.

## Discovery path

```text
skills/kws-api-guide/              repository source
└─ ~/.claude/skills/kws-api-guide ─→ Claude Code
```

The one-off Python block in the product README makes the link. It never replaces a
different link, a dangling link, a file, a directory, or a target that appears after the
check.

## Runtime needs

- The Artifact tool for publishing and updating a page. Without it, the skill saves
  an unpublished HTML file and reports its absolute path.
- Read access to the server source and, for the to-do section, the consumer source.
- Git, to record commits and compute the diff against the base.
