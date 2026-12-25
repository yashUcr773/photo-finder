# CR-001 codebase map

## Summary
- Goal: an offline, CI-ready (macos-14) automated and e2e test suite for config -> scan/resume -> DB matches -> markdown/HTML report -> web UI -> CLI. The suite must also be easy to extend for the later viewer, delete and face-detection CRs.
- Only 3 unit test files exist (tests/test_classifier.py, tests/test_config.py, tests/test_database.py). There is no conftest, fixture, mock, CLI, web or scanner test. Coverage baseline is 15.54% against an enforced 80% gate (.factory/config.json, `coverage`).
- The main seam gap is that `run_scan` and `prepare_identity` construct `FaceEngine` directly (photos_finder/scanner/scan.py:22, :59). The fake must be patched in, or an injection parameter added.
- Test-only needs: `httpx` in the dev extra (absent from uv.lock) for FastAPI TestClient, synthetic media over 256 bytes, absolute `tmp_path` config paths, `skip_network_mounts=False`, a low checkpoint cadence.
- Several current behaviours look buggy (unescaped HTML in web/app.py, stale matches, no pruning, `.DS_Store` in the reference folder). The requester must decide whether to pin them or record them as known issues.

## Affected areas (file -> symbol, why)
Production code under test (and where small seams may be added):
- photos_finder/cli/app.py:21-226 -> Typer `app`. Commands: `init-config`, `scan` (`--full-scan`), `resume`, `report`, `reindex`, `stats`, `verify`, `clean` (typed DELETE confirm, `shutil.rmtree` at :130-131), `find`, `duplicates`, `reclassify-noise` (inline SQL at :167-194), `benchmark` (:204-210, uses `ignore_paths` where `run_scan` uses `internal_ignore_paths`), `web` (blocking `uvicorn.run`, :218-226). `cfg()` (:24-29) calls `setup_logging`, which clears root handlers (photos_finder/utils/logging.py:10-35). CLI tests must restore logging. `resume` is just `run_scan` incremental (:48, :60).
- photos_finder/config/settings.py -> `AppConfig` (:61-123), `load_config` (:126-131), `write_default_config` (:134-138), `CheckpointConfig` (:40-44, every_files=100, every_seconds=30), `VideoSamplingConfig` (:21-37), `follow_symlinks` default True (:73). All paths are relative by default (:64-68). Output paths are properties (:93-123). Defaults are in constants.py:45-47.
- photos_finder/scanner/scan.py -> `run_scan` (:34-168), `prepare_identity` (:22), `internal_ignore_paths` (:171-178). Flow: `iter_media_files`, too-small skip (:90-104), `db.needs_processing` (:106-110), `MediaProcessor.process`, sha256/phash for matched images (:113), `upsert_media`, `replace_matches`, checkpoint (:161-166, modulo at :162). Identity is never refreshed once stored (:48-54).
- photos_finder/scanner/processor.py -> `MediaProcessor(config, engine, identity_id, identity_embedding)` (:22-32). It uses only `engine.detect`, `face.embedding` and `face.bbox.tolist()` (:49-55). `_process_video` (:91-141) uses `cv2.VideoCapture` and per-step `CAP_PROP_POS_FRAMES` seeking (:111). It falls back to fps 30. Thumbnails are keyed by sha1 of the resolved path (:144-146).
- photos_finder/scanner/classifier.py -> `MIN_REASONABLE_MEDIA_BYTES = 256` (:70), `is_too_small_for_media` (:115), `is_expected_noise_error` (:82-93), `classify_path` (:120-152).
- photos_finder/vision/face_engine.py -> `FaceEngine.__init__` (:35-44; import guard for `FaceAnalysis` at :24-27, patchable module global at :25), `_providers` (:47), `normalize`/`cosine_similarity` (:66-78), `prepare_detector` (:84-90, calls `self.app.prepare`), `build_identity_embedding` (:154-195, `iterdir()` at :167 with no image filter), `load_image_bgr`, `create_thumbnail`, `reference_image_variants`, `reference_image_tiles`, `tile_starts` (:198-285).
- photos_finder/vision/hashing.py:12-31 -> `perceptual_hashes` swallows all exceptions and returns None hashes.
- photos_finder/database/db.py -> `Database` (:28-43, schema on every open, WAL, creates parents), `upsert_identity` (:45-59), `needs_processing` (:69-79, inode/size/mtime with 0.0001 tolerance), `upsert_media` (:81), `replace_matches` (:149, the only DELETE, :151), `add_error` (:177), `checkpoint` (:185), `stats` (:193), `search_matches` (:212), `duplicate_groups` (:246-257), `verify_integrity` (:259), blob helpers (:15-22).
- photos_finder/reports/generator.py -> markdown (:15-90), HTML (:93-183, inline template, `file://` links, JS filter), `relative_to_report` (:186-194), `filter_internal_matches`, `is_internal_path`, `split_failed_media` (:214-233). `search_matches(limit=100000)` at :21 and :99.
- photos_finder/web/app.py:15-58 -> `create_app(config)`. It mounts `/thumbnails` and serves one `/` route as inline HTML from `db.search_matches(limit=100000)` (:24). There are no JSON endpoints. `row['path']` and the thumbnail name are interpolated without `html.escape` (:31-38).
- photos_finder/utils/files.py -> `stat_path`, `sha256_file`, `human_size`, `is_network_mount` (:47-61, runs `df -T`), `iter_media_files` (:80-107, stack-based so order is unsorted, calls `is_network_mount` at :86).
- Config and CI files likely to change: pyproject.toml (add `httpx` to the dev extra, optional pytest markers), uv.lock, .github/workflows/ci.yml (optionally add coverage flags), .factory/conventions.md (add conftest and fixtures conventions), new tests/conftest.py and fixtures.

## Reuse candidates (what, where, how to use)
- `MediaProcessor` already takes an injected engine (processor.py:22-28). A fake exposing `detect(image_bgr) -> list` of objects with `.embedding` (ndarray) and `.bbox` (ndarray) is enough to drive `_process_image` and `_process_video`.
- Fake engine wiring for `run_scan` and `prepare_identity`:
  - Option A (no production change): `monkeypatch.setattr("photos_finder.scanner.scan.FaceEngine", Fake)`.
  - Option B: patch the `FaceAnalysis` global at face_engine.py:25. The fake needs `get(img)`, and `prepare` (face_engine.py:84-90).
  - Option C: add an `engine_factory` parameter to `run_scan`/`prepare_identity` (scan.py:22, :59).
  - Pre-seeding an identity row (`upsert_identity`, db.py:45) does not avoid the `FaceEngine` construction at scan.py:59, so a patch or factory is needed anyway.
  - `build_identity_embedding` needs detections on reference images (face_engine.py:154-195), so the fake must cover that path.
  - Nothing in the repo uses monkeypatch yet.
- Pure helpers testable without models: `normalize`, `cosine_similarity`, `embedding_to_blob`/`embedding_from_blob` (db.py:15-22), `load_image_bgr`, `create_thumbnail`, `reference_image_tiles`, `tile_starts`, classifier functions, `stat_path`, `sha256_file`, `iter_media_files`, report filters.
- DB seeding: use the public `upsert_identity`, `upsert_media`, `replace_matches`, `add_error` and `checkpoint` to build report and web fixtures without scanning. No seed helper exists yet. A `tests/conftest.py` factory could wrap them.
- Config construction: build `AppConfig(...)` in code, as tests/test_config.py:7 and :13 do. Use absolute `tmp_path` paths, `skip_network_mounts=False` and `checkpoint.every_files` lowered. Scan roots must not contain `output_dir` or the reference paths (scan.py:171-178).
- CLI: `typer.testing.CliRunner` against `photos_finder.cli.app:app`. For `web`, monkeypatch `uvicorn.run` and test `create_app` directly through `fastapi.testclient.TestClient`.
- Synthetic media: build with Pillow/numpy at test time. Files must exceed 256 bytes or they are silently `skipped` (classifier.py:70, :115). Video clips via `cv2.VideoWriter` (codec availability on the macos-14 opencv wheel is unverified).
- Nothing found for: existing CSV/e2e helpers, fixture factories, conftest, CLI/web/scanner tests, fake engines.

## Conventions to follow
- From .factory/conventions.md: plain pytest functions, `-> None`, `tmp_path`, inputs built inline, no `from __future__ import annotations` in tests, new logic in pure functions. Adding conftest and fixtures is new, so update the conventions file.
- Test commands (.factory/config.json): `uv run python -m pytest -q`, lint `uv run ruff check .` (also covers tests/), typecheck `uv run python -m mypy photos_finder` (package only). pytest config in pyproject.toml: `testpaths=["tests"]`, `pythonpath=["."]`.
- Write only under `tmp_path`. `.gitignore` excludes `outputs/` and `reference/`. Never call `load_config` on the cwd `config.yaml`, which is tracked in git and holds a `/Volumes` scan path. Never depend on the local `outputs/` or `reference/` (23 jpgs).
- Make assertions order-independent (iteration order is not sorted, files.py:80-107). For HTML, assert on stable hooks or data (for example `data-path` attributes), not whole markup, since the viewer is rebuilt in later CRs (reports/generator.py:116-123, web/app.py:34-38).

## Existing tests and infrastructure
- tests/test_classifier.py, tests/test_config.py, tests/test_database.py. The database test covers only the identity round trip (tests/test_database.py:6-14). Media, matches, `needs_processing`, `search_matches`, `duplicate_groups` and `stats` are untested.
- Untested modules: scanner/scan.py, scanner/processor.py, vision/face_engine.py, vision/hashing.py, reports/generator.py, web/app.py, cli/app.py, utils/files.py.
- CI (.github/workflows/ci.yml, macos-14): `uv sync --extra dev`, `ruff check .`, `mypy photos_finder`, `pytest`. No coverage flags, although .factory/config.json declares a coverage command (lcov at coverage/lcov.info) and `enforce: true`, `min_total: 80`, `min_changed: 80`, `baseline_total: 15.54`.
- Dev extras: pytest, pytest-cov, ruff, mypy, types-PyYAML. `httpx` is absent from the dev extra, uv.lock and .venv. `insightface` and `onnxruntime` are main dependencies, so they install in CI, but real `FaceAnalysis` use would download models (not verified here).
- No markers, fixtures directory, conftest or mocks.

## Risks and fragile areas
- Model download: constructing the real `FaceEngine` tries to fetch buffalo_l, so the default suite must use a fake engine.
- Size gate: fixtures under 256 bytes take the `skipped` path and silently test the wrong thing (scan.py:90-104).
- Incremental and resume: `needs_processing` keys on (inode, size, mtime) (db.py:69-79). Do not touch files between scans, or use `os.utime` deliberately. Failed and pending rows are reprocessed every scan. Checkpoints only fire every 100 files or 30 s (scan.py:161-166), so resume tests must lower `every_files`. `every_files=0` would crash on the modulo, and validation does not forbid it.
- Network mount check shells out to `df -T` (files.py:47-61, :86). Set `skip_network_mounts=False`. `follow_symlinks` defaults True (settings.py:73).
- Global logging: `cfg()` clears root handlers and opens files under the output dir on every CLI call (cli/app.py:24-29), so CliRunner tests leak handlers unless restored.
- `clean` runs `shutil.rmtree` on the output dir (cli/app.py:130-131). Confine it to `tmp_path`.
- Video: depends on the OpenCV codec on the runner (processor.py:111). A non-video file reports "cannot open" (processor.py:93-96). One card per match means a video with many faces yields many cards (web/app.py:24, relevant to later CR item 2).
- Stale matches: the too-small branch never calls `replace_matches`, and `search_matches` does not filter by status (db.py:212), so old matches survive.
- No pruning: no code deletes media rows for vanished files (only DELETE is db.py:151), so reports and web keep dead links. This matters for the later delete CR.
- `reference/` is read with `iterdir()` and no image filter (face_engine.py:167), so a stray `.DS_Store` raises a PIL error in `reindex` or scan setup.
- `perceptual_hashes` hides failures, so hash/phash may be None with no signal (hashing.py:30). `duplicate_groups` only sees hashes computed for matched media (scan.py:113, db.py:246-257).
- Unescaped HTML in the web viewer (web/app.py:31-38) versus escaped HTML in reports/generator.py:116-124. A test with `<` or `"` in a filename would expose it.
- `reclassify-noise` has SQL inlined in the CLI (cli/app.py:167-194), so it can only be tested through the CLI unless extracted.
- Coverage gate: an enforced 80% against a 15.54% baseline. It will fail the factory gate until face_engine, web and CLI are covered.

## Open questions for the requester
Resolved by the code and removed: whether FaceEngine can be constructed without InsightFace (it needs models and would try to download them); whether `reference/` and the real `config.yaml` are safe to use in tests (they are not); how to avoid the `df` call (set `skip_network_mounts=False`).

1. Should the default suite use a fake engine only, with an optional real-InsightFace smoke test behind a pytest marker that is skipped in CI, or is a real-model run required in CI?
2. Are all fixtures to be synthetic (generated shapes or colors with a fake detector), or may small real or licensed face photos be committed under tests/? (This repo handles personal photos.)
3. May `httpx` be added to the dev extra (and uv.lock) for FastAPI's TestClient?
4. Should the 80% coverage gate (`min_total`, baseline 15.54) be enforced and wired into CI in this CR, or only reported, or temporarily lowered?
5. Is generating a tiny mp4 with `cv2.VideoWriter` at test time acceptable on macos-14, or should a checked-in video fixture be used?
6. Should current questionable behaviours be pinned by tests (stale matches kept when a file becomes too small, deleted files never pruned, unescaped paths in web/app.py HTML), or recorded as known bugs and left for later CRs?
7. Should web e2e tests assert on the current inline HTML in web/app.py, or only on stable data attributes and status codes given the viewer will be rebuilt?
8. Is a `.DS_Store` or other non-image file in the reference folder a supported input to be filtered, or should it fail loudly?
9. Are small production seams allowed in this CR (an `engine_factory` argument on `run_scan`/`prepare_identity`, extracting `reclassify-noise` SQL out of the CLI), or must production code stay untouched and tests rely on monkeypatching only?
