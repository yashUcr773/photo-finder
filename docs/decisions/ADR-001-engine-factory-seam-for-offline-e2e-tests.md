# ADR-001: Inject the face engine through an `engine_factory` seam

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-001

## Context

`run_scan` and `prepare_identity` built `FaceEngine` (InsightFace) directly. Tests that run the whole pipeline needed to replace it with a deterministic fake, without downloading models and without putting test-only switches in shipped code. `MediaProcessor` already took an injected engine.

## Decision

Option A: in-process end-to-end tests with an injected fake engine.
- `run_scan` and `prepare_identity` take an optional keyword `engine_factory: Callable[[AppConfig], FaceEngineLike]`.
- Without it they call the module-level `photos_finder.scanner.scan.default_engine_factory`, looked up at call time, so a single monkeypatch swaps the engine for the whole CLI (`scan`, `resume`, `reindex`).
- The seam is typed against a `@runtime_checkable` `FaceEngineLike` Protocol in `vision/face_engine.py`, which `MediaProcessor` also uses, so the fake engine type-checks.
- Tests run the CLI with `CliRunner`, the web app with `TestClient`, and Chromium against a uvicorn server in a background thread.

## Alternatives considered

- **Option B, subprocess e2e with an env var such as `PHOTOS_FINDER_FAKE_ENGINE=1`.** Closest to real use, but it puts a test-only switch in shipped code, needs subprocess coverage hooks, is slower, and the venv's stale console-script shebangs already break running executables directly.
- **Option C, monkeypatch only, no production seam.** Ruled out by the user.

## Consequences

- The suite is fast, deterministic and measures coverage directly. No test hooks exist in shipped code.
- The default behaviour is unchanged: the default factory returns `FaceEngine(det_size=config.face_detection.det_size)`.
- The console-script entry point is not exercised; one smoke test calls `photos_finder.cli.app:app` the way the script does.
- CR-4 (face detection) can reuse the seam.
- The real InsightFace calls (`FaceEngine.__init__`, `prepare_detector`, `_providers`) are covered only by the opt-in `realmodel` test.
