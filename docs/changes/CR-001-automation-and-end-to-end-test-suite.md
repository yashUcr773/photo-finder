# CR-001: Automation and end-to-end test suite

| | |
|---|---|
| Status | Delivered |
| Branch | cr/001-automation-and-end-to-end-test-suite |
| Date | 2026-12-26 |
| Spec | `.factory/runs/CR-001-automation-and-end-to-end-test-suite/spec.md` |
| Review | `.factory/runs/CR-001-automation-and-end-to-end-test-suite/review.md` |

## Change request

After running photos-finder the user sent seven pieces of feedback: group similar photos in the HTML, show one entry per video, delete from the HTML, bookmarks and pagination, better face detection, feature ideas, and automated plus end-to-end tests. This CR covers only the last one (item 7), done first so that the later viewer, delete and detection CRs have a safety net. Before it, the project had 3 test files and 15.54% coverage.

## What was built

- **An offline, deterministic test suite.** 30 test files plus shared helpers, 224 tests (223 pass, 1 opt-in real-model test is skipped by default). Coverage on `photos_finder` is 94.72%. It covers config, scan and resume, the database, the processor, the face engine helpers, reports, the web UI and every CLI command. No network, no InsightFace models and no real photos are involved.
- **A fake face engine.** `FakeFaceEngine` reads "faces" from solid colour patches in generated images and MJPG `.avi` videos. The colour decides the embedding: "me" matches the reference, "other" does not.
- **Browser tests.** Playwright (Chromium) drives the static `results.html` over `file://` and the live web UI served by uvicorn on a free localhost port in a background thread. A missing Chromium fails with an install hint and is never skipped.
- **An engine seam.** `run_scan` and `prepare_identity` take an optional `engine_factory`. Without it they use a module-level `default_engine_factory`, looked up at call time, so one patch swaps the engine for the whole CLI. The type is a `@runtime_checkable` `FaceEngineLike` Protocol (not in the spec, added so the fake engine type-checks).
- **Four bug fixes** found by the code map: BR-001 pruning of rows for deleted files, BR-002 match lifecycle (stale matches after a skip or failure, and thumbnail cleanup), BR-003 reference-folder filtering, BR-004 HTML escaping in the web UI.
- **CI and tooling.** Chromium install step and `--cov-fail-under=75` in CI, `httpx` and `pytest-playwright` in the dev extra, `realmodel`/`browser`/`e2e` markers, updated `uv.lock` and `.factory/conventions.md`.

### Where the build differs from the spec

1. **AC-6 is narrower.** A path that is missing at stat time (it vanished after the directory walk, or it is a broken symlink) is logged, counted in a new `vanished` counter, and given no media row and no `errors` row. It is not recorded as `failed`. Any row it already had is pruned in the same scan. Other `OSError`s (for example `PermissionError`) are still recorded as `failed` and never pruned. The user decided this at checkpoint 3 (round 2 escalation). The spec text was not amended; this document and BR-001/BR-002 record it.
2. **Two public prune methods.** The spec asked for one. `Database.prune_missing(roots) -> (count, thumbnails)` is used by `run_scan`. `prune_missing_media(roots)` is a one-line alias kept because the locked helper `tests/helpers/db_seed.py` calls it.
3. **Thumbnail cleanup is opt-in per `Database`.** `Database(path, thumbnails_dir=...)`. With `None`, thumbnails are never deleted. Only `run_scan` passes it.
4. **Thumbnail references are compared by resolved location**, not by the stored string, with an indexed exact-path check first (ADR-002).
5. **New index** `idx_matches_thumbnail` on `matches(thumbnail_path)`. The spec said "no schema migration"; the index is created with `CREATE INDEX IF NOT EXISTS` on open, so no migration step is needed.
6. **`scan` and `resume` output gains two counters**, `pruned` and `vanished`.
7. **Six extra test files** were added outside the original lock at checkpoint 3 and later passes.

## Why this approach

Option A (in-process e2e with an injected fake engine) was chosen over a subprocess run with an env-selected fake (B) and a monkeypatch-only approach (C): see ADR-001. The other decisions with lasting consequences are in ADR-002 (thumbnail cleanup by resolved location), ADR-003 (prune by scan root with no mounted-volume guard, vanished paths) and ADR-004 (Chromium browser tests that fail rather than skip, live server in a thread).

## Where it lives in the code

| Concern | Location (file → symbol) |
|---------|--------------------------|
| Engine seam default | `photos_finder/scanner/scan.py` → `default_engine_factory` |
| Engine seam on identity setup | `photos_finder/scanner/scan.py` → `prepare_identity(..., engine_factory=)` |
| Engine seam on scan | `photos_finder/scanner/scan.py` → `run_scan(..., engine_factory=)` |
| Engine type accepted by the seam and the processor | `photos_finder/vision/face_engine.py` → `FaceEngineLike` |
| BR-001 prune at end of scan | `photos_finder/scanner/scan.py` → `run_scan` (`counters["pruned"]`); `photos_finder/database/db.py` → `Database.prune_missing`, `_exists` |
| Prune alias used by a locked helper | `photos_finder/database/db.py` → `Database.prune_missing_media` |
| Vanished paths and broken symlinks | `photos_finder/scanner/scan.py` → `run_scan` (`except (FileNotFoundError, NotADirectoryError)`, `counters["vanished"]`) |
| Other stat errors recorded as failed | `photos_finder/scanner/scan.py` → `_record_stat_failure` |
| BR-002 clear matches on skip | `photos_finder/scanner/scan.py` → `run_scan` (too-small branch calls `replace_matches(media_id, [])`) |
| BR-002 search only processed or matched media | `photos_finder/database/db.py` → `Database.search_matches` |
| BR-002 thumbnail cleanup | `photos_finder/database/db.py` → `Database.replace_matches`, `_delete_unreferenced_thumbnails`, `_thumbnail_referenced_exactly`, `_referenced_targets`; `Database.__init__(thumbnails_dir=)` |
| Index for the exact thumbnail check | `photos_finder/database/schema.py` → `idx_matches_thumbnail` |
| BR-003 reference filtering and error | `photos_finder/vision/face_engine.py` → `FaceEngine.build_identity_embedding` (`reference_extensions`); `photos_finder/scanner/scan.py` → `prepare_identity` |
| BR-004 HTML escaping | `photos_finder/web/app.py` → `create_app` (the `/` handler, `html.escape`) |
| Processor accepts the engine Protocol | `photos_finder/scanner/processor.py` → `MediaProcessor` |
| Dev dependencies and markers | `pyproject.toml` → `[project.optional-dependencies] dev`, `[tool.pytest.ini_options] markers` |
| CI | `.github/workflows/ci.yml` (Chromium install, pytest with `--cov-fail-under=75`) |
| Test conventions | `.factory/conventions.md` → "Tests" section |
| Shared fixtures and offline guards | `tests/conftest.py` → `make_config_for`, `app_config`, `make_scan_env`, `scanned_env`, `fake_engine_default`, `fake_face_analysis`, `cli_env`, autouse `_offline_isolation` |
| Fake engine | `tests/helpers/fake_engine.py` → `FakeFaceEngine` |
| Synthetic media | `tests/helpers/media.py` → `write_image`, `write_video`, `write_junk`, `write_tiny`, `write_thumbnail` |
| Scan environment | `tests/helpers/scan_env.py` → `ScanEnv`, `make_config`, `write_reference` |
| CLI runner with logging and cwd restore | `tests/helpers/cli.py` → `cli_state_guard`, `CliEnv` |
| Database seeding and queries | `tests/helpers/db_seed.py` → `seed_media`, `seed_identity`, `query`, `match_rows`, `thumbs_of` |
| Network and model guards | `tests/helpers/guards.py` → `install_socket_guard`, `install_model_guard` |
| Browser helpers | `tests/helpers/browser.py` → `launch_chromium_or_fail`, `chromium_page`, `live_server`, `LiveServer` |
| HTML parsing in tests | `tests/helpers/html_tools.py` → `parse_page`, `counter_value` |

## Business rules introduced or changed

| ID | Rule |
|----|------|
| BR-001 | At the end of every scan, media rows under a configured scan root whose file no longer exists (including a dangling symlink) are deleted with their matches, reported as `pruned`. Rows outside every scan root are kept. No mounted-volume guard. |
| BR-002 | Matches exist only for `processed` or `matched` media. Skipped or failed rows lose their matches. Thumbnails no longer referenced are deleted, only inside `thumbnails_dir`. |
| BR-003 | Reference images are the non-hidden files with an image or RAW extension. If none remain, setup raises `No reference images found in <dir>` and the CLI exits 1. |
| BR-004 | Every filesystem or database value interpolated into web UI HTML is HTML-escaped. |

## Tests

| Test file | What it proves |
|-----------|----------------|
| `tests/test_scan_engine_seam.py` | `engine_factory` is used and no real engine is built; the default factory is resolved at call time and one patch swaps the engine for `scan`, `resume` and `reindex` (AC-1, AC-2). |
| `tests/test_engine_protocol.py` | The fake engine satisfies `FaceEngineLike`. |
| `tests/test_scan_pruning.py` | Deleted files are pruned with their matches; rows outside the scan roots are kept; counters and CLI output (AC-3, AC-4). |
| `tests/test_prune_exists_check.py` | The existence check, including dangling symlinks being pruned. |
| `tests/test_scan_vanished.py` | Vanished paths and broken symlinks are counted, get no row, and are logged. |
| `tests/test_scan_stat_permission.py` | A `PermissionError` at stat time is recorded as `failed` and does not abort the scan. |
| `tests/test_scan_match_lifecycle.py` | Skipped and failed files lose matches and thumbnails; reprocessed files keep their new thumbnails (AC-5 to AC-7). |
| `tests/test_database_lifecycle.py` | Database-level match replacement, pruning and thumbnail deletion limited to `thumbnails_dir`. |
| `tests/test_thumbnail_path_spelling.py` | The same thumbnail stored under different path spellings is still seen as referenced; the exact check uses the index. |
| `tests/test_thumbnail_prune_scans.py` | Pruning scans the thumbnail table at most once per call (regression for the quadratic cost). |
| `tests/test_reference_filtering.py` | Junk, hidden files, folders and uppercase extensions in `reference/`; the error message and CLI exit code 1 (AC-8, AC-9). |
| `tests/test_web_app.py` | `GET /` and `/thumbnails/<name>` through `TestClient`; hostile file names are escaped (AC-10, AC-13). |
| `tests/test_cli.py` | `web` calls `uvicorn.run` with the configured host and port; `clean` removes the output dir only for `DELETE` (AC-13, AC-14). |
| `tests/test_reports.py` | Markdown and HTML reports list exactly the matched paths. |
| `tests/test_scan_incremental.py` | No reprocessing without changes, one file on an mtime change, all with `--full-scan`; checkpoints (AC-12). |
| `tests/test_database.py` | Identity round trip and `Database` methods (schema, stats, search, duplicates, verify). |
| `tests/test_face_engine.py` | Face engine helpers with the InsightFace boundary faked. |
| `tests/test_processor.py` | Image and video processing, thumbnails, matches. |
| `tests/test_files.py` | File utils and hashing. |
| `tests/test_helpers.py` | The test helpers themselves (fixture sizes above 256 bytes, generators). |
| `tests/test_isolation.py` | Logging handlers and cwd are restored after CLI calls; results do not depend on order (AC-21). |
| `tests/test_test_policy.py` | No non-local network, no real model, no repo files; `realmodel` is opt-in (AC-18). |
| `tests/test_realmodel_smoke.py` | Opt-in (`PF_REAL_MODEL=1`): a real `FaceEngine` finds 0 faces in a blank image. Skipped by default. |
| `tests/test_browser_guard.py` | A missing Chromium fails with an install hint and is never skipped (AC-17). |
| `tests/test_project_config.py` | `ci.yml` steps and order, dev dependencies, markers (AC-20). |
| `tests/test_classifier.py`, `tests/test_config.py` | Existing classifier and config tests. |
| `tests/e2e/test_pipeline.py` | `init-config`, `scan`, `report`, `stats`, `verify`, `find`, `duplicates`, `reclassify-noise` and `resume` through `CliRunner` against generated media (AC-11). |
| `tests/e2e/test_report_browser.py` | The static `results.html` in Chromium: cards, search, type filter, thumbnails load (AC-15). |
| `tests/e2e/test_web_browser.py` | The live web UI in Chromium: cards, search, type filter, thumbnails, hostile names (AC-16). |

## Side effects and compatibility

- **Pruning deletes data by design (BR-001).** Scanning while an external drive under `scan_paths` is unplugged deletes that drive's rows and match thumbnails; a rescan restores them. The first scan after upgrading also prunes rows whose files are already gone. Measured pruning cost: 0.64 s with 5,000 rows pruned out of 10,000, and 2.27 s with 10,000 pruned out of 20,000 (before the fix: 22.7 s and 85.2 s).
- **Visible behaviour changes:** matches for skipped or failed files disappear from `find`, reports and the web UI; match thumbnails are deleted once unreferenced; `scan`/`resume` output gains `pruned` and `vanished` (matters to scripts that parse it); stray files in `reference/` no longer break setup; a missing reference folder gives the same error as an empty one.
- **No schema migration.** Existing databases open unchanged; the new index is created on open.
- **Running `pytest` now needs Chromium** (about 150 MB, `uv run python -m playwright install chromium`). CI takes about 1-2 minutes longer. Dev extra gains `httpx` and `pytest-playwright` (plus transitive `playwright`, `greenlet`, `httpcore`, `python-slugify`, `text-unidecode`); runtime dependencies are unchanged.
- **Coverage floor.** CI enforces 75% total; `.factory/config.json` still says `min_total: 80`. Coverage today is 94.72%.
- **Not verified:** the GitHub Actions workflow on macos-14 has not run, and the opt-in real-model smoke test was not run.
- **Known and left open:** `duplicate_groups` has no status filter (predates this CR); pruning re-stats every row; counters do not always sum (`seen == processed + skipped + failed + vanished` only when no file fails processing).

## Follow-ups

Open review items, all minor (numbers refer to `review.md`, Unresolved):
- 1: store `thumbnail_path` in one canonical form, then make the exact check authoritative and drop the filename scan. `replace_matches` is still linear in table size when a thumbnail is dropped; matters after CR-4 forces a full rescan.
- 2: catch `RuntimeError` (symlink loop) at the three `resolve()` sites in `db.py`.
- 3: fix the "Could not delete thumbnail" log message for failed resolves.
- 4: skip the redundant `replace_matches` for tiny files already `skipped`.
- 7: drop `prune_missing_media` once `tests/helpers/db_seed.py` is next unlocked.
- 8, 9, 10 (CR-3): errors table growth for persistent `PermissionError`; orphan thumbnails when a video fails partway; cheaper pruning.
- 11: simplify the Protocol test and add `tests/` to mypy.
- 12 (CR-2): filter `duplicate_groups` by status.
- 13: reconcile `coverage.min_total` (80) with the CI floor (75).

Later CRs: CR-2 web viewer (grouping, one entry per video, pagination, bookmarks), CR-3 delete from the viewer, CR-4 face detection.
