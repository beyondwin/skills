# relay

A small job relay: HTTP requests pass a token-bucket rate limiter, then go to a worker queue
with retries. `python3 -m unittest` runs the tests.

Assets for the landing page live in `assets/`; brand notes are in `docs/brand.md`.
