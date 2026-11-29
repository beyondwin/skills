# Ignore pins with unsatisfiable markers in `uv pip compile --universal`

- URL: https://github.com/astral-sh/uv/pull/23394
- Author: konstin
- Merged: 2026-11-24T16:45:37Z
- Merge commit: a46b3db9c9a9c87081793a22a399a2f2ae76d3ce
- Files: crates/uv-resolver/src/preferences.rs (+5/-0), crates/uv/tests/pip_compile/pip_compile.rs (+35/-0)

## Description

We reuse pins from the existing output file to allow yanked versions. A pin whose marker can never match should not opt us into a yanked version.
