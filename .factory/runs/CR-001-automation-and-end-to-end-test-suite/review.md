# CR-001 review gate

- **Verdict:** ready
- **Fix rounds used:** 1 / 2 (this build pass). The previous pass escalated, and you gave two instructions at that checkpoint: treat broken symlinks as vanished, and check the indexed exact thumbnail path first. This pass did both. In round 0 the gate passed, but critic-correctness blocked on one major: pruning had become quadratic. Round 1 fixed it. In the final round the gate passes (223 passed, 1 skipped) and all three critics pass. Nothing at major or above is open. 13 minor, nit or optional items are listed under Unresolved.

## What was built

This CR adds an offline, deterministic test suite. Before it, the project had 3 test files and 15.54% line coverage on `photos_finder`. Now there are 30 test files plus shared helpers in `tests/helpers/`. They run 224 tests: 223 pass, and 1 opt-in real-model test is skipped. Coverage is 94.72%.

The suite covers config, scan and resume, the database, the markdown and HTML reports, the web UI and every CLI command the spec lists. It uses a fake face engine (`tests/helpers/fake_engine.py`) that reads "faces" from solid colour patches in generated images and MJPG `.avi` videos. So it needs no real photos, no InsightFace models and no network. Browser tests use Playwright with Chromium. They drive the static `results.html` over `file://`, and the live web UI under uvicorn on a free localhost port in a background thread.

Production code changed in five areas:
- **Engine seam.** `run_scan` and `prepare_identity` take an optional keyword `engine_factory`. When it is not given, they use a module-level `default_engine_factory`, looked up at call time. The seam is typed against a `@runtime_checkable` `FaceEngineLike` Protocol, and `MediaProcessor` uses the same type.
- **BR-001 pruning.** At the end of every scan, a row is deleted if its file is under a configured scan root and no longer exists. The number deleted is reported as `pruned`. A path counts as gone when `os.stat` raises `FileNotFoundError` or `NotADirectoryError`, and that includes a dangling symlink. Any other error, such as `PermissionError`, counts as present.
- **BR-002 match lifecycle.** Matches are cleared when a file becomes `skipped` or `failed`. `search_matches` returns only `processed` or `matched` media. A thumbnail file is deleted only when no match references it any more, and only if it is inside `thumbnails_dir`.
  - The reference check compares resolved locations, so a path stored relative or absolute, under `/tmp` or `/private/tmp`, still counts as the same file.
  - Each candidate is first checked with an indexed exact-path query (new index `idx_matches_thumbnail`).
  - Candidates without an exact hit share one scan of the stored thumbnail paths per call. Only rows whose file name matches a candidate are resolved.
- **BR-003 reference filtering.** In `reference/`, hidden files, folders and files that are not images are ignored. A missing or empty folder raises `No reference images found in <dir>`, and the CLI exits 1.
- **BR-004 escaping.** The web UI HTML-escapes every value it takes from the filesystem or the database.

When a path is missing at stat time, the scan logs a warning, counts it in a new `vanished` counter and skips it. It writes no media row and no `errors` row. A path missing at stat time is one that disappeared after the directory walk, or a broken symlink.

CI (`.github/workflows/ci.yml`) now installs Chromium and fails when total coverage is below 75%. `pyproject.toml` adds `httpx` and `pytest-playwright` to the dev extra and registers the `realmodel`, `browser` and `e2e` markers. `.factory/conventions.md` documents the fixtures and markers.

## Spec vs delivered

Test paths are under `tests/`. Every test listed passed in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1: the `engine_factory` result is used, and no real engine is built | `engine_factory` keyword on `prepare_identity` (scan.py:26-34) and `run_scan` (scan.py:47-80) | test_scan_engine_seam.py TC-01 to TC-04, TC-08 | delivered |
| AC-2: one module-level default, resolved at call time, used by the CLI | `default_engine_factory` (scan.py:21). The CLI already calls `run_scan`/`prepare_identity`, so it needed no change | TC-05, TC-06, TC-07 (one patch swaps the engine for `scan`, `resume` and `reindex`) | delivered |
| AC-3: a deleted file is pruned, `pruned == 1`, and `scan` prints it | `Database.prune_missing` (db.py:206), called at scan.py:187. The CLI prints the counters dict | test_scan_pruning.py TC-09, TC-10, TC-15 to TC-18, TC-21; test_database_lifecycle.py TC-11; test_prune_exists_check.py; test_thumbnail_prune_scans.py | delivered |
| AC-4: rows outside every scan root are kept | `is_relative_to(root)` filter in `prune_missing` (db.py:218) | TC-12, TC-13, TC-14 | delivered |
| AC-5: a truncated file becomes skipped, loses its matches and thumbnails, and drops out of search and the report | `replace_matches(media_id, [])` on the too-small branch (scan.py:120); status filter in `search_matches` (db.py:344) | test_scan_match_lifecycle.py TC-22 to TC-25, TC-38 | delivered |
| AC-6: a corrupt file or a stat error becomes failed with no matches, and the error is recorded | Processing failures clear matches through `replace_matches` (scan.py:155). Stat errors other than not-found go through `_record_stat_failure` (scan.py:192-205) | TC-26 to TC-29; test_scan_stat_permission.py; test_scan_vanished.py | partial, by your decision. Delivered for corrupt files and for `PermissionError` or other `OSError`. A path missing at stat time, including a broken symlink, is counted as `vanished` instead of `failed`, gets no row, and any existing row for it is pruned (Deviation 1) |
| AC-7: only unreferenced thumbnails are deleted, and nothing outside `thumbnails_dir` | `_delete_unreferenced_thumbnails` (db.py:239-270), `_thumbnail_referenced_exactly` (db.py:272), `_referenced_targets` (db.py:281) | TC-32 to TC-37; test_thumbnail_path_spelling.py (path-spelling case, plus a check that the exact query uses the index and resolves at most 2 paths); test_thumbnail_prune_scans.py | delivered |
| AC-8: a reference folder with junk still works | Extension, hidden-file and `is_file` filter (face_engine.py:196). The scan passes the configured image and RAW extensions | test_reference_filtering.py TC-39, TC-40, TC-43 | delivered |
| AC-9: with no usable references, the CLI prints the message and exits 1 | `ValueError("No reference images found in ...")` (face_engine.py:202), also raised for a missing folder | TC-41, TC-42, TC-20 | delivered |
| AC-10: a hostile file name is escaped in the web UI | `html.escape` on the path, name, media type and thumbnail name (web/app.py) | test_web_app.py TC-44 to TC-47; e2e/test_web_browser.py TC-56 | delivered |
| AC-11: `init-config` → `scan` → `report` pipeline, plus `stats`/`verify`/`find`/`duplicates`/`reclassify-noise` | tests only | e2e/test_pipeline.py TC-59 to TC-64; test_reports.py TC-55 | delivered |
| AC-12: incremental scan, mtime change, `--full-scan` and checkpoints | tests only | test_scan_incremental.py TC-66 to TC-69 | delivered |
| AC-13: web app through TestClient; `web` calls `uvicorn.run` | tests only | test_web_app.py TC-48 to TC-52; test_cli.py TC-53 | delivered |
| AC-14: `clean` removes the output dir only for `DELETE` | tests only | test_cli.py TC-57, TC-58 | delivered |
| AC-15: static report in Chromium (cards, search, type filter, thumbnails) | tests only | e2e/test_report_browser.py TC-70 to TC-72 | delivered |
| AC-16: live web UI in Chromium | live server in tests/helpers/browser.py | e2e/test_web_browser.py TC-73, TC-74 | delivered |
| AC-17: a missing Chromium fails with an install hint and is never skipped | `launch_chromium_or_fail` (tests/helpers/browser.py) | test_browser_guard.py TC-75, TC-76 | delivered |
| AC-18: no network except localhost, no models, no repo files; `realmodel` is opt-in | autouse guards in tests/conftest.py and tests/helpers/guards.py | test_test_policy.py TC-77 to TC-79, TC-81; test_realmodel_smoke.py TC-80 (skipped by default, not run in this gate) | delivered |
| AC-19: total coverage ≥75%, enforced in CI | 94.72% locally; `--cov-fail-under=75` in ci.yml | gate coverage check; TC-84 to TC-89 | delivered. TC-90 checks the workflow file, but the workflow has not run on GitHub |
| AC-20: CI steps and order on macos-14; dev dependencies, markers, lock file | ci.yml, pyproject.toml, uv.lock | test_project_config.py TC-90, TC-91 | delivered |
| AC-21: results do not depend on order or repetition; logging and cwd are restored | `cli_state_guard` / `cli_env` (tests/helpers/cli.py) | test_isolation.py TC-82, TC-83; e2e TC-65 | delivered |
| BR-001: pruning under scan roots, with no mounted-volume guard | as AC-3/AC-4; `_exists` (db.py:20) uses plain `os.stat` semantics | TC-09 to TC-21; test_prune_exists_check.py (a dangling symlink is pruned); test_scan_vanished.py | delivered |
| BR-002: matches only for processed or matched media; thumbnail cleanup only inside `thumbnails_dir` | as AC-5 to AC-7; `run_scan` opens `Database(..., thumbnails_dir=...)` (scan.py:67) | TC-22 to TC-38; test_reports.py TC-31; test_thumbnail_path_spelling.py | delivered, except for orphan thumbnails when a video fails partway (Unresolved 9) |
| BR-003: reference filtering and error | as AC-8/AC-9 | TC-39 to TC-43 | delivered |
| BR-004: HTML escaping in the web UI | as AC-10 | TC-44 to TC-47, TC-54, TC-56 | delivered |
| T1: dev tooling | pyproject.toml, uv.lock; Chromium installed locally | TC-91; browser tests pass | delivered |
| T2: engine seam | scan.py; `FaceEngineLike` (face_engine.py:34-35) | TC-01 to TC-08; test_engine_protocol.py | delivered |
| T3: reference filtering | face_engine.py, scan.py | TC-39 to TC-43 | delivered |
| T4: match lifecycle | db.py, scan.py, schema.py (new index) | TC-22 to TC-38; test_thumbnail_path_spelling.py; test_thumbnail_prune_scans.py | delivered (with the AC-6 narrowing above) |
| T5: pruning, plus a `pruned` counter in the CLI output | db.py, scan.py | TC-09 to TC-21 | delivered, as two public methods (Deviation 2) |
| T6: escaping | web/app.py | TC-44 to TC-47 | delivered |
| T7: CI | .github/workflows/ci.yml | TC-90 | delivered |
| T8: conventions | .factory/conventions.md (Tests section rewritten) | review of the diff | delivered |

## Deviations from spec

The implementation follows the chosen Option A. It differs from the spec in six ways.

1. **AC-6 is narrower: a path missing at stat time is `vanished`, not `failed`.** The spec was not amended. In `run_scan`, `except (FileNotFoundError, NotADirectoryError)` (scan.py:96-102) runs before the generic `except OSError`. Such a path is logged (`Skipping broken symlink <path>` or `Skipping vanished path <path>`) and counted in `vanished`. No media row or `errors` row is written. `_exists` returns False for a dangling symlink, so a row the file already had is pruned in the same scan. You asked for this at the last checkpoint ("dangling symlinks -> vanished"). Any other `OSError`, such as `PermissionError`, is still recorded as `failed` with a `stat` error, as AC-6 says, and is never pruned. The spec lists `pruned` as the only new output key, and its AC-6 text and edge-case table do not mention vanished paths or broken symlinks.
2. **There are two public prune methods.** T5 asked for one `Database` method that returns thumbnail paths. There are two:
   - `prune_missing(roots) -> (count, thumbnails)` (db.py:206), used by `run_scan`, which discards the thumbnail list;
   - `prune_missing_media(roots) -> thumbnails` (db.py:235), a one-line alias kept only because the locked helper `tests/helpers/db_seed.py:41` calls it.
3. **`FaceEngineLike` Protocol** (face_engine.py:35). The spec did not ask for it. It was added at an earlier checkpoint so that the seam type accepts the fake engine.
4. **Thumbnail cleanup is opt-in per `Database` instance.** `Database.__init__` gained `thumbnails_dir=None`, and when it is `None`, unreferenced thumbnails are left on disk. Only `run_scan` passes it. No other production code replaces matches today.
5. **Thumbnail references are compared by resolved location, not by the stored string.** This goes beyond the spec, and AC-7 needed it, because the same file can be stored under different spellings. Each candidate is first checked with an indexed exact query. Candidates that miss share one `SELECT DISTINCT thumbnail_path FROM matches WHERE thumbnail_path IS NOT NULL` per call, and only rows with a matching file name are resolved. This relies on thumbnail names being unique (`sha1(resolved media path)_<index>.jpg`). If two different files ever shared a name, the result would be a thumbnail kept that could have been deleted, never one deleted by mistake.
6. **New index `idx_matches_thumbnail ON matches(thumbnail_path)`** (schema.py:73). The spec says "no schema migration". The index is created with `CREATE INDEX IF NOT EXISTS` when the database is opened, so existing databases get it automatically and need no migration step. It is not yet listed in `docs/schema.md`.

## Side effects and risks

- **Pruning deletes data by design (BR-001, accepted at checkpoint 1).** If you scan while an external drive under `scan_paths` is unplugged, that drive's rows and match thumbnails are deleted, and a rescan brings them back. The first scan after upgrading also prunes rows whose files are already gone. Pruning cost was fixed in round 1. I re-ran the critic's benchmark on the final tree: N matched rows with one thumbnail each, half the files kept on disk.

  | Rows (pruned) | Round 0 (critic) | Final (my run) |
  |---------------|------------------|----------------|
  | 10,000 (5,000) | 22.7 s | 0.64 s |
  | 20,000 (10,000) | 85.2 s | 2.27 s |

  At 20k, profiling shows the time goes to `unlink` (0.81 s) and path resolves and root checks (about 0.7 s). That is per-file filesystem work, not repeated table scans. The new test `tests/test_thumbnail_prune_scans.py` asserts at most one thumbnail-table scan per `prune_missing` call.
- **`replace_matches` is still linear in table size when a thumbnail is dropped.** A file loses a thumbnail when it gets fewer faces, becomes too small or fails. Each such call does one full scan of `matches`, unless the candidate's exact path is still referenced. I measured `replace_matches(mid, [])` at 1.7 ms per call with about 5k matches and 5.7 ms with about 10k. critic-spec-fit measured 6.5 ms at 20k. A `--full-scan` where K files lose matches costs O(K x matches). This will matter after CR-4 forces a full rescan, or after `output_dir` changes spelling. It is not quadratic per call, and match counts for one identity are small today. Fix: store thumbnail paths in one canonical form (Unresolved 1).
- **A symlink loop in the thumbnails folder can abort a scan.** On Python 3.12, `Path.resolve()` raises `RuntimeError` for a symlink loop, not `OSError`; I confirmed this with the project interpreter. The three resolve calls in `_delete_unreferenced_thumbnails` and `_referenced_targets` (db.py:243, :253, :295) catch only `OSError`. A looped symlink in `thumbnails_dir`, or in a stored thumbnail path, would abort `replace_matches` or `prune_missing`, and with it the whole scan. That only happens if someone tampers with the output folder (Unresolved 2).
- **Broken symlinks are not reported as failures.** A dangling symlink under a scan root is only counted in `vanished` and logged as a warning. It does not appear in "Current failed media", `stats()['by_status']` or the `errors` table. If a matched file is replaced by a dangling symlink, its row and thumbnails are pruned in the next scan.
- **Unreadable files are not pruned.** `PermissionError` and other `OSError`s from `os.stat` count as present.
- **Behaviour users will see:**
  - matches for skipped or failed files disappear from `find`, the reports and the web UI;
  - match thumbnail files are deleted from disk once no match references them;
  - the `scan` and `resume` output gains two keys, `pruned` and `vanished`, which matters to any script that parses it;
  - vanished paths and broken symlinks are logged as warnings;
  - stray files in `reference/` no longer break setup, and a missing reference folder gives the same "No reference images found" error as an empty one.
- **Tiny files cost one extra write per scan.** The too-small branch runs before `needs_processing`, so every scan calls `replace_matches(media_id, [])` for every unchanged tiny file. That adds a SELECT, a DELETE and a second commit per file, on top of the upsert that was already there. On broad roots with many small icons this costs some time (Unresolved 4).
- **The counters do not always add up.** `seen == processed + skipped + failed + vanished` holds only when no file fails processing, because a failed file is counted in both `processed` and `failed`. This predates the CR, and locked tests assert it.
- **`duplicates` does not match the other surfaces.** `duplicate_groups` has no status filter, so it still lists files that later became skipped or failed. This predates the CR.
- **Pruning re-stats every row.** At the end of every scan, `prune_missing` loads every `media` row and stats each one under a root, including files the walk has just stat'ed. On a network volume, an unchanged `resume` makes roughly twice as many filesystem calls.
- **Dependencies (dev extra only):**
  - added directly: `httpx` and `pytest-playwright`;
  - pulled in transitively: `playwright`, `greenlet`, `httpcore`, `python-slugify` and `text-unidecode`;
  - runtime dependencies are unchanged.
- **Test environment:**
  - running `pytest` now needs Chromium (`uv run python -m playwright install chromium`, about 150 MB), and without it the browser tests fail on purpose;
  - CI takes roughly 1-2 minutes longer;
  - Starlette's `TestClient` emits a deprecation warning about `httpx`.
- **CI:**
  - CI fails below 75% total coverage, while `.factory/config.json` still says `min_total: 80`;
  - the real InsightFace code paths count toward the total but run only in the opt-in `realmodel` test;
  - mypy checks `photos_finder` but not `tests/`;
  - the workflow has not run on GitHub in this CR.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests | pass | `uv run python -m pytest -q`: 223 passed, 1 skipped, 1 warning. The skipped test is `tests/test_realmodel_smoke.py`, which needs `PF_REAL_MODEL=1`. The warning is the Starlette `httpx` deprecation. |
| lint | pass | `uv run ruff check .`: all checks passed. |
| typecheck | pass | `uv run python -m mypy photos_finder`: no issues in 25 source files. Tests are not type-checked. |
| coverage | pass | Rule applied: for an existing repo, total ≥ baseline (15.54%) and changed lines ≥ 80%. Total is 94.72% (932/984 lines). Changed lines are 94.69% (107/113): db.py 70/76, scan.py 23/23, face_engine.py 10/10, web/app.py 3/3, processor.py 1/1. The 6 uncovered lines are all error handlers in db.py: 259-260 (resolve or `is_file` fails on a candidate), 269-270 (unlink fails) and 296-297 (a stored path fails to resolve). CI's separate 75% total floor is also met. |
| locked_tests | pass | No locked test file was modified or deleted. Six test files outside the lock were added at checkpoint 3 and in this pass: `test_engine_protocol.py`, `test_prune_exists_check.py`, `test_scan_stat_permission.py`, `test_scan_vanished.py`, `test_thumbnail_path_spelling.py` and `test_thumbnail_prune_scans.py`. This pass changed `test_prune_exists_check.py`, where a dangling symlink is now pruned instead of kept, and `test_scan_vanished.py`, where a dangling symlink is now vanished instead of failed. Both changes follow your checkpoint decision. It also added the index test to `test_thumbnail_path_spelling.py` and created `test_thumbnail_prune_scans.py`. |

## Critic findings

**This build pass** (critics: critic-correctness, critic-design, critic-spec-fit).

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| major | critic-correctness (r0) | db.py:272: on a miss, which is exactly the delete case, the reference check ran a leading-wildcard `LIKE '%name'` query per candidate. That query cannot use the index, so `prune_missing` cost O(pruned x matches): 22.7 s at 10k rows, 85.2 s at 20k, about 35 min estimated for 50k of 100k. | **Fixed in round 1.** Candidates are checked with the indexed exact query, and the misses share one scan per call, filtered by file name. Regression test: `tests/test_thumbnail_prune_scans.py` (20 pruned, 20 kept, at most 1 scan statement). I re-measured on the final tree: 0.64 s at 10k and 2.27 s at 20k. |
| minor | critic-design (r0), critic-design (r1), critic-spec-fit (r1) | db.py:282: `replace_matches` that drops a thumbnail without an exact hit still scans the whole `matches` table once per call, which is O(K x matches) over a full rescan. | Open. Unresolved 1. The implementer raised the same concern. |
| minor | critic-correctness (r1) | db.py:253: a symlink loop makes `Path.resolve()` raise `RuntimeError`, which the `except OSError` handlers miss, so the scan aborts. | Open; I confirmed the behaviour. Unresolved 2. |
| nit | critic-correctness (r1) | db.py:259: a failed resolve is logged as "Could not delete thumbnail", the same message as a real unlink failure. | Open. Unresolved 3. |
| minor | critic-design (r0) | scan.py:120: the too-small branch calls `replace_matches(media_id, [])` for every unchanged tiny file on every scan, an extra commit each time. | Open. Unresolved 4. |
| nit | critic-design (r0) | db.py:277: `if stored == candidate` in the fallback loop could never be true. | Resolved in round 1. The loop was rewritten as `_referenced_targets`, and the check is gone. |
| minor | critic-spec-fit (r0, r1) | scan.py:96: the `vanished` counter and the narrower AC-6 are not in the approved spec or in docs/business-rules.md. | Open. For the scribe stage: Unresolved 5. |
| minor | critic-spec-fit (r1) | docs/schema.md:5: the new `idx_matches_thumbnail` is not documented. | Open. For the scribe stage: Unresolved 6. |
| minor / nit | critic-spec-fit (r0, r1), critic-design (r1) | db.py:235: two public prune methods; `run_scan` discards the thumbnail list. | Open, deferred until `tests/helpers/db_seed.py` is next unlocked. Unresolved 7. |

**Earlier build passes** (carried over from the previous reviews).

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | critic-correctness (pass 1) | scan.py: the stat-error branch called `Path.exists()`, which re-raises `PermissionError` on Python 3.12, so one unreadable file aborted the scan. | Fixed in pass 1. Regression test: tests/test_scan_stat_permission.py. |
| major | critic-design, critic-spec-fit (pass 1) | The same defect. | Fixed in pass 1. |
| major | critic-correctness (pass 3) | db.py: cleanup deleted a still-referenced thumbnail when the old row stored it under a different path spelling, breaking AC-7. | Fixed in pass 3 by comparing resolved locations. Test: tests/test_thumbnail_path_spelling.py. |
| major | all three critics (pass 3) | The resolved-location fix resolved every match path on each `replace_matches` call, which made a `--full-scan` quadratic (220.9 ms per call at 10k). | Fixed in pass 3 with narrowing queries, then replaced in this pass by the exact-plus-batched check. An exact-path test now asserts at most 2 resolves. |
| major | critic-correctness (pass 3) | A dangling symlink's `failed` row was never pruned once its target came back as a directory, so it stayed in "Current failed media" for good. | Resolved in this pass by your instruction: dangling symlinks are vanished and never get a row. Test: `test_dangling_directory_symlink_whose_target_returns_leaves_no_stale_row`. |
| minor | critic-correctness (pass 3) | A persistent dangling symlink added one `errors` row on every scan. | Resolved for dangling symlinks (no `errors` row; asserted in test_scan_vanished.py). Still open for persistent `PermissionError` paths: Unresolved 8. |
| minor | critic-correctness (pass 3) | processor.py:139: a video that fails partway leaves orphan thumbnails. | Open. Unresolved 9. |
| minor | critic-spec-fit (pass 3) | db.py:216: pruning re-stats every row and runs a SELECT and a DELETE per row. | Open. Unresolved 10. |
| minor | critic-design (pass 3) | tests/test_engine_protocol.py: the reflection helper is more machinery than needed. | Open, optional. Unresolved 11. |
| minor | critic-design (pass 1) | `duplicate_groups` has no status filter. | Open; this predates the CR. Unresolved 12. |
| minor / nit | several (passes 1-3) | `_exists` depended on the Python version and swallowed `PermissionError` through `lexists`; vanished paths were skipped silently; `engine_factory` was typed to the concrete class; the Protocol test checked nothing at runtime; the permission test patched the wrong function. | All fixed in earlier passes or in this one (`lexists` removed). |

## Unresolved / follow-ups

The run is `ready`: the gate passes and no finding at major or above is open. None of the items below blocks this CR.

1. **Make the exact thumbnail check authoritative (minor, before or with CR-4).** Store `thumbnail_path` in one canonical form at write time, for example `str(thumb.resolve())` in processor.py or `scan.py:166`. Then run the file-name scan only for rows written before the change, or drop it. That removes the O(matches) scan from `replace_matches`.
2. **Catch `RuntimeError` at the resolve sites (minor).** Catch `(OSError, RuntimeError)` at db.py:243, :253 and :295, or use a small helper that returns None, and keep the file when it fails.
3. **Fix the log message (nit).** At db.py:260, log "Could not check thumbnail" and keep "Could not delete" for real unlink failures.
4. **Skip the redundant clear for tiny files (minor).** Call `replace_matches` on the too-small branch only when the row was not already `skipped`.
5. **Amend the spec and business rules (minor, scribe stage).** Record the AC-6 narrowing: a path missing at stat time, including a broken symlink, is counted as `vanished`, gets no row, and is pruned. Add the `vanished` key in spec sections 5, 6 and 10 and in docs/business-rules.md.
6. **Document `idx_matches_thumbnail` in docs/schema.md (minor, scribe stage).**
7. **Keep one prune entry point (minor).** When `tests/helpers/db_seed.py` is next unlocked, keep `prune_missing` and drop or privatise `prune_missing_media`.
8. **Errors table grows for persistent `PermissionError` paths (minor, CR-3).** Each scan adds a `stat` error row. Skip `add_error` when the row is already `failed` with the same message.
9. **Orphan thumbnails when a video fails partway (minor, CR-3).** Delete the thumbnails written during a failed `_process_video`/`_process_image`.
10. **Cheaper pruning (minor, CR-3).** Reuse the stats the walk already made, iterate the cursor instead of calling `fetchall()`, and batch the DELETEs.
11. **Simplify the Protocol test (optional).** Add `tests/` to the mypy step and replace the reflection helper with typed assignments.
12. **Filter `duplicate_groups` by status (minor, CR-2).** Add `scan_status IN ('processed','matched')`. This predates the CR.
13. **Reconcile the coverage floor (config).** `.factory/config.json` has `coverage.min_total: 80`, while the spec and CI use 75%. Today's 94.72% meets both.

Not verified in this run:
- the GitHub Actions workflow on macos-14;
- the opt-in real-model smoke test (`PF_REAL_MODEL=1`).

Open items: 13, all minor, nit, optional or config. None is a blocker or a major.
