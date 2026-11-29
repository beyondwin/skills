# Retry backoff implementation plan

Spec: docs/specs/2026-10-01-retry-backoff-design.md

## Task 1: due times
- Files: src/queue.py, tests/test_queue.py
- Store `(job, tries, due_at)`; `run_once` skips jobs whose `due_at` is in the future.
- Verify: `npm test`

## Task 2: parked errors
- Files: src/queue.py
- Keep `(job, error)` in `parked`.
- Verify: `python3 -m unittest`
