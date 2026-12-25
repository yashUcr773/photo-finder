# CR-001 review gate

- **Verdict:** escalated
- **Fix rounds used:** 2 / 2 in this build pass, the third. At checkpoint 3 (round 2) you asked for two changes: stop the dangling-symlink prune loop, and give the Protocol test real checks. This pass did both. The gate passes. However, one major critic finding was raised in the last round and is still open, and no fix rounds are left. The first two build passes ended `ready`, and their history is summarised under "Critic findings".

## What was built

This CR adds an offline, deterministic test suite. Before it, the project had 3 test files and 15.54% line coverage on `photos_finder`. Now 29 test files plus shared helpers run 220 tests: 219 pass, and 1 opt-in real-model test is skipped. Coverage is 94.87%. The suite covers config, scan and resume, the database, the markdown and HTML reports, the web UI and every listed CLI command. It uses a fake face engine (`tests/helpers/fake_engine.py`) that reads "faces" from solid colour patches in generated images and MJPG `.avi` videos, so it needs no real photos, no InsightFace models and no network. Browser tests use Playwright with Chromium. They drive the static `results.html` over `file://` and the live web UI, which runs under uvicorn on a free localhost port in a background thread.

Production code changed in five areas:
- **Engine seam.** `run_scan` and `prepare_identity` take an optional `engine_factory`. By default they use a module-level `default_engine_factory` in `photos_finder/scanner/scan.py`, which is looked up at call time. The seam is typed against a `FaceEngineLike` Protocol (`detect`, `build_identity_embedding`), which is now `@runtime_checkable`. `MediaProcessor` uses the same type.
- **BR-001 pruning.** At the end of every scan, rows for files that are gone from under the configured scan roots are deleted, and the number is reported as `pruned`. A path counts as gone only if `os.stat` raises `FileNotFoundError` or `NotADirectoryError` and `os.path.lexists` is also false. So a dangling symlink counts as present. Any other error, such as `PermissionError`, also counts as present.
- **BR-002 match lifecycle.** Matches are cleared when a file becomes `skipped` or `failed`. `search_matches` returns only `processed` or `matched` media. A thumbnail file is deleted only once no match references it, and only if it is inside `thumbnails_dir`. A thumbnail counts as referenced if any match row points to the same file, even when the row spells the path differently (relative vs absolute `output_dir`, `/tmp` vs `/private/tmp`, symlinked prefixes). This last part is new in this pass.
- **BR-003 reference filtering.** Hidden files, folders and files that are not images are ignored in `reference/`. A missing or empty folder raises `No reference images found in <dir>`.
- **BR-004 escaping.** The web UI HTML-escapes every value it takes from the filesystem or the database.

Earlier checkpoint-3 changes are still in place. A path that disappears between listing and stat is logged, counted in a `vanished` counter and skipped. A dangling symlink is recorded as `failed`.

CI (`.github/workflows/ci.yml`) now installs Chromium and fails when total coverage is below 75%. `pyproject.toml` adds `httpx` and `pytest-playwright` to the dev extra and registers the `realmodel`, `browser` and `e2e` markers. `.factory/conventions.md` documents the fixtures and markers.

## Spec vs delivered

Test paths are under `tests/` unless noted. Every test listed passed in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 `engine_factory` result is used, and no real engine is built | `engine_factory` keyword on `prepare_identity` and `run_scan` (scan.py:26-50, :80) | test_scan_engine_seam.py TC-01 to TC-04, TC-08a/b | delivered |
| AC-2 one module-level default, resolved at call time, used by the CLI | `default_engine_factory` (scan.py:21). The CLI already calls `run_scan`/`prepare_identity`, so it needed no change | TC-05, TC-06a/b, TC-07 (one patch swaps `scan`, `resume` and `reindex`) | delivered |
| AC-3 a deleted file is pruned, `pruned == 1`, and `scan` prints it | `Database.prune_missing` (db.py:206), called at scan.py:189. The CLI prints the counters dict | test_scan_pruning.py TC-09, TC-10, TC-15 to TC-18, TC-21; test_database_lifecycle.py TC-11a/b; test_prune_exists_check.py | delivered |
| AC-4 rows outside every scan root are kept | `is_relative_to(root)` filter in `prune_missing` | TC-12, TC-13, TC-14 | delivered |
| AC-5 a truncated file becomes skipped, loses its matches and thumbnails, and leaves search and the report | `replace_matches(media_id, [])` on the too-small branch; status filter in `search_matches` | test_scan_match_lifecycle.py TC-22 to TC-25, TC-38 | delivered |
| AC-6 a corrupt file or stat error becomes failed with no matches, and the error is recorded | `_record_stat_failure` (scan.py:194-207) for stat errors; the processing path clears matches on failure | TC-26a/b, TC-27, TC-28, TC-29; test_scan_stat_permission.py; test_scan_vanished.py | partial. Delivered for corrupt files, `PermissionError` and dangling symlinks (whose `failed` row now persists). Narrowed for a plain path that is missing at stat time: it is counted as `vanished` and gets no row (Deviations 1). **Open major:** after a dangling symlink's target comes back as a directory or a non-media file, its `failed` row is never cleared (see Unresolved 1) |
| AC-7 only unreferenced thumbnails are deleted, and nothing outside `thumbnails_dir` | `_delete_unreferenced_thumbnails` and `_thumbnail_referenced` (db.py:238-279). References are matched by resolved location | TC-32 to TC-37; test_thumbnail_path_spelling.py (new in this pass) | delivered |
| AC-8 a reference folder with junk still works | extension, hidden-file and `is_file` filter in face_engine.py. The scan passes the configured image and RAW extensions | test_reference_filtering.py TC-39, TC-40, TC-43 | delivered |
| AC-9 no usable references: the CLI prints the message and exits 1 | `ValueError("No reference images found in ...")`, also raised for a missing folder | TC-41, TC-42, TC-20 | delivered |
| AC-10 a hostile file name is escaped in the web UI | `html.escape` on the path, name, media type and thumbnail name (web/app.py) | test_web_app.py TC-44a/b, TC-45a/b, TC-46, TC-47; e2e/test_web_browser.py TC-56 | delivered |
| AC-11 `init-config` → `scan` → `report` pipeline, plus `stats`/`verify`/`find`/`duplicates`/`reclassify-noise` | tests only | e2e/test_pipeline.py TC-59, TC-60a-e, TC-61 to TC-64; test_reports.py TC-55 | delivered |
| AC-12 incremental scans, an mtime change, `--full-scan` and checkpoints | tests only | test_scan_incremental.py TC-66 to TC-69b | delivered |
| AC-13 web app through TestClient; `web` calls `uvicorn.run` | tests only | test_web_app.py TC-48 to TC-52; test_cli.py TC-53 | delivered |
| AC-14 `clean` removes output only for `DELETE` | tests only | test_cli.py TC-57, TC-58a/b | delivered |
| AC-15 static report in Chromium: cards, search, type filter, thumbnails | tests only | e2e/test_report_browser.py TC-70, TC-71, TC-72 | delivered |
| AC-16 live web UI in Chromium | live server in tests/helpers/browser.py | e2e/test_web_browser.py TC-73, TC-74 | delivered |
| AC-17 missing Chromium fails with an install hint and is never skipped | `launch_chromium_or_fail` (tests/helpers/browser.py) | test_browser_guard.py TC-75, TC-76 | delivered |
| AC-18 no network except localhost, no models, no repo files; `realmodel` is opt-in | autouse guards in tests/conftest.py and tests/helpers/guards.py | test_test_policy.py TC-77a/b, TC-78, TC-79, TC-81; test_realmodel_smoke.py TC-80 (skipped by default, not run in this gate) | delivered |
| AC-19 total coverage ≥75%, enforced in CI | 94.87% locally; `--cov-fail-under=75` in ci.yml | gate coverage check; TC-84 to TC-89 | delivered (TC-90 checked the CI workflow statically, but it has not run on GitHub) |
| AC-20 CI steps and order on macos-14; dev deps, markers, lock file | ci.yml, pyproject.toml, uv.lock | test_project_config.py TC-90a/b, TC-91a/b/c | delivered |
| AC-21 independent of order and repetition; logging and cwd restored | `cli_state_guard` / `cli_env` (tests/helpers/cli.py) | test_isolation.py TC-82, TC-83; e2e TC-65 | delivered |
| BR-001 pruning under scan roots, no mounted-volume guard | as AC-3/AC-4; `_exists` (db.py:20) | TC-09 to TC-21; test_prune_exists_check.py (now includes a dangling-symlink case) | delivered |
| BR-002 matches only for processed/matched media; thumbnail cleanup only inside `thumbnails_dir` | as AC-5 to AC-7; `run_scan` passes `Database(..., thumbnails_dir=...)` | TC-22 to TC-38; test_reports.py TC-31; test_thumbnail_path_spelling.py | partial (same AC-6 issue; also orphan thumbnails when a video fails partway, Unresolved 4) |
| BR-003 reference filtering and error | as AC-8/AC-9 | TC-39 to TC-43 | delivered |
| BR-004 HTML escaping in the web UI | as AC-10 | TC-44 to TC-47, TC-54, TC-56 | delivered |
| T1 dev tooling | pyproject.toml, uv.lock; Chromium installed locally | TC-91a/b/c; browser tests pass | delivered |
| T2 engine seam | scan.py; `FaceEngineLike` (face_engine.py:35, `@runtime_checkable`) | TC-01 to TC-08; test_engine_protocol.py (`isinstance`/`issubclass` plus signature comparison) | delivered |
| T3 reference filtering | face_engine.py, scan.py | TC-39 to TC-43 | delivered |
| T4 match lifecycle | db.py, scan.py | TC-22 to TC-38, test_thumbnail_path_spelling.py | delivered (with the AC-6 issue above) |
| T5 pruning plus a `pruned` counter in the CLI output | db.py, scan.py | TC-09 to TC-21 | delivered (as two public methods, see Deviations 2) |
| T6 escaping | web/app.py | TC-44 to TC-47 | delivered |
| T7 CI | .github/workflows/ci.yml | TC-90a/b | delivered |
| T8 conventions | .factory/conventions.md (Tests section rewritten) | review of the diff | delivered |

## Deviations from spec

The implementation follows Option A. It differs from the spec in five ways.

1. **Stat errors that mean "not there" are handled separately. AC-6 is narrower, and the spec was not amended.** In `run_scan`, `except (FileNotFoundError, NotADirectoryError)` (scan.py:96-104) runs before the generic `except OSError`:
   - **Plain path, not a symlink.** It is logged with `Skipping vanished path` and counted in a new `vanished` counter. No media row or `errors` row is written. Pruning still removes any row the path already had.
   - **Dangling symlink.** It is recorded as `failed` with a `stat` error. Because `db._exists` now uses `os.path.lexists`, the row persists across scans, and it is pruned only once the link itself is deleted (tests/test_scan_vanished.py). You chose this at checkpoint 3 round 2, and it brings a new problem: see Unresolved 1.
   - **Any other `OSError`**, such as `PermissionError`, is recorded as `failed` with a `stat` error, as AC-6 says.

   The spec mentions only `pruned` as a new key. You requested `vanished` at checkpoint 3. The spec's AC-6 text and its edge-case table still say nothing about vanished paths or dangling symlinks.
2. **Two public prune methods.** T5 asked for one `Database` method that returns thumbnail paths. There are two:
   - `prune_missing(roots) -> (count, thumbnails)` (db.py:206), used by `run_scan`;
   - `prune_missing_media(roots) -> thumbnails` (db.py:235), a one-line alias that exists only because the locked helper `tests/helpers/db_seed.py:41` calls it.
3. **`FaceEngineLike` Protocol** (face_engine.py:35). The spec did not ask for it. It was added at checkpoint 3 so that the seam type accepts the fake engine, and it is now `@runtime_checkable`.
4. **Thumbnail cleanup is opt-in per `Database` instance.** `Database.__init__` gained `thumbnails_dir=None`. When it is `None`, unreferenced thumbnails are left on disk. Only `run_scan` passes it, and no other production code replaces matches today.
5. **Thumbnail references are matched by resolved location, not by the stored string.** This goes beyond what the spec says, and it was needed for AC-7. For each candidate thumbnail, `_thumbnail_referenced` (db.py:262) selects the rows whose `thumbnail_path` equals the candidate or ends with the candidate's file name (`LIKE '%<name>'`, escaped). It resolves only those rows and keeps the file if any of them resolves to the same target. This relies on thumbnail names being unique (`sha1(resolved media path)_<index>.jpg`). If that assumption fails, the result is a file that is kept when it could have gone, never a file deleted by mistake.

## Side effects and risks

- **Stale `failed` rows for dangling symlinks (OPEN MAJOR, see Unresolved 1).** A dangling symlink under a scan root gets a `failed`/`unknown` row. Suppose its target later comes back as a directory (for example `root/External -> /Volumes/drive` when the drive is plugged in again) or as a file that is not media. The walk then never upserts that path again, and `_exists` sees it exists, so the row stays `failed` forever:
  - it is counted in "Current failed media" in the report (reports/generator.py:22-40);
  - it is counted in `stats()['by_status']`.

  The row only clears if the symlink itself is deleted. I reproduced this with the critic's probe (`/private/tmp/claude-501/s/849895374610/scratchpad/probe_stale.py`). On all three scans, `External` and `notes.txt` stayed `failed` and `pruned` was 0. No media or match data is lost. Before round 2 the opposite happened: the row was pruned in the same scan that wrote it, and `pruned` went up on every scan.
- **The errors table grows for a persistent dangling symlink.** Each `scan`/`resume` adds one `stat` row to `errors` for every dangling link. `PermissionError` paths have always behaved the same way.
- **Pruning deletes data by design (BR-001, accepted at checkpoint 1).** If you scan while an external drive under `scan_paths` is unplugged, that drive's rows and match thumbnails are deleted. A rescan brings them back. The first scan after upgrading also prunes rows whose files are already gone. No schema migration is needed.
- **Unreadable files are not pruned.** `PermissionError` and other `OSError`s from `os.stat` count as present. There is one small hole. If `os.stat` raises `FileNotFoundError` and the follow-up `os.path.lexists` then fails with a permission error, `lexists` returns False and the row is pruned. This needs permissions to change between the two calls (critic-design r0, minor).
- **Behaviour users will see:**
  - matches for skipped or failed files disappear from `find`, the reports and the web UI;
  - match thumbnail files are deleted from disk once no match references them;
  - the `scan` and `resume` output dict has two new keys, `pruned` and `vanished`, which matters to any script that parses it;
  - vanished paths are logged as warnings;
  - stray files in `reference/` no longer break setup;
  - a missing reference folder now gives the same "No reference images found" error as an empty one.
- **The counters do not always add up.** `seen == processed + skipped + failed + vanished` holds only when no detector fails. A file whose processing fails is counted in both `processed` and `failed`. This predates the CR, and locked tests assert it.
- **`duplicates` does not match the other match surfaces.** `duplicate_groups` has no status filter, so it still lists files that later became skipped or failed. This predates the CR.
- **Performance of the thumbnail reference check.** Round 1 introduced a quadratic slowdown: 41.9 ms per `replace_matches` at 2,000 matches and 220.9 ms at 10,000 (critic benchmark). Round 2 fixed it. The implementer did not re-measure, so I re-ran the critic's benchmark, changed so that it writes the thumbnail files (`/private/tmp/claude-501/s/849895374610/scratchpad/bench2.py`). Per `replace_matches` call, the version before round 1 (HEAD) measured 0.9 ms at 2,000 matches and 4.6 ms at 10,000. The current version measured 1.0 ms and 5.1 ms. That cost still grows linearly with the size of `matches`, because `= ? OR LIKE '%name'` cannot use an index. So a `--full-scan` still costs O(matched files × matches) row comparisons. That is about 50 s of extra work at 10,000 matched files, and by extrapolation about 20 minutes at 50,000. The code on master did no such check, so this is new cost compared with master. No test guards against the quadratic regression coming back.
- **Pruning cost** (not measured). `prune_missing` loads every `media` row with `fetchall()` and stats every row under a root at the end of every scan, including files the walk has just stat'ed. On a network volume, a `resume` with no changes makes roughly twice as many filesystem calls. Each pruned row costs one SELECT and one DELETE.
- **Dependencies (dev extra only):**
  - added directly: `httpx` and `pytest-playwright`;
  - pulled in transitively: `playwright`, `greenlet`, `httpcore`, `python-slugify` and `text-unidecode`;
  - runtime dependencies are unchanged.
- **Test environment:**
  - Running `pytest` now needs Chromium (`uv run python -m playwright install chromium`, about 150 MB). Without it, the browser tests fail on purpose.
  - CI takes roughly 1-2 minutes longer.
  - Starlette's `TestClient` emits a deprecation warning about `httpx`.
- **CI:**
  - CI fails below 75% total coverage.
  - The real InsightFace code paths count toward that total but are exercised only by the opt-in `realmodel` test.
  - mypy runs only on `photos_finder`, not on `tests/`.
  - The workflow has not run on GitHub in this CR.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests | pass | `uv run python -m pytest -q`: 219 passed, 1 skipped (`tests/test_realmodel_smoke.py`, which needs `PF_REAL_MODEL=1`), 1 warning (the Starlette `httpx` deprecation). |
| lint | pass | `uv run ruff check .`: all checks passed. |
| typecheck | pass | `uv run python -m mypy photos_finder`: no issues in 25 source files. Tests are not type-checked. |
| coverage | pass | Total: 94.87% (925/975 lines). Changed lines: 96.15% (100/104), split as db.py 62/66, scan.py 24/24, face_engine.py 10/10, web/app.py 3/3 and processor.py 1/1. The 4 uncovered lines are the `except OSError` branches in db.py: lines 258-259 log a failed thumbnail unlink, and lines 277-278 skip a stored path that fails to resolve. Rule applied: for an existing repo, total ≥ baseline (15.54%) and changed lines ≥ 80%. CI's separate 75% total floor is also met. |
| locked_tests | pass | No locked test file was modified or deleted. The checkpoint-3 test files are new and unlocked: `tests/test_prune_exists_check.py`, `tests/test_scan_vanished.py`, `tests/test_scan_stat_permission.py`, `tests/test_engine_protocol.py` and, in this pass, `tests/test_thumbnail_path_spelling.py`. |

No gate check is failing. The run is escalated because a critic finding is open. That finding points at the code (the prune policy in `db._exists` / `prune_missing` and `run_scan`), not at a locked test. No locked test covers this sequence. The unlocked `tests/test_scan_vanished.py` checks that the row persists, but it never checks what happens when the target comes back.

## Critic findings

**This build pass (third).** It implemented your checkpoint-3 round-2 request.

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| major | critic-correctness (r0) | db.py:246: cleanup deleted a freshly written, still-referenced thumbnail when the old row stored the same file under a different path spelling (relative vs absolute `output_dir`, `/tmp` vs `/private/tmp`). The match then pointed at a missing file, and AC-7 was broken. | Fixed in round 1: references are now compared by resolved location. The regression test is tests/test_thumbnail_path_spelling.py. |
| major | critic-correctness, critic-design, critic-spec-fit (r1) | db.py:249: the round-1 fix resolved every match's thumbnail path on each `replace_matches` call, which made a `--full-scan` quadratic. Benchmarks: 220.9 ms per call at 10k matches, and 324 s vs 7.6 s for a 4k-file rescan. | Fixed in round 2. Each candidate gets a narrowing SQL query (exact match or file-name suffix), and only the returned rows are resolved. I re-measured: 5.1 ms per call at 10k matches, the same as before round 1 (4.6 ms). The suggested regression test that counts `Path.resolve` calls was not added (the implementer disputed it as out of scope for the round), so nothing guards against this coming back. |
| **major (open)** | critic-correctness (r2) | db.py:30: once a dangling symlink's target comes back as a directory or a non-media file, its `failed` stat row is never pruned. It stays in "Current failed media" and in `by_status` permanently. I reproduced it with the critic's probe. | **Not fixed. No fix rounds remained.** See Unresolved 1. |
| minor | critic-correctness (r2) | scan.py:207: a persistent dangling symlink adds one `errors` row on every scan, and no test asserts it. | Open. Unresolved 2. |
| minor | critic-correctness (r1) | processor.py:139: a video that fails partway leaves orphan thumbnails for the frames it already processed. No match references them and they are never deleted, which runs against the aim of BR-002. | Open. Unresolved 4. |
| minor | critic-design (r2), critic-spec-fit (r2), critic-spec-fit (r0) | db.py:265: `= ? OR LIKE '%name'` scans the whole `matches` table for every candidate. An index on `thumbnail_path` would not help this query. Suggested fixes: short-circuit with an indexed equality query, or store thumbnail paths in resolved form. | Open. Unresolved 5. |
| minor | critic-design (r0) | db.py:20: `_exists` could be a single `os.lstat` call with the same results. The current `lexists` fallback swallows `PermissionError` and treats it as gone. | Open. Unresolved 6. |
| minor | critic-spec-fit (r0) | db.py:235: two public prune methods; `run_scan` discards the thumbnail list it gets back. | Open. Unresolved 7. |
| minor | critic-spec-fit (r0) | db.py:216: pruning re-stats every row on every scan and runs per-row SELECT/DELETE. | Open. Unresolved 8. |
| minor | critic-spec-fit (r0) | scan.py:96: the `vanished` counter and the narrower AC-6 are not in the approved spec. | Open. Unresolved 9. |
| minor | critic-design (r2) | tests/test_engine_protocol.py:20: the MRO-walking signature helper is more machinery than the check needs. Running mypy on the tests would do the same job. | Open, optional. Unresolved 10. |

**Earlier build passes (from the previous reviews).**

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | critic-correctness (pass 1, r0) | scan.py: the stat-error branch called `Path.exists()`, which re-raises `PermissionError` on Python 3.12. One unreadable file aborted the whole scan. | Fixed in pass 1, round 1. Regression test: tests/test_scan_stat_permission.py. |
| major | critic-design, critic-spec-fit (pass 1, r0) | The same defect. | Fixed in pass 1, round 1. |
| minor | all three (pass 2) | A dangling symlink's `failed` row was written and then pruned in the same scan, so `pruned` went up on every scan. | Fixed in this pass at your request (`os.path.lexists`). The fix caused the open major above. |
| minor | critic-correctness, critic-spec-fit (pass 2) | The Protocol conformance test checked nothing meaningful at runtime. | Fixed in this pass: `@runtime_checkable`, `isinstance`/`issubclass` and signature comparison. |
| nit | critic-spec-fit (pass 2) | tests/test_scan_stat_permission.py patched `Path.exists`, which the code no longer calls. | Fixed in this pass: it now patches `os.stat` and asserts `pruned == 0`. |
| minor | several (passes 1-2) | `db._exists` depended on the Python version; vanished paths were skipped silently; `engine_factory` was typed to the concrete class; an `isinstance` check sat inside `except`. | Fixed in pass 2. |
| minor | critic-design (pass 1) | `duplicate_groups` has no status filter. | Open (predates the CR). Unresolved 11. |

## Unresolved / follow-ups

**Why this run is escalated.** The gate passes, but critic-correctness reported a major in the last fix round. The fix-round budget is used up, so it was not addressed.

1. **OPEN MAJOR: stale `failed` rows for dangling symlinks whose target returns.** The evidence points at the code: `_exists` returns `lexists()` (db.py:30), and `prune_missing` (db.py:206) has no rule for rows that no longer fail stat. No test is at fault. It only affects libraries with broken symlinks whose target later comes back as a directory or a non-media file. No media or match data is lost. The effect is a permanently inflated failed count until the link is deleted. Your options:
   - **(a) Approve as is** and track this as a follow-up. The behaviour you asked for at checkpoint 3 (the row persists while the link is dangling) works and is tested. Only the case where the target comes back is wrong.
   - **(b) Request one more fix round** (recommended, small). `run_scan` passes `prune_missing` the set of paths it recorded through `_record_stat_failure` in this scan. Any other `failed`/`unknown` stat row under the roots is then dropped, and so is a row whose path is now a directory. Add a scan-level test for this sequence: dangling dir symlink → scan → target restored → scan → row gone and `pruned == 1`. Unresolved 2 could be fixed in the same round.
   - **(c) Revert to the pass-2 behaviour**, where the failed row is pruned in the same scan. This brings back the noisy `pruned`/errors counts on every scan.
2. **Errors-table growth for persistent dangling links (minor).** Skip `add_error` when the row is already `failed` with the same message, or assert the per-scan growth in `tests/test_scan_vanished.py` so it is deliberate.
3. **No regression test for thumbnail-check performance.** Add a test that patches `Path.resolve` to count calls, seeds many unrelated matches and asserts the count stays small.
4. **Orphan thumbnails when a video fails partway (minor).** Delete the thumbnails written during a failed `_process_video`/`_process_image` in its `except` branch, or pass them to `_delete_unreferenced_thumbnails` as extra candidates.
5. **Thumbnail reference query cost (minor).** Previously slated for CR-3. First run an indexed equality query (`SELECT 1 ... WHERE thumbnail_path = ? LIMIT 1`, with `CREATE INDEX IF NOT EXISTS idx_matches_thumbnail ON matches(thumbnail_path)`), and fall back to the LIKE and resolve only on a miss. Another option is to store thumbnail paths in resolved form. An index on its own does not help the current query.
6. **`_exists` as a single `os.lstat` (minor).** This makes one syscall per row and closes the hole where `PermissionError` counts as gone.
7. **One prune entry point (minor).** Previously slated for CR-3. When `tests/helpers/db_seed.py` is next unlocked, keep `prune_missing` and drop or privatise the alias.
8. **Cheaper pruning (minor).** Previously slated for CR-3. Pass in the paths the walk has just stat'ed, iterate the cursor instead of calling `fetchall()`, and batch the DELETEs.
9. **Amend the spec (minor).** Record the AC-6 narrowing (vanished path: counted, no row), the dangling-symlink behaviour and the `vanished` key in sections 5, 6 and 10.
10. **Simplify the Protocol test (optional).** Add `tests/test_engine_protocol.py` (or `tests/helpers`) to the mypy step and replace the reflection helper with typed assignments.
11. **Filter `duplicate_groups` by status (minor, CR-2).** Add `scan_status IN ('processed','matched')`. This predates the CR.

Not verified in this run:
- the GitHub Actions workflow on macos-14;
- the opt-in real-model smoke test (`PF_REAL_MODEL=1`).

Open items: 11. One is a major (item 1) and the reason for the escalation. The other ten are minors or optional, and none of them blocks approval on its own.
