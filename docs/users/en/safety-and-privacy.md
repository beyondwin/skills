# Safety and privacy

[한국어](../ko/safety-and-privacy.md) · [Installation](installation.md) · [Verification](verification.md)

This project has no telemetry: it sends no usage data anywhere. Required CI and `python3 scripts/verify.py` use no credentials, call no model, and upload nothing. The optional installer `npx skills add beyondwin/skills --skill korean-writing-editor` is third-party and follows its own policy.

Product guides: [`korean-writing-editor`](../../../skills/korean-writing-editor/README.md), [`how-it-works`](../../../skills/how-it-works/README.md), [`kws-api-guide`](../../../skills/kws-api-guide/README.md), [`kws-book-writer`](../../../skills/kws-book-writer/README.md).

## Korean source text

`korean-writing-editor` does not save your text as fixtures, logs, or a voice profile, and does not send it to unofficial spelling services. It looks up facts only when you ask. Public fixtures are synthetic and free to share. Do not commit personal conversations or private manuscripts.

## Explanation topics

`how-it-works` does not save your topics as fixtures or logs, on Codex or Claude Code. Citations are URLs you can see from the current turn, not a private corpus. Medical, legal, or financial slices explain how something works; they are not advice.

## API guide pages

`kws-api-guide` reads server source in your repository. The skill files carry no company or product data. A page it writes may contain your private API facts. With the Artifact tool, the skill publishes a private Claude artifact. Without it, the page stays in a local HTML file. Review either version before sharing it.

## Book manuscripts

`kws-book-writer` writes the brief, research ledger, chapters, checks, and manuscript into a workspace folder you choose. The skill files carry no manuscript text, and the skill calls no provider besides the host's own model. Keep the workspace private; never commit a manuscript to this repository.

## High-stakes requests

For high-stakes legal, medical, or financial Korean text, the default is a mechanical `correct` or `diagnose`. `how-it-works` slices in those domains explain mechanism only.

## hash, provenance, consent, and rights

A hash shows whether bytes match. Provenance is a claimed origin. Consent is permission from a person. Rights say whether you may reuse the work. These are different things, and none of them alone proves ownership, consent, truth, or commercial permission.

| Evidence | What it shows | What it does not prove |
| --- | --- | --- |
| Repository code and Apache-2.0 | License for this skill code | Ownership of outputs or rights in supplied source material |
| Output hash (SHA-256) | Byte identity | Origin, consent, or commercial permission |
| Source URL | Where a document was read | Reuse rights |
| Server commit | Code revision used for an API guide | Live deployment settings or API behavior |

See the [Korean Writing Editor sources](../../../skills/korean-writing-editor/references/sources.md)
and [How It Works citation rules](../../../skills/how-it-works/references/sources.md).
For API Guide, check the commits in the chat report. For KWS Book Writer, check
`research/ledger.md` in your manuscript workspace.

Report vulnerabilities privately through [SECURITY.md](../../../SECURITY.md).
