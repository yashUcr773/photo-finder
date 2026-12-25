# CR-001: Automation and end-to-end test suite

- **Status:** approved
- **Mode:** full
- **Source:** chat
- **Branch:** cr/001-automation-and-end-to-end-test-suite

## 1. Request (verbatim)

> i ran this on and here are my feedbacks.
> 1. the html generated should group or show similar or same photos together.
> 2. in case of videos, if there are multiple instances of the face, then show only one instance or first instance.
> 3. it should provide an option to delete the file from the html itself.
> 4. it should let me bookmark and should have pagination
> 5. can we improve the face detection logic?
> 6. suggest feature improvements.
> 7. add automation tests and e2e tests.

Agreed split: this CR covers item 7 only, done first so existing flows are covered before CR-2 (web viewer: grouping, one entry per video, pagination, bookmarks), CR-3 (delete from viewer) and CR-4 (face detection) change them. Item 6 is answered in chat.

## 2. Problem and goal

Only 3 unit test files exist (classifier, config, database identity round trip). Total coverage is 15.54%. Nothing tests the scanner, processor, face engine helpers, reports, web UI or CLI, and nothing runs the pipeline end to end. The three feature CRs that follow will rewrite the viewer and the detection logic, and without a safety net regressions would go unnoticed.

Goal: an offline, deterministic suite that runs locally and in CI on macos-14. It drives the real pipeline (config → scan/resume → database → markdown/HTML report → web UI → CLI) with a fake face engine and generated media, adds browser tests with Playwright, and enforces ≥75% total coverage in CI. While building it, fix four bugs the map found: unescaped HTML in the web UI, non-image files in `reference/` crashing setup, stale matches surviving a skip, and rows for deleted files never leaving the database.

## 3. Scope

**In scope**
- An optional `engine_factory` seam for `run_scan` and `prepare_identity`, with one module-level default the CLI goes through.
- Shared test infrastructure in `tests/conftest.py` and `tests/helpers/` (or similar):
  - a `tmp_path` AppConfig factory;
  - a deterministic `FakeFaceEngine`;
  - synthetic image and video generators;
  - a database seeding helper;
  - root-logging restore around CLI calls.
- Unit tests for every module under `photos_finder/` that is reachable without real models.
- Pipeline end-to-end tests through `typer.testing.CliRunner`: `init-config`, `scan`, `--full-scan`, `resume`, `report`, `reindex`, `stats`, `verify`, `find`, `duplicates`, `reclassify-noise`, `clean`, and `web` with `uvicorn.run` patched.
- HTTP tests of the web app through FastAPI `TestClient`.
- Browser end-to-end tests with Playwright (Chromium) against the static `results.html` and the live web UI.
- An optional real-model smoke test behind the `realmodel` marker.
- Bug fixes: BR-001 pruning, BR-002 match lifecycle, BR-003 reference filtering, BR-004 HTML escaping.
- Dev dependencies `httpx` and `pytest-playwright`, plus pytest markers.
- CI: install Chromium and run the suite with coverage, failing below 75%.
- Update `.factory/conventions.md` with the fixture and marker conventions.

**Non-goals** (explicitly out)
- Any viewer redesign: grouping, per-video dedupe, pagination, bookmarks (CR-2).
- A delete button (CR-3).
- Changing face detection or matching logic (CR-4).
- Committing real face photos or any personal media to the repo.
- Running real InsightFace models in CI.
- Making the `web` command or report HTML pass an accessibility audit.
- Extracting `reclassify-noise` SQL out of the CLI. It is tested through the CLI.
- Changing `clean`, `verify` or `benchmark` behaviour.

## 4. Business rules

| ID | Rule | Source (who decided) |
|----|------|----------------------|
| BR-001 | At the end of every scan (`scan`, `scan --full-scan`, `resume`), each `media` row whose path lies under one of the configured `scan_paths` and whose file no longer exists is deleted, along with its matches. Thumbnails left unreferenced are removed per BR-002. Rows whose path is outside every current scan root are left untouched. There is no mounted-volume guard: a file on an unplugged drive counts as gone and is rescanned when the drive returns. The scan counters report the number of deleted rows as `pruned`. | User (grilling: "Delete rows on next scan"). The scan-root limit was added by Claude so that editing `scan_paths` does not wipe other rows; confirm at checkpoint 1. |
| BR-002 | Matches exist only for media that was successfully processed, i.e. whose current `scan_status` is `processed` or `matched` (the scan stores `matched` for files with matches; clarified at checkpoint 2). When a row is recorded as `skipped` (too small) or `failed` (stat or processing error), its matches are removed. `search_matches`, and therefore the report and web UI, return matches only for `processed` or `matched` media. When a media row's matches are replaced or removed, thumbnail files that are no longer referenced by any match are deleted. Only files inside `config.thumbnails_dir` are ever deleted. | User (grilling: "Clear on skip or fail") |
| BR-003 | Reference images are the non-hidden files in `reference_path` whose lower-cased extension is in the configured image extensions (including RAW). Everything else, such as `.DS_Store`, `Thumbs.db`, text files or folders, is ignored without error. If no reference image remains, identity setup raises `ValueError("No reference images found in <dir>")`. The CLI prints it in red and exits with code 1. | User (grilling: fix all four bugs) |
| BR-004 | Every value interpolated into web UI HTML that comes from the filesystem or database (path, file name, media type, thumbnail name) is HTML-escaped, in text and in attribute positions, as `reports/generator.py` already does. | User (grilling: fix all four bugs) |

## 5. Acceptance criteria

**Seams**
- **AC-1:** Given an `engine_factory` callable that takes the `AppConfig` and returns an engine, when `run_scan(config, engine_factory=f)` or `prepare_identity(config, db, engine_factory=f)` runs, then the result comes from `f`. No `FaceEngine` and no InsightFace `FaceAnalysis` is constructed.
- **AC-2:** Given no `engine_factory`, when `run_scan`/`prepare_identity` run, then they build the engine through one module-level default factory in `photos_finder/scanner/scan.py`, resolved at call time. That default is `FaceEngine(det_size=config.face_detection.det_size)`. The `scan`, `resume` and `reindex` CLI commands go through it, so one monkeypatch of the default swaps the engine for the whole CLI.

**Bug fixes**
- **AC-3** (BR-001): Given a completed scan that matched files A and B under a scan root, when B is deleted from disk and any scan runs again (`scan`, `--full-scan` or `resume`), then B's media row and matches are gone and A's are intact. The returned counters include `pruned == 1`, and `scan` prints it.
- **AC-4** (BR-001): Given a database row for a file outside every current scan root, whether the file exists or not, when a scan runs, then that row is not deleted.
- **AC-5** (BR-002): Given a file with matches, when it is truncated below 256 bytes and rescanned, then its row is `skipped`, it has no matches, its old thumbnail files are deleted, and it appears in neither `search_matches` nor the report.
- **AC-6** (BR-002): Given a file with matches, when a rescan fails to process it (corrupt content, or `stat` raises), then its row is `failed` with no matches, its old thumbnails are deleted, and the error is recorded.
- **AC-7** (BR-002): Given a file is reprocessed and matches again, when its matches are replaced, then the newly written thumbnails still exist. Only thumbnails no longer referenced are removed, and nothing outside `thumbnails_dir` is touched.
- **AC-8** (BR-003): Given a reference folder with valid face images plus `.DS_Store`, a hidden `.foo.jpg`, a `notes.txt` and a sub-folder, when identity setup runs, then it succeeds using only the valid images.
- **AC-9** (BR-003): Given a reference folder with only non-image or hidden files, when `scan` or `reindex` runs through the CLI, then the CLI prints `No reference images found in <dir>` and exits with code 1.
- **AC-10** (BR-004): Given a matched file whose name contains `<script>alert(1)</script>`, `"`, `'` and `&`, when the web UI `/` page is fetched, then those characters appear escaped in text and attributes. No raw `<script>` tag from the file name is present, and the escaped path still round-trips in the `data-path` attribute.

**Suite: pipeline and HTTP**
- **AC-11:** Given generated media under a `tmp_path` scan root, when the pipeline end-to-end test runs `init-config` → `scan` → `report` through `CliRunner`, every command exits 0 and these hold:
  - images and a video showing "my face" each have ≥1 match;
  - images showing another face, or none, have none;
  - the markdown and HTML reports exist and list exactly the matched paths;
  - `stats`, `verify`, `find`, `duplicates` and `reclassify-noise` produce output consistent with the database.
- **AC-12:** Given a completed scan, when `resume` or `scan` runs with no file changes, then 0 files are reprocessed. When one file's mtime changes, exactly that file is reprocessed. When `scan --full-scan` runs, every file is reprocessed. A checkpoint row is written; tests set `checkpoint.every_files` low.
- **AC-13:** Given a scanned database, when `create_app(config)` is exercised through `TestClient`, then `GET /` returns 200 with one card per match and `GET /thumbnails/<name>` returns the image bytes. `photos-finder web` calls `uvicorn.run` with the configured host and port; it is patched in tests.
- **AC-14:** Given `clean` with `--confirm DELETE` versus any other input, when it runs inside `tmp_path`, then the output dir is removed only for `DELETE`. Nothing outside `tmp_path` is touched.

**Suite: browser**
- **AC-15:** Given a generated `results.html` with image and video matches, when it is opened in Chromium via `file://`, then every match card is visible. Typing part of a path hides non-matching cards. Choosing "Videos" shows only video cards. Thumbnails load (`naturalWidth > 0`).
- **AC-16:** Given the web app served by a real uvicorn server on a free localhost port in a background thread, when the page is opened in Chromium, then the cards render, the search box and type filter hide and show cards correctly, and thumbnails load.
- **AC-17:** Given Chromium is not installed, when the suite runs, then browser tests fail with an error explaining how to install it (`uv run python -m playwright install chromium`). They are never skipped.

**Suite: policy and CI**
- **AC-18:** Given the default test run (`uv run python -m pytest -q`), then:
  - no test opens a network connection other than to localhost;
  - no InsightFace model is constructed or downloaded;
  - no test reads the repo's `config.yaml`, `outputs/` or `reference/`.
  - Tests marked `realmodel` are skipped unless `PF_REAL_MODEL=1`. The real-model smoke test builds a real `FaceEngine` and asserts that a blank generated image has 0 faces; no face photos are involved.
- **AC-19:** Given the full suite, when it runs with coverage on `photos_finder`, then total coverage is ≥75%, and CI enforces it with `--cov-fail-under=75`. The test design must include enough unit tests to reach this, covering:
  - face_engine helpers with the InsightFace boundary faked;
  - hashing, file utils, database methods, processor (image and video), report generator, web app and CLI.
- **AC-20:** Given the updated `.github/workflows/ci.yml`, then it runs on macos-14 and executes, in order: `uv sync --extra dev`, `ruff check .`, `mypy photos_finder`, `python -m playwright install chromium`, and pytest with coverage and `--cov-fail-under=75`. `pyproject.toml` declares `httpx` and `pytest-playwright` in the dev extra and registers the `realmodel`, `browser` and `e2e` markers. `uv.lock` is updated.
- **AC-21:** Given the suite runs twice in a row, or in any order (no shared state between tests), then results are identical. Root logging handlers and the working directory are restored after every CLI test.

## 6. Edge cases and error handling

| Case | Expected behaviour | AC |
|------|--------------------|----|
| Scan root itself missing (drive unplugged) | All rows under it are pruned (no guard, per user). Scan completes. | AC-3 |
| Same path under two overlapping scan roots | Pruned once. No error. | AC-3 |
| `scan_paths` edited to drop a folder | Rows under the dropped folder are kept. | AC-4 |
| Pruned row's thumbnail already missing on disk | Ignored, no error. | AC-5, AC-7 |
| Thumbnail path in the database points outside `thumbnails_dir` | Never deleted. | AC-7 |
| Reprocessed file now has fewer faces | Extra old thumbnails deleted, current ones kept. | AC-7 |
| Reference file with upper-case extension (`.JPG`, `.HEIC`) | Used. | AC-8 |
| Reference folder missing entirely | Same `ValueError`/exit 1 path as empty, with a clear message. | AC-9 |
| File name with unicode, spaces, `<>&"'` | Escaped in web HTML; report links still work. | AC-10, AC-15 |
| Generated media under 256 bytes | Never used as a "match" fixture; the suite asserts fixture sizes > 256. | AC-11 |
| Video codec | Fixtures use MJPG in `.avi`, which ships with opencv-python wheels, so no mp4 codec dependency. | AC-11 |
| Chromium missing | Browser tests fail with an install hint. | AC-17 |

## 7. Current implementation (from the codebase map)

- `run_scan`/`prepare_identity` construct `FaceEngine` directly (scanner/scan.py:22, :59). `MediaProcessor` already takes an injected engine and only uses `detect`, `.embedding` and `.bbox` (processor.py:22-55).
- The too-small branch (scan.py:90-104) and the stat-error branch never call `replace_matches`. Failed processing already clears matches, because `result.matches` is empty when replaced. `search_matches` does not filter by status (db.py:212). `replace_matches` (db.py:149-151) deletes rows but never thumbnail files. Thumbnails are keyed by `sha1(resolved path)_<face index>` (processor.py:144-146), so a rescan overwrites them by name.
- The only DELETE is in `replace_matches`, so no code removes rows for vanished files. The `matches` FK cascades (schema.py:39, `PRAGMA foreign_keys=ON`).
- `build_identity_embedding` reads `reference_dir.iterdir()` with no extension filter (face_engine.py:167).
- web/app.py:31-38 interpolates path, name and thumbnail without `html.escape`. reports/generator.py escapes them.
- Reuse:
  - `CliRunner` and `TestClient`;
  - public `Database` methods for seeding;
  - `AppConfig(...)` construction as in tests/test_config.py;
  - `create_thumbnail`/`load_image_bgr` for fixtures.
- Constraints:
  - `cfg()` resets root logging (cli/app.py:24-29, utils/logging.py);
  - `is_network_mount` shells out to `df` (set `skip_network_mounts=False`);
  - checkpoints fire every 100 files or 30 s;
  - `needs_processing` keys on inode, size and mtime;
  - iteration order is unsorted.

## 8. Solution options

### Option A — In-process e2e with an injected fake engine (recommended)
- Approach: add the `engine_factory` seam (AC-1/2). Tests run the CLI in-process with `CliRunner`, after monkeypatching the module default once in a fixture. The web app is tested with `TestClient`, and Playwright drives a uvicorn server started in a background thread on a free port. `FakeFaceEngine` decodes "faces" from generated images, for example solid colour patches whose colour maps to a fixed embedding. "My face" colour is within the threshold of the reference; other colours are far from it.
- Reuses: `MediaProcessor` injection, `Database` public API, `AppConfig` construction, existing thumbnail and image helpers.
- Effort / risk: medium. Low production risk, since the seams default to today's behaviour. Coverage measures in-process code directly.
- Trade-offs: doesn't exercise the installed `photos-finder` console script entry point. One smoke test calls `photos_finder.cli.app:app` exactly as the script does, which covers most of that.

### Option B — Subprocess e2e with an env-selected fake engine
- Approach: run the real `photos-finder` executable as a subprocess. A `PHOTOS_FINDER_FAKE_ENGINE=1` env var makes production code load the fake.
- Trade-offs: closest to real use, but it puts a test-only switch in shipped code. Coverage needs subprocess coverage hooks, it's slower, and the venv's stale console-script shebangs already break running executables directly.

### Option C — Monkeypatch only, no production seam
- Ruled out by the user (grilling chose the `engine_factory` seam).

**Chosen:** Option A. It's deterministic, fast, measures coverage directly, needs no test hooks in shipped code, and the seam is reusable by CR-4 (detection).

## 9. Tasks

Ordered, each small enough for one implementer pass. The tests stage writes `tests/conftest.py`, the helpers, the fake engine and all test files. The tasks below are production, config and CI work.

1. [ ] T1 — Dev tooling:
   - add `httpx` and `pytest-playwright` to the dev extra;
   - register the `realmodel`, `browser` and `e2e` markers under `[tool.pytest.ini_options]`;
   - update `uv.lock`;
   - install Chromium locally.

   (files: pyproject.toml, uv.lock; satisfies AC-17, AC-18, AC-20)
2. [ ] T2 — Engine seam:
   - add a module-level `default_engine_factory(config)` and an `engine_factory` keyword to `run_scan`/`prepare_identity`, with the default resolved at call time;
   - route the `scan`, `resume` and `reindex` CLI commands through it.

   (files: photos_finder/scanner/scan.py, photos_finder/cli/app.py; AC-1, AC-2)
3. [ ] T3 — Reference filtering: filter `build_identity_embedding` inputs per BR-003, and make the missing or empty reference-folder error explicit. (files: photos_finder/vision/face_engine.py, possibly photos_finder/cli/app.py; AC-8, AC-9)
4. [ ] T4 — Match lifecycle:
   - clear matches on the too-small and stat-error branches;
   - filter `search_matches` to `processed`;
   - delete unreferenced thumbnails inside `thumbnails_dir` when matches are replaced or removed.

   (files: photos_finder/database/db.py, photos_finder/scanner/scan.py; AC-5, AC-6, AC-7)
5. [ ] T5 — Pruning: add a `Database` method that deletes rows under given roots whose files are missing and returns their thumbnail paths. Call it at the end of `run_scan`, add the `pruned` counter, and show it in the `scan` CLI output. (files: photos_finder/database/db.py, photos_finder/scanner/scan.py, photos_finder/cli/app.py; AC-3, AC-4)
6. [ ] T6 — Escaping: HTML-escape every interpolated value in the web UI (text and attributes). (files: photos_finder/web/app.py; AC-10)
7. [ ] T7 — CI: add the Chromium install step and coverage with `--cov-fail-under=75` to the workflow. (files: .github/workflows/ci.yml; AC-19, AC-20)
8. [ ] T8 — Conventions: document `conftest.py` fixtures, `FakeFaceEngine`, synthetic media generators, the markers and the Playwright setup. (files: .factory/conventions.md; AC-21)

## 10. Risks, side effects, migration

- **Pruning is destructive by design (BR-001).** With `scan_paths: ['/Volumes']`, running a scan while an external drive is unplugged deletes that drive's rows and match thumbnails. They come back when the drive is plugged in and rescanned, at the cost of a rescan. The user accepted this over the mounted-volume guard.
- **Behaviour changes users will see:**
  - matches for skipped or failed files disappear from reports;
  - `scan` output gains `pruned`;
  - stray files in `reference/` no longer crash setup.
- **No schema migration:** existing databases work unchanged. The first scan after upgrade prunes any already-vanished rows under the scan roots.
- **Chromium:** Playwright downloads Chromium (~150 MB) locally and in CI, and it is now required to run `pytest`. CI time grows by about 1–2 minutes.
- **Coverage bar:** 75% total in CI. The real InsightFace calls (`FaceEngine.__init__`, `prepare_detector`, `_providers`) are covered only by the opt-in `realmodel` test, so they count against the total.
- **Flakiness:** the browser and live-server tests use a free port and explicit waits, not sleeps.

## 11. Open questions

None. The scan-root limit on pruning (BR-001) was confirmed by the user at checkpoint 1.
