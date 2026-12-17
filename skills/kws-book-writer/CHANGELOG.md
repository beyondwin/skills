# Changelog

All notable changes to this product are documented in this file.

## Unreleased

- Fix a conflict in the fact pass: it told the skill to replace an unresolved claim with a
  marker, which `book_check.py check` rejects, or to ask the user, which the run rules
  forbid. Now the passage is rewritten without the claim, and the final report lists it.
- The gate reference no longer carries evaluation numbers or a path that exists only in the
  source repository. The gate brief itself is unchanged. No live model run was made.

## 1.0.0 - 2026-12-18

- Breaking: `book_check.py check` fails unless `manuscript.md` is exactly what `assemble`
  would write now. It used to look for each chapter's text inside the manuscript, so a
  chapter cut at its end, a changed order or title, a dropped chapter, or changed front or
  back matter still passed `check --final`. Fix: run `assemble` again. If the manuscript
  changes, it needs the gate again. A `book.json` that holds `null` is now rejected too;
  it used to skip every comparison.
- First version: explicit `/kws-book-writer` invocation in Claude Code drafts a Korean
  technical or nonfiction book in a workspace folder: brief, research ledger, a plan the
  user approves, first-chapter calibration, then the remaining chapters in order, each
  written by a fresh subagent, with a fact pass per batch.
- `scripts/book_check.py` assembles `manuscript.md` and checks it. Hard failures: leftover
  markers, a manuscript SHA-256 that does not match `checks/acceptance.json`, and invalid
  `book.json` metadata. Other findings are reported, not failed.
- A fresh-subagent acceptance gate returns ACCEPT or BLOCK, allows one fix round, and then
  records the user's decision.
  The gate is a plain review instruction with the workspace files as input.
- `book_check.py` keeps inline code in table-of-contents headings, and reports bold that
  will not render before a Korean particle (`**용어(term)**은`). Term-table variants match
  only at the start of a word.
- Output is Markdown; EPUB build is not included. The runtime script needs only the Python
  standard library.
