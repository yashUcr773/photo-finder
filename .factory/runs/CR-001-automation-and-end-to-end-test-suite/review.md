# CR-001 review gate

- **Verdict:** ready
- **Fix rounds used:** 0 / 2 in this build pass. This is the second build pass. At checkpoint 3 you asked for findings 1-3 to be fixed, and this pass did that. It passed the gate and all three critics on the first try. The first build pass used 1 / 2, and its history is under "Critic findings".

## What was built

This CR adds an offline, deterministic test suite. Before it, the project had 3 test files and 15.54% line coverage on `photos_finder`. Now 28 test files plus shared helpers run 213 tests: 212 pass, and 1 opt-in real-model test is skipped. Coverage is 94.98%. The suite covers config, scan and resume, the database, the markdown and HTML reports, the web UI and every listed CLI command. It uses a fake face engine (`tests/helpers/fake_engine.py`) that reads "faces" from solid colour patches in generated images and MJPG `.avi` videos, so it needs no real photos, no InsightFace models and no network. Browser tests use Playwright with Chromium. They drive the static `results.html` over `file://` and the live web UI, which runs under uvicorn on a free localhost port in a background thread.

Production code changed in five places:
- **Engine seam.** `run_scan` and `prepare_identity` take an optional `engine_factory`. By default they use a module-level `default_engine_factory` in `photos_finder/scanner/scan.py`, which is looked up at call time. The seam is typed against a new `FaceEngineLike` Protocol (`detect`, `build_identity_embedding`). `MediaProcessor` uses the same type. The CLI was not changed.
- **BR-001 pruning.** At the end of every scan, rows for files that are gone from under the configured scan roots are deleted, and the number is reported as `pruned`. A file counts as gone only when `os.stat` raises `FileNotFoundError` or `NotADirectoryError`. Any other error, such as `PermissionError`, means the file is kept.
- **BR-002 match lifecycle.** Matches are cleared when a file becomes `skipped` or `failed`. `search_matches` returns only `processed` or `matched` media. A thumbnail file is deleted once no match references it, and only if it is inside `thumbnails_dir`.
- **BR-003 reference filtering.** Hidden files, files that are not images and folders in `reference/` are ignored. A missing or empty folder raises `No reference images found in <dir>`.
- **BR-004 escaping.** The web UI HTML-escapes every value it takes from the filesystem or the database.

These are the checkpoint-3 changes:
- `db._exists` now calls `os.stat` directly, so the result is the same on every Python version.
- A path that disappears between listing and stat is logged, counted in a new `vanished` counter and skipped. A dangling symlink is still recorded as `failed`, but see the risk about it below.
- The `FaceEngineLike` Protocol was added.

CI (`.github/workflows/ci.yml`) now installs Chromium and fails when total coverage is below 75%. `pyproject.toml` adds `httpx` and `pytest-playwright` to the dev extra and registers the `realmodel`, `browser` and `e2e` markers. `.factory/conventions.md` documents the fixtures and markers.

## Spec vs delivered

Test paths are under `tests/` unless noted. Every test listed passed in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 `engine_factory` result is used, and no real engine is built | `engine_factory` keyword on `prepare_identity` and `run_scan` (scan.py:26-50, :80) | test_scan_engine_seam.py TC-01 to TC-04, TC-08a/b | delivered |
| AC-2 one module-level default, resolved at call time, used by the CLI | `default_engine_factory` (scan.py:21). The CLI already calls `run_scan`/`prepare_identity`, so it needed no change | TC-05, TC-06a/b, TC-07 (`scan`, `resume`, `reindex` swapped by one patch) | delivered |
| AC-3 a deleted file is pruned, `pruned == 1`, and `scan` prints it | `Database.prune_missing` (db.py:205), called at scan.py:189. The CLI prints the counters dict (cli/app.py:52) | test_scan_pruning.py TC-09, TC-10, TC-15 to TC-18, TC-21; test_database_lifecycle.py TC-11a/b; test_prune_exists_check.py | delivered |
| AC-4 rows outside every scan root are kept | `is_relative_to(root)` filter in `prune_missing` | TC-12, TC-13, TC-14 | delivered |
| AC-5 a truncated file becomes skipped, loses its matches and thumbnails, and leaves search and the report | `replace_matches(media_id, [])` on the too-small branch (scan.py:122); status filter in `search_matches` (db.py:300) | test_scan_match_lifecycle.py TC-22 to TC-25, TC-38 | delivered |
| AC-6 a corrupt file or stat error becomes failed with no matches, and the error is recorded | `_record_stat_failure` (scan.py:194-207) for stat errors; the processing path already cleared matches on failure | TC-26a/b, TC-27, TC-28, TC-29; test_scan_stat_permission.py; test_scan_vanished.py | partial. Delivered for corrupt files and for stat errors such as `PermissionError`. Narrowed for `FileNotFoundError` and `NotADirectoryError`: a plain path is counted as `vanished` and gets no row, and a dangling symlink's `failed` row is deleted by pruning in the same scan. See Deviations 1 and the first risk |
| AC-7 only unreferenced thumbnails are deleted, and nothing outside `thumbnails_dir` | `_delete_unreferenced_thumbnails` (db.py:238) | TC-32 to TC-37 | delivered |
| AC-8 a reference folder with junk still works | extension, hidden-file and `is_file` filter (face_engine.py:191-198). The scan passes the configured image and RAW extensions (scan.py:42) | test_reference_filtering.py TC-39, TC-40, TC-43 | delivered |
| AC-9 no usable references: the CLI prints the message and exits 1 | `ValueError("No reference images found in ...")`, also raised for a missing folder; the existing CLI handlers print it in red | TC-41, TC-42, TC-20 | delivered |
| AC-10 a hostile file name is escaped in the web UI | `html.escape` on the path, name, media type and thumbnail name (web/app.py:32-40) | test_web_app.py TC-44a/b, TC-45a/b, TC-46, TC-47; e2e/test_web_browser.py TC-56 | delivered |
| AC-11 `init-config` → `scan` → `report` pipeline, plus `stats`/`verify`/`find`/`duplicates`/`reclassify-noise` | tests only | e2e/test_pipeline.py TC-59, TC-60a-e, TC-61 to TC-64; test_reports.py TC-55 | delivered |
| AC-12 incremental scans, an mtime change, `--full-scan` and checkpoints | tests only | test_scan_incremental.py TC-66 to TC-69b | delivered |
| AC-13 web app through TestClient; `web` calls `uvicorn.run` | tests only | test_web_app.py TC-48 to TC-52; test_cli.py TC-53 | delivered |
| AC-14 `clean` removes output only for `DELETE` | tests only | test_cli.py TC-57, TC-58a/b | delivered |
| AC-15 static report in Chromium: cards, search, type filter, thumbnails | tests only | e2e/test_report_browser.py TC-70, TC-71, TC-72 | delivered |
| AC-16 live web UI in Chromium | live server in tests/helpers/browser.py | e2e/test_web_browser.py TC-73, TC-74 | delivered |
| AC-17 missing Chromium fails with an install hint and is never skipped | `launch_chromium_or_fail` (tests/helpers/browser.py) | test_browser_guard.py TC-75, TC-76 | delivered |
| AC-18 no network except localhost, no models, no repo files; `realmodel` is opt-in | autouse guards in tests/conftest.py and tests/helpers/guards.py | test_test_policy.py TC-77a/b, TC-78, TC-79, TC-81; test_realmodel_smoke.py TC-80 (skipped by default, not run in this gate) | delivered |
| AC-19 total coverage ≥75%, enforced in CI | 94.98% locally; `--cov-fail-under=75` in ci.yml | gate coverage check; TC-84 to TC-89 | delivered (the CI workflow was checked statically by TC-90 but has not run on GitHub) |
| AC-20 CI steps and order on macos-14; dev deps, markers, lock file | ci.yml, pyproject.toml, uv.lock | test_project_config.py TC-90a/b, TC-91a/b/c | delivered |
| AC-21 independent of order and repetition; logging and cwd restored | `cli_state_guard` / `cli_env` (tests/helpers/cli.py) | test_isolation.py TC-82, TC-83; e2e TC-65 | delivered |
| BR-001 pruning under scan roots, no mounted-volume guard | as AC-3/AC-4 | TC-09 to TC-21; test_prune_exists_check.py | delivered |
| BR-002 matches only for processed/matched media; thumbnail cleanup only inside `thumbnails_dir` | as AC-5 to AC-7; `run_scan` passes `Database(..., thumbnails_dir=...)` | TC-22 to TC-38; test_reports.py TC-31 | delivered (same AC-6 narrowing) |
| BR-003 reference filtering and error | as AC-8/AC-9 | TC-39 to TC-43 | delivered |
| BR-004 HTML escaping in the web UI | as AC-10 | TC-44 to TC-47, TC-54, TC-56 | delivered |
| T1 dev tooling | pyproject.toml, uv.lock; Chromium installed locally | TC-91a/b/c; browser tests pass | delivered |
| T2 engine seam | scan.py; `FaceEngineLike` (face_engine.py:34) | TC-01 to TC-08; test_engine_protocol.py (weak, see Critic findings) | delivered |
| T3 reference filtering | face_engine.py, scan.py:42 | TC-39 to TC-43 | delivered |
| T4 match lifecycle | db.py, scan.py | TC-22 to TC-38 | delivered |
| T5 pruning plus a `pruned` counter in the CLI output | db.py, scan.py | TC-09 to TC-21 | delivered (as two public methods, see Deviations 2) |
| T6 escaping | web/app.py | TC-44 to TC-47 | delivered |
| T7 CI | .github/workflows/ci.yml | TC-90a/b | delivered |
| T8 conventions | .factory/conventions.md (Tests section rewritten) | review of the diff | delivered |

## Deviations from spec

The implementation follows Option A. It differs from the spec in four ways.

1. **Stat errors meaning "not there" are handled separately (AC-6 is narrower, and the spec was not amended).** In `run_scan`, `except (FileNotFoundError, NotADirectoryError)` (scan.py:96-105) runs before the generic `except OSError`:
   - **Plain path, not a symlink.** It gets `LOGGER.warning("Skipping vanished path %s", ...)` and is counted in a new `vanished` counter. No media row or `errors` row is written and nothing is counted as `failed`. This covers a file deleted between listing and stat, and a missing scan root, which `iter_media_files` yields as a path. Any row the path already had is still removed by pruning.
   - **Dangling symlink.** It is recorded as `failed` with a `stat` error. As the first risk below explains, that row does not survive the scan.
   - **Any other `OSError`**, such as `PermissionError`, is recorded as `failed` with a `stat` error, which is what AC-6 says.

   The spec mentions only `pruned` as a new key. `vanished` was added after checkpoint 3 at your request. The spec's edge-case table still says nothing about vanished paths.
2. **Two public prune methods.** T5 asked for one `Database` method that returns thumbnail paths. There are two: `prune_missing(roots) -> (count, thumbnails)` (db.py:205), used by `run_scan`, and `prune_missing_media(roots) -> thumbnails` (db.py:234), a one-line alias. The alias is there only because the locked helper `tests/helpers/db_seed.py:41` calls it. `run_scan` throws away the thumbnail list it gets back, because the method has already deleted those files.
3. **`FaceEngineLike` Protocol** (face_engine.py:34). The spec did not ask for it. It was added at checkpoint 3 so that the seam type accepts the fake engine. It is used by `default_engine_factory`, `prepare_identity`, `run_scan` and `MediaProcessor`.
4. **Thumbnail cleanup is opt-in per `Database` instance.** `Database.__init__` has a new keyword argument `thumbnails_dir=None`. When it is `None`, unreferenced thumbnails are silently left on disk. Only `run_scan` passes it, but no other production code replaces matches today.

## Side effects and risks

- **Dangling symlinks are miscounted on every scan (open, all three critics).** A dangling symlink under a scan root goes through these steps in each scan:
  1. A `failed` media row and a `stat` row in `errors` are written.
  2. At the end of the same scan, `prune_missing` deletes the media row, because `db._exists` follows the link and sees `FileNotFoundError`.

  A spec-fit probe ran two scans in a row and got `{'failed': 1, 'vanished': 0, 'pruned': 1}` both times. So:
  - `pruned` reports a deletion on every scan even though no file disappeared;
  - one more `errors` row is added on every scan;
  - no `failed` media row survives, which conflicts with AC-6.

  This is the same off-by-one that the `vanished` branch was added to avoid for a missing scan root. tests/test_scan_vanished.py::test_dangling_symlink_is_failed_with_a_stat_error_not_vanished documents the behaviour instead of preventing it, and it does not assert `pruned`. It only matters if your library contains broken symlinks. Fix options are in Follow-ups 1.
- **Pruning deletes data by design (BR-001, accepted at checkpoint 1).** If you scan while an external drive under `scan_paths` is unplugged, that drive's rows and match thumbnails are deleted. A rescan brings them back. The first scan after upgrading also prunes rows whose files are already gone. No schema migration is needed.
- **Unreadable files are not pruned.** `db._exists` (db.py:20) treats only `FileNotFoundError` and `NotADirectoryError` as gone. `PermissionError` and other `OSError`s count as present. This now behaves the same on Python 3.12 and 3.14.
- **Behaviour users will see:**
  - matches for skipped or failed files disappear from `find`, the reports and the web UI;
  - match thumbnail files are deleted from disk once no match references them;
  - the `scan` and `resume` output dict has two new keys, `pruned` and `vanished`, which matters to any script that parses it;
  - vanished paths are logged as warnings;
  - stray files in `reference/` no longer break setup;
  - a missing reference folder now gives the same "No reference images found" error as an empty one;
  - the reference store folder is no longer created before validation.
- **The counters do not always add up.** `seen == processed + skipped + failed + vanished` holds only when no detector fails. A file whose processing fails is counted in both `processed` and `failed`. That behaviour predates this CR and locked tests assert it.
- **`duplicates` does not match the other match surfaces.** It still lists files that later became skipped or failed, because `duplicate_groups` has no status filter. This predates the CR and BR-002's wording does not cover it.
- **Performance** (not measured; it depends on the size of the library):
  - `prune_missing` loads every `media` row with `fetchall()` and stats every row under a root at the end of every scan, including files the walk has just stat'ed. On a large library or a network volume, a `resume` with no changes makes about twice as many filesystem calls as before.
  - Each pruned row costs one SELECT and one DELETE, so after a drive is unplugged that can mean thousands of single-row queries.
  - `_delete_unreferenced_thumbnails` runs `SELECT 1 FROM matches WHERE thumbnail_path = ?` once per old thumbnail, and there is no index on `matches.thumbnail_path`. A `--full-scan` therefore costs about O(files × matches) row comparisons. That is small next to face detection, but it grows with the number of matches.
- **Dependencies (dev extra only):**
  - added directly: `httpx` and `pytest-playwright`;
  - pulled in transitively: `playwright`, `greenlet`, `httpcore`, `python-slugify` and `text-unidecode`;
  - runtime dependencies are unchanged.
- **Test environment:**
  - Running `pytest` now needs Chromium (`uv run python -m playwright install chromium`, about 150 MB). Without it, the browser tests fail on purpose instead of being skipped.
  - CI takes roughly 1-2 minutes longer.
  - Starlette's `TestClient` emits a deprecation warning about `httpx`. It is harmless for now.
- **CI:**
  - `mypy` and `pytest` are now run as `uv run python -m ...`, and CI fails below 75% total coverage.
  - The real InsightFace code paths count toward that total but are exercised only by the opt-in `realmodel` test.
  - mypy runs only on `photos_finder`, not on `tests/`.
  - The workflow was checked statically (TC-90) but has not run on GitHub in this CR.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests | pass | `uv run python -m pytest -q`: 212 passed, 1 skipped (`tests/test_realmodel_smoke.py`, which needs `PF_REAL_MODEL=1`), 1 warning (the Starlette `httpx` deprecation). |
| lint | pass | `uv run ruff check .`: all checks passed. |
| typecheck | pass | `uv run python -m mypy photos_finder`: no issues in 25 source files. Tests are not type-checked. |
| coverage | pass | Total 94.98% (909/957 lines). Changed lines 97.67% (84/86): db.py 47/49, scan.py 24/24, face_engine.py 9/9, web/app.py 3/3, processor.py 1/1. The 2 uncovered lines are db.py:253-254, the `except OSError` warning when a thumbnail unlink fails. Rule applied: for an existing repo, total ≥ baseline (15.54%) and changed lines ≥ 80%. CI's separate 75% total floor is also met. |
| locked_tests | pass | No locked test file was modified or deleted. The checkpoint-3 tests are new, unlocked files: `tests/test_prune_exists_check.py`, `tests/test_scan_vanished.py` and `tests/test_engine_protocol.py`. |

## Critic findings

**This build pass (round 0).** The gate passed, and critic-correctness, critic-design and critic-spec-fit all returned `pass`. They found no blockers or majors, and you will find their minors and nits below. The implementer disputed nothing. None of these were fixed, because the run passed without a fix round.

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| minor | critic-correctness, critic-design, critic-spec-fit | scan.py:97: a dangling symlink's `failed` row is written and then pruned in the same scan. `pruned` and the `errors` table go up on every scan, and no failed row survives, which conflicts with AC-6. | Open. Follow-ups 1. |
| minor | critic-correctness, critic-spec-fit | tests/test_engine_protocol.py:16: the Protocol conformance test checks only `callable(...)` and `len(...) == 2` at runtime. Its typed assignments would only be checked by mypy, which never runs on `tests/`. If `FakeFaceEngine` drifted from the Protocol, the test would still pass. (Running `mypy` on that file by hand succeeds today.) | Open. Follow-ups 2. |
| minor | critic-correctness | db.py:246: the thumbnail reference check runs one unindexed query per candidate. | Open. Follow-ups 3. |
| minor | critic-design | db.py:205/234: there are two public prune methods, and `run_scan` discards the thumbnail list it gets back. | Open, moves to CR-3. The alias is needed by the locked helper `tests/helpers/db_seed.py`. Follow-ups 4. |
| minor | critic-design | db.py:215: pruning re-stats every row on every scan and runs per-row queries. | Open, moves to CR-3. Follow-ups 5. |
| minor | critic-spec-fit | scan.py:63: the public `vanished` counter and the AC-6 narrowing go beyond the approved spec, which was not amended. | Open. You requested the change at checkpoint 3 and Deviations 1 records it. The spec text still needs updating. Follow-ups 6. |
| nit | critic-spec-fit | tests/test_scan_stat_permission.py:20 still patches `Path.exists`, which the code no longer calls on that path. That setup is dead. | Open. Follow-ups 7. |

**First build pass, before checkpoint 3 (taken from the previous review).**

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | critic-correctness (r0) | scan.py: the stat-error branch called `Path.exists()`, which re-raises `PermissionError` on Python 3.12. One unreadable file aborted the whole scan, and its counters and pruning were lost. | Fixed in round 1. The exception that was caught now decides the case, with no second stat. The regression test is tests/test_scan_stat_permission.py. |
| major | critic-design (r0) | The same defect. | Fixed in round 1. |
| major | critic-spec-fit (r0) | The same defect, reproduced with a chmod'ed directory. | Fixed in round 1. |
| minor | critic-correctness (r1) | `db._exists` depended on how `Path.exists()` behaves on each Python version. | Fixed at checkpoint 3: it now uses `os.stat`. Tested in tests/test_prune_exists_check.py. |
| minor | critic-correctness, critic-design, critic-spec-fit (r0/r1) | Vanished paths and broken symlinks were skipped silently, and the counters did not add up. | Fixed at checkpoint 3: separate `except` clause, a warning log and the `vanished` counter. The dangling-symlink part is only half fixed; see Follow-ups 1. |
| minor | critic-correctness (r1) | `engine_factory` was typed to the concrete `FaceEngine`. | Fixed at checkpoint 3 (`FaceEngineLike`). |
| nit | critic-design (r1) | The `isinstance` check inside `except OSError` should be its own clause. | Fixed at checkpoint 3. |
| minor / nit | several | Two prune methods; pruning cost; `duplicates` not filtered by status. | Still open: Follow-ups 4, 5 and 8. |

## Unresolved / follow-ups

The run is ready: every gate check passes and every critic passed. No check is failing. These items are still open:

1. **Dangling symlinks (minor, all three critics).** Pick one of these behaviours and assert `pruned` in the test:
   - (a) In `db._exists`, on `FileNotFoundError` return `os.path.lexists(path)`. A symlink that is present but broken then keeps its `failed` row and its error, which matches AC-6 and the code comment.
   - (b) Treat a dangling symlink like a vanished path and write no row.

   Option (a) is a two-line change and is the closest to the spec.
2. **Make the Protocol test mean something (minor).** Either add `tests/test_engine_protocol.py` (or `tests/helpers/fake_engine.py`) to the typecheck command and the CI mypy step, or mark `FaceEngineLike` `@runtime_checkable` and compare signatures with `inspect.signature`. Otherwise, delete the test.
3. **Index `matches.thumbnail_path` (minor).** Add `CREATE INDEX IF NOT EXISTS idx_matches_thumbnail ON matches(thumbnail_path)` to schema.py. It is additive and needs no migration. Alternatively, check all candidates in one `IN (...)` query.
4. **One prune entry point (minor, moves to CR-3).** When `tests/helpers/db_seed.py` is next unlocked, keep a single method and drop or privatise the alias.
5. **Cheaper pruning (minor, moves to CR-3).**
   - Pass in the set of paths the walk has just stat'ed, so only unseen rows are checked.
   - Iterate the cursor instead of calling `fetchall()`.
   - Batch the thumbnail SELECT and the DELETEs.
6. **Amend the spec (minor).** Add the AC-6 narrowing and the `vanished` counter to the spec's edge-case table. For example: "file vanishes between listing and stat: counted as vanished, no row" and "scan root missing: vanished=1".
7. **Dead test setup (nit).** In tests/test_scan_stat_permission.py, remove the `Path.exists` patch or replace it with an `os.stat` patch so the scan-level test also checks pruning under a `PermissionError`.
8. **Filter `duplicate_groups` by status (minor, moves to CR-2).** Add `scan_status IN ('processed','matched')`. The gap predates this CR, and CR-2 reworks the viewer.

Not verified in this run:
- the GitHub Actions workflow running on macos-14;
- the opt-in real-model smoke test (`PF_REAL_MODEL=1`).

Open items: 8 (items 1-8). Items 4 and 5 move to CR-3 and item 8 moves to CR-2. None of them blocks approval, but read item 1 before merging if your scan roots may contain broken symlinks.
