# CR-001 review gate

- **Verdict:** ready
- **Fix rounds used:** 1 / 2

## What was built

This CR adds an offline, deterministic test suite. Before it, the project had 3 test files and 15.54% coverage. Now 37 test files run 205 tests (204 pass, and 1 opt-in real-model test is skipped). They cover config, scan and resume, the database, the markdown and HTML reports, the web UI and every listed CLI command. Line coverage on `photos_finder` is now 94.91%. The tests use a fake face engine (`tests/helpers/fake_engine.py`) that reads "faces" from solid colour patches in generated images and MJPG `.avi` videos. No real photos, no InsightFace models and no network access are needed. Browser tests use Playwright with Chromium. They drive both the static `results.html` (over `file://`) and the live web UI (uvicorn running on a free localhost port in a background thread).

The tests needed one change to production code: an optional `engine_factory` argument on `run_scan` and `prepare_identity`, backed by a module-level `default_engine_factory` in `photos_finder/scanner/scan.py`. The default is looked up at call time. The CLI already calls these functions, so patching `default_engine_factory` once swaps the engine for `scan`, `resume` and `reindex`. `cli/app.py` needed no changes.

Four existing bugs were fixed, as the spec asked:
- **BR-001:** a scan now deletes database rows for files that no longer exist under the configured scan roots, and reports the count as `pruned`.
- **BR-002:** matches are cleared when a file becomes skipped or failed. `search_matches` returns only `processed` or `matched` media. Thumbnail files that no match uses any more are deleted, but only inside `thumbnails_dir`.
- **BR-003:** reference setup now ignores hidden files, files that are not images, and folders.
- **BR-004:** the web UI HTML-escapes every value it takes from the filesystem or the database.

CI (`.github/workflows/ci.yml`) now installs Chromium and fails if coverage is below 75%. `pyproject.toml` adds `httpx` and `pytest-playwright` to the dev extra and registers the `realmodel`, `browser` and `e2e` markers. `.factory/conventions.md` documents the fixtures and markers.

## Spec vs delivered

Unless noted, test files are under `tests/`. All tests listed pass in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 `engine_factory` result is used; no real engine is built | `engine_factory` keyword on `run_scan` and `prepare_identity` (scan.py:21-81) | test_scan_engine_seam.py TC-01, TC-02, TC-03, TC-04, TC-08a/b | delivered |
| AC-2 one module-level default factory, resolved at call time, used by the CLI | `default_engine_factory` (scan.py:21); CLI unchanged because it already calls `run_scan`/`prepare_identity` | TC-05, TC-06a/b, TC-07 (`scan`, `resume`, `reindex` through one patch) | delivered |
| AC-3 deleted file pruned, `pruned == 1`, printed by `scan` | `Database.prune_missing` (db.py:197) called at the end of `run_scan` (scan.py:194); CLI prints the counters dict | test_scan_pruning.py TC-09, TC-10, TC-15 to TC-18, TC-21; test_database_lifecycle.py TC-11a/b | delivered |
| AC-4 rows outside every scan root are kept | `is_relative_to(root)` filter in `prune_missing` | TC-12, TC-13, TC-14 | delivered |
| AC-5 truncated file becomes skipped, loses its matches and thumbnails, and leaves report and search | `replace_matches(media_id, [])` on the too-small branch (scan.py:127); status filter in `search_matches` | test_scan_match_lifecycle.py TC-22 to TC-25, TC-38 | delivered |
| AC-6 corrupt file or stat error becomes failed with no matches, and the error is recorded | `replace_matches(media_id, [])` plus `add_error(..., "stat", ...)` on the stat-error branch (scan.py:95-113) | TC-26a/b, TC-27, TC-28, TC-29; test_scan_stat_permission.py (real PermissionError path) | delivered (narrowed: a stat that raises `FileNotFoundError` or `NotADirectoryError` is now skipped rather than recorded as failed; see Deviations) |
| AC-7 only unreferenced thumbnails are deleted, never outside `thumbnails_dir` | `_delete_unreferenced_thumbnails` (db.py:230) | TC-32, TC-33, TC-34, TC-35, TC-36, TC-37 | delivered |
| AC-8 reference folder with junk still works | extension, hidden-file and `is_file` filter in `build_identity_embedding` (face_engine.py:165-180); scan passes the configured image and RAW extensions | test_reference_filtering.py TC-39, TC-40, TC-43 | delivered |
| AC-9 no usable references: CLI prints the message and exits 1 | `ValueError("No reference images found in ...")`, also raised when the folder is missing; existing CLI handlers print it in red | TC-41, TC-42, TC-20 | delivered |
| AC-10 hostile file name is escaped in the web UI | `html.escape` on path, name, media type and thumbnail name (web/app.py:32-40) | test_web_app.py TC-44a/b, TC-45a/b, TC-46, TC-47; e2e/test_web_browser.py TC-56 | delivered |
| AC-11 `init-config` → `scan` → `report` pipeline, plus `stats`/`verify`/`find`/`duplicates`/`reclassify-noise` | tests only | e2e/test_pipeline.py TC-59, TC-60a-e, TC-61 to TC-64; test_reports.py TC-55 | delivered |
| AC-12 incremental, mtime change, `--full-scan`, checkpoints | tests only | test_scan_incremental.py TC-66 to TC-69b | delivered |
| AC-13 web app via TestClient; `web` calls `uvicorn.run` | tests only | test_web_app.py TC-48 to TC-52; test_cli.py TC-53 | delivered |
| AC-14 `clean` removes output only for `DELETE` | tests only | test_cli.py TC-57, TC-58a/b | delivered |
| AC-15 static report in Chromium: cards, search, type filter, thumbnails | tests only | e2e/test_report_browser.py TC-70, TC-71, TC-72 | delivered |
| AC-16 live web UI in Chromium | `tests/helpers/browser.py` live server | e2e/test_web_browser.py TC-73, TC-74 | delivered |
| AC-17 missing Chromium fails with install hint, never skips | `launch_chromium_or_fail` in tests/helpers/browser.py | test_browser_guard.py TC-75, TC-76 | delivered |
| AC-18 no network except localhost, no models, no repo files; `realmodel` opt-in | autouse guards in tests/conftest.py and tests/helpers/guards.py | test_test_policy.py TC-77a/b, TC-78, TC-79, TC-81; test_realmodel_smoke.py TC-80 (skipped by default and not run in this gate) | delivered |
| AC-19 total coverage ≥75%, enforced in CI | 94.91% locally; `--cov-fail-under=75` in ci.yml | gate coverage check; TC-84 to TC-89 unit tests | delivered (CI workflow not executed in this run, only checked statically by TC-90) |
| AC-20 CI steps and order on macos-14; dev deps, markers, lock | ci.yml, pyproject.toml, uv.lock | test_project_config.py TC-90a/b, TC-91a/b/c | delivered |
| AC-21 order- and repeat-independent; logging and cwd restored | `cli_state_guard` / `cli_env` in tests/helpers/cli.py | test_isolation.py TC-82, TC-83; e2e TC-65 | delivered |
| BR-001 pruning under scan roots, no mounted-volume guard | as AC-3/AC-4 | TC-09 to TC-21 | delivered |
| BR-002 matches only for processed/matched media; thumbnail cleanup inside `thumbnails_dir` | as AC-5 to AC-7; `Database(..., thumbnails_dir=...)` passed by `run_scan` | TC-22 to TC-38; test_reports.py TC-31 | delivered |
| BR-003 reference filtering and error | as AC-8/AC-9 | TC-39 to TC-43 | delivered |
| BR-004 HTML escaping in web UI | as AC-10 | TC-44 to TC-47, TC-54, TC-56 | delivered |
| T1 dev tooling (deps, markers, lock, local Chromium) | pyproject.toml, uv.lock; browser tests pass locally | TC-91a/b/c; browser tests passing | delivered |
| T2 engine seam | scan.py | TC-01 to TC-08 | delivered |
| T3 reference filtering | face_engine.py, scan.py:42 | TC-39 to TC-43 | delivered |
| T4 match lifecycle | db.py, scan.py | TC-22 to TC-38 | delivered |
| T5 pruning plus `pruned` counter in CLI output | db.py, scan.py | TC-09 to TC-21, TC-10, TC-17b | delivered |
| T6 escaping | web/app.py | TC-44 to TC-47 | delivered |
| T7 CI | .github/workflows/ci.yml | TC-90a/b | delivered |
| T8 conventions | .factory/conventions.md (Tests section rewritten) | review of the diff | delivered |

## Deviations from spec

The implementation follows Option A. These are the differences:

1. **Vanished paths are now skipped rather than recorded as failed.** In `run_scan`, a stat that raises `FileNotFoundError` or `NotADirectoryError` now hits `continue` (scan.py:96-99). No media row, no `errors` row and no `failed` count are written. This covers:
   - files deleted between listing and stat;
   - broken symlinks;
   - a missing scan root, which `iter_media_files` yields as a path.

   Before this change, each of these was recorded as `failed` with a `stat` error. The change was needed: without it, a missing scan root (TC-15) gets its own failed row that is then pruned, and the `pruned` count is off by one. Any row such a path already had is still removed by pruning. However, spec section 10 and AC-6 do not mention this narrowing. What you will notice:
   - `seen` no longer equals processed + skipped + failed;
   - broken symlinks disappear from the errors table;
   - nothing is logged when a scan root is missing.
2. **Two public prune methods.** T5 asked for one `Database` method that returns thumbnail paths. There are two:
   - `prune_missing(roots) -> (count, thumbnails)`, used by `run_scan`;
   - `prune_missing_media(roots) -> thumbnails`, a thin alias.

   The alias exists only because the locked helper `tests/helpers/db_seed.py:41` calls it. It cannot be removed until that file is unlocked. (One round-1 critic said it had no callers. That is wrong.)
3. **`FakeFaceEngine` is not a `FaceEngine` subclass.** The test plan recommended a subclass. The fake is standalone, so the `Callable[[AppConfig], FaceEngine]` type on `engine_factory` does not admit it under mypy. The tests run fine because mypy checks only `photos_finder`.
4. **Thumbnail cleanup is opt-in per `Database` instance.** `Database.__init__` gained a keyword argument `thumbnails_dir`, which defaults to `None`. With `None`, unreferenced thumbnails are silently not deleted. Only `run_scan` passes it. No other production code replaces matches today.

## Side effects and risks

- **Pruning deletes data by design (BR-001, accepted at checkpoint 1).** A scan run while an external drive under `scan_paths` is unplugged deletes that drive's rows and match thumbnails. They come back with a rescan. The first scan after upgrading also prunes rows whose files have already vanished. No schema migration is needed.
- **Pruning on Python 3.14 is less safe than intended.** `db._exists` treats a path as present when `Path.exists()` raises `PermissionError`. That is what Python 3.12 does, but Python 3.14 returns `False` instead. I checked this here: python3.12 raised `PermissionError` for a file inside a chmod-000 directory, and /opt/homebrew/bin/python3.14 returned `False`. `requires-python` is `>=3.12`, so on 3.14 a scan deletes the rows, matches and thumbnails for files in an untraversable directory, such as a TCC-protected macOS folder under a broad root. CI and the project venv both use 3.12, so nothing in this run exercises 3.14.
- **Behaviour users will see:**
  - matches for skipped or failed files disappear from `find`, the reports and the web UI;
  - match thumbnail files are now deleted from disk when no match references them;
  - the `scan` and `resume` output dict has a new `pruned` key, which matters to any script that parses it;
  - stray files in `reference/` no longer break setup;
  - a missing reference folder now gives the same "No reference images found" error as an empty one, and the reference store folder is no longer created before validation;
  - vanished paths and broken symlinks are no longer reported (see Deviations 1).
- **`duplicates` is inconsistent with the other match surfaces.** It still lists files that later became skipped or failed, because `duplicate_groups` has no status filter. This predates the CR and is outside BR-002's wording, but every other match surface now hides those files.
- **Performance:**
  - `prune_missing` loads every `media` row and stats every row under a root at the end of every scan, including files the walk has just stat'ed. On a large library or a network volume, a no-change `resume` roughly doubles its filesystem calls.
  - Each pruned row costs one SELECT and one DELETE. After a drive is unplugged, that can be thousands of queries.
- **Dependencies (dev extra only):**
  - added directly: `httpx` and `pytest-playwright`;
  - pulled in transitively: `playwright`, `greenlet`, `httpcore`, `python-slugify` and `text-unidecode`;
  - no runtime dependency changes.
- **Test environment:**
  - Running `pytest` now requires Chromium (`uv run python -m playwright install chromium`, about 150 MB). Without it, the browser tests fail on purpose instead of skipping.
  - CI time grows by roughly 1-2 minutes.
  - Starlette emits a deprecation warning about `httpx` from `TestClient`. It is harmless for now.
- **CI:** `mypy` and `pytest` are now invoked as `uv run python -m ...`, and CI fails below 75% total coverage. The real InsightFace code paths count against that total and are covered only by the opt-in `realmodel` test. The workflow was validated statically (TC-90) but has not been run on GitHub in this CR.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests | pass | `uv run python -m pytest -q`: 204 passed, 1 skipped (`tests/test_realmodel_smoke.py`, needs `PF_REAL_MODEL=1`), 1 warning. I re-ran it for this review and got the same result. |
| lint | pass | `uv run ruff check .`: all checks passed. |
| typecheck | pass | `uv run python -m mypy photos_finder`: no issues in 25 source files. |
| coverage | pass | Total 94.91% (895/943 lines). Changed lines 97.06% (66/68): scan.py 15/15, face_engine.py 5/5, web/app.py 3/3, db.py 43/45. The 2 uncovered lines are db.py:245-246, the `except OSError` warning when a thumbnail unlink fails. Rule applied: existing repo, total ≥ baseline (15.54%) and changed lines ≥ 80%. CI's separate 75% total floor is also met. |
| locked_tests | pass | No locked test file modified or deleted. The fix-round test is a new, unlocked file (`tests/test_scan_stat_permission.py`). |

## Critic findings

Round 0: the gate passed, but all three critics blocked on the same defect. Round 1: all three critics passed, with only minor and nit findings.

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | critic-correctness (r0) | scan.py:96: the stat-error branch called `Path.exists()`, which re-raises `PermissionError` on 3.12. One unreadable file aborted the whole scan, and its counters and pruning were lost. | Fixed in round 1. The vanished case is now decided from the caught exception (`isinstance(exc, (FileNotFoundError, NotADirectoryError))`) with no second stat. `PermissionError` and other `OSError`s go to the failed-row path. The new regression test, tests/test_scan_stat_permission.py, makes both `stat_path` and `Path.exists` raise for one file and asserts the row is `failed` with a `stat` error and the scan continues. It uses monkeypatching rather than a real chmod'ed directory so that it also works when run as root. |
| major | critic-design (r0) | Same defect as above. | Fixed in round 1 (same change). |
| major | critic-spec-fit (r0) | Same defect, reproduced with a chmod'ed directory. | Fixed in round 1 (same change and test). |
| minor | critic-correctness (r1) | `db._exists` relies on `Path.exists()` raising `PermissionError`, which Python 3.14 does not do, so pruning deletes rows for unreadable but present files. | Open. Confirmed in this review. See Follow-ups 1. |
| minor | critic-correctness (r1), critic-design (r1), critic-spec-fit (r0, r1) | Vanished paths, broken symlinks and a missing root are skipped with no error row and no log. Counters no longer reconcile, and the spec does not mention the change. | Open. Recorded under Deviations 1. See Follow-ups 2. |
| minor | critic-correctness (r1) | `engine_factory` is typed to the concrete `FaceEngine`, which excludes the fake. | Open. See Follow-ups 5. |
| minor | critic-design (r0, r1), critic-spec-fit (r0) | Two public prune methods, and the thumbnail list `run_scan` receives is discarded. | Open. The alias is required by a locked helper. See Follow-ups 3. |
| minor | critic-design (r0), critic-spec-fit (r1), critic-design (r1) | Pruning stats every row after every scan and runs per-row queries. | Open. See Follow-ups 4. |
| minor | critic-spec-fit (r1) | `duplicates` still lists files that became skipped or failed. | Open. Predates this CR. See Follow-ups 6. |
| nit | critic-correctness (r0), critic-spec-fit (r1) | `prune_missing_media` is a second public name. | Open (same as the two-prune-methods item). |
| nit | critic-design (r1) | The `isinstance` check inside `except OSError` could be its own `except (FileNotFoundError, NotADirectoryError)` clause. | Open. Style only. |

No findings were disputed.

## Unresolved / follow-ups

The run is ready. Nothing is failing. All open items are minor or nit:

1. **Make `_exists` independent of the Python version** (db.py:19). Call `os.stat` directly: a missing file is `FileNotFoundError` or `NotADirectoryError`, and any other `OSError` means present. Add a test that uses a real untraversable directory, or patches `os.stat`. Until then, only run on Python 3.12/3.13, or pin `requires-python` below 3.14. This is the one item with data-loss potential.
2. **Make vanished-path handling visible.** For example:
   - log a warning when a path or scan root is skipped as vanished;
   - record dangling symlinks (`path.is_symlink()`) as `failed`, as before;
   - or add a `vanished` counter.

   Alternatively, accept the current behaviour and note it in the CR record.
3. **Keep one prune entry point.** Do this the next time `tests/helpers/db_seed.py` is unlocked. Make `prune_missing` return the count only, and the alias go away or become private.
4. **Make pruning cheaper.**
   - Pass the set of paths the walk just stat'ed, so only rows the walk did not see are checked.
   - Iterate the cursor instead of calling `fetchall()`.
   - Batch the thumbnail SELECT and the row DELETEs.
5. **Type the engine seam with a `Protocol`** that has `detect` and `build_identity_embedding`. CR-4 will use this seam.
6. **Filter `duplicate_groups` by status** (`scan_status IN ('processed','matched')`). This fits CR-2, which reworks the viewer.
7. **Split the `except` clause** at scan.py:96 (nit).

Not verified in this run:
- the GitHub Actions workflow running on macos-14;
- the opt-in real-model smoke test (`PF_REAL_MODEL=1`).

Open items: 7.
