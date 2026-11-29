# Retry backoff for JobQueue

Status: approved 2026-10-01

## Problem
Failed jobs are retried immediately, so a flapping downstream gets hammered.

## Requirements
- A failed job waits `base_delay * 2**tries` seconds before its next attempt, capped at `max_delay`.
- `JobQueue.run_once()` must not block; a job that is not due yet stays queued.
- Parked jobs keep the last error message.
- Existing callers of `JobQueue(handler, max_retries)` keep working.
