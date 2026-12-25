# ADR-004: Browser tests use Chromium, fail instead of skipping, and use a live uvicorn thread

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-001

## Context

The report and web UI are HTML plus JavaScript filtering, which unit tests and `TestClient` cannot exercise. The viewer will be rewritten in CR-2 and CR-3, so browser behaviour needs a safety net. The suite also has to run offline and in CI on macos-14.

## Decision

- Use Playwright (`pytest-playwright`) with Chromium. Both `httpx` (for `TestClient`) and `pytest-playwright` go in the dev extra. CI installs Chromium with `python -m playwright install chromium`.
- Browser tests drive the static `results.html` over `file://` and the live web UI under uvicorn on a free localhost port in a background thread, with explicit waits instead of sleeps (`tests/helpers/browser.py`).
- If Chromium is missing, browser tests fail with the message `uv run python -m playwright install chromium`. They are never skipped (`launch_chromium_or_fail`).
- Markers `realmodel`, `browser` and `e2e` are registered in `pyproject.toml`. Real-model tests run only with `PF_REAL_MODEL=1`.
- Autouse guards allow only localhost network, block real InsightFace construction, and run each test with cwd in its own `tmp_path`.

## Alternatives considered

- **Skip browser tests when Chromium is absent.** Silent loss of coverage on a developer machine or in CI.
- **A subprocess uvicorn server.** Closer to production but slower and harder to cover and tear down.
- **Selenium or a different browser.** Playwright manages its own browser binary and has built-in waiting.

## Consequences

- Running `pytest` needs Chromium (about 150 MB). CI takes about 1-2 minutes longer.
- Starlette's `TestClient` emits a deprecation warning about `httpx`.
- The CI workflow has not run on macos-14 yet.
- The same helpers will serve CR-2 and CR-3 browser tests.
