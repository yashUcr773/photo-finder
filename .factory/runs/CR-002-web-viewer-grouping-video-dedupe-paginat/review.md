# CR-002 review gate

- **Verdict:** escalated
- **Fix rounds used:** 2 / 2

**In short:** the feature is built and 410 of 411 runnable tests pass. One test fails, and it was locked before implementation: `test_cr2_tc76_failed_and_skipped_rows_never_join_a_duplicate_group` (tests/test_database.py:165). It cannot pass with any implementation. It looks for the substring "failed" in full absolute paths, and pytest names the test's temp folder after the test (`.../test_cr2_tc76_failed_and_skipp0/`), so every path contains "failed". The code under test (`duplicate_groups`, db.py:446-457) returns exactly what the test intends; this was reproduced by me and by all three critics. The gate's coverage check fails only because the test run fails. To go green you must approve unlocking `tests/test_database.py` for a one-line fix. No production code change is needed.

## What was built

`photos-finder web` now serves a paged viewer with one card per matched file. Before, it showed one card per face match. A photo's card uses its best match. A video's card uses the first moment the face appears and shows that timestamp (for example `0:03`), with the video's best similarity as the score. Files in the app's own output and reference folders are hidden, as in the static report.

Copies of the same photo are placed next to each other under a "Same photo · N copies" label. Two files are copies when they have identical content (sha256) or, for photos, when their perceptual hashes (phash and dhash) are within `viewer.copy_max_distance` bits. That is a new config setting: default 4, allowed 0-16. Grouping is transitive and is never split across pages. Videos group only when byte-identical. The groups are built in memory and cached until the grouping inputs change.

The page has a GET form for search text, type, "Bookmarked only", sort (best match, newest file, path) and page size (10/20/50/100/200, default 50), plus previous/next navigation. All of this state lives in the URL. Invalid parameters fall back to defaults instead of erroring. Each card has a star that toggles a bookmark in place through `PUT`/`DELETE /api/media/{id}/bookmark`. Bookmarks are stored by file path in a new `bookmarks` table, so they survive rescans and pruning. The bookmark routes are the server's first write endpoints. A reusable `guard_writes` dependency protects them and accepts only local, same-origin JSON requests (BR-009).

Separately, `duplicate_groups` and the `photos-finder duplicates` command now consider only `processed`/`matched` media (BR-002 amendment). The static `results.html`/markdown report, `search_matches` and `find` are unchanged.

New modules: `photos_finder/web/grouping.py` (copy grouping), `photos_finder/web/paging.py` (parameter parsing, ordering, group-aware paging) and `photos_finder/web/render.py` (all escaped HTML and the inline script). `photos_finder/web/app.py` was rewritten.

## Spec vs delivered

All test references are to the locked CR-002 tests (TC numbers from test-plan.md). In the final gate run every listed test passes except TC-76.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 photo: one card, best match | `Database.viewer_items` ROW_NUMBER ranking (db.py:372-410) | TC-1, TC-7, TC-9 tests/test_web_viewer.py; TC-2 tests/test_database_viewer.py; TC-85 tests/test_web_app.py | delivered |
| AC-2 video: earliest timestamp, `m:ss`, best score | db.py ranking; `clock()` in render.py | TC-3, TC-8 tests/test_web_viewer.py | delivered |
| AC-3 NULL timestamps last, all-NULL uses best similarity | db.py ranking (`CASE ... timestamp IS NOT NULL`) | TC-4, TC-5, TC-6 tests/test_web_viewer.py | delivered |
| AC-4 sha256 copies adjacent with label | `build_groups` (grouping.py); `render_groups` (render.py) | TC-12, TC-11, TC-35 tests/test_web_viewer.py; TC-91 e2e | delivered |
| AC-5 resized/re-saved copy grouped | grouping.py chunk multi-index + `compatible()` | TC-13 tests/test_web_viewer.py; TC-14 tests/test_web_grouping.py | delivered |
| AC-6 bursts not grouped | grouping.py `_within` | TC-16 tests/test_web_viewer.py; TC-15 tests/test_web_grouping.py | delivered |
| AC-7 transitive groups; no-hash file alone | grouping.py union-find | TC-17 tests/test_web_viewer.py; TC-18-21 tests/test_web_grouping.py | delivered |
| AC-8 videos group only by sha256 | grouping.py (perceptual hashes parsed only for `image`) | TC-22 tests/test_web_viewer.py; TC-23 tests/test_web_grouping.py | delivered |
| AC-9 `copy_max_distance` 0 / out of range | `ViewerConfig` (settings.py), config.example.yaml | TC-24 tests/test_web_viewer.py; TC-25 tests/test_web_grouping.py; TC-26, TC-27 tests/test_config.py | delivered |
| AC-10 in-group order, group at best member | `order_groups` (paging.py) | TC-28 tests/test_web_viewer.py; TC-29 tests/test_web_paging.py | delivered |
| AC-11 130 cards, 50/50/30, nav | `paginate` (paging.py); `render_nav` (render.py) | TC-30 tests/test_web_viewer.py; TC-31 tests/test_web_paging.py; TC-86 tests/test_web_app.py; TC-90 e2e | delivered |
| AC-12 page-size menu, default 50 | `parse_params`; form auto-submit in `SCRIPT` | TC-32, TC-40 tests/test_web_viewer.py; TC-90, TC-92 e2e | delivered |
| AC-13 groups never split; oversized group alone | `paginate` | TC-33, TC-34 tests/test_web_paging.py; TC-35 tests/test_web_viewer.py | delivered |
| AC-14 sorts with path tiebreak | `_rank_key` (paging.py) | TC-36, TC-37 tests/test_web_viewer.py | delivered (see Deviations: path compare is case-insensitive first) |
| AC-15 invalid params give 200 with defaults | `parse_params`, `_page_number`, clamp in `paginate` | TC-38-40, TC-42 tests/test_web_viewer.py; TC-41 tests/test_web_paging.py | delivered |
| AC-16 `q` filter across pages | app.py `index` (substring match, case-insensitive) | TC-43-46 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-17 `type` filter | app.py `index` | TC-47, TC-46 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-18 `bookmarked=1` filter | app.py `index` | TC-48, TC-49 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-19 URL carries state, form pre-filled, filter change resets page | `page_url`, `render_form` (render.py) | TC-50, TC-51, TC-72 tests/test_web_viewer.py; TC-92 e2e | delivered |
| AC-20 star toggles in place, row stored, count +/-1 | `set_bookmark` (db.py), bookmark routes (app.py), `SCRIPT` | TC-52 tests/test_web_bookmarks.py; TC-53 tests/test_database_viewer.py; TC-93, TC-96 e2e | delivered |
| AC-21 bookmark survives rescan / `--full-scan` | path-keyed `bookmarks` table, no FK (schema.py) | TC-55 tests/test_web_bookmarks.py; TC-54 tests/test_database_lifecycle.py | delivered |
| AC-22 survives prune; hidden while missing | same; `viewer_items` only lists present rows | TC-56, TC-57 tests/test_web_bookmarks.py | delivered |
| AC-23 unknown / unlisted / non-int id: 404/422; idempotent | `MEDIA_ID` regex, `listed_media_path`, `is_internal_path` (app.py) | TC-58-63 tests/test_web_bookmarks.py; TC-97 e2e | delivered |
| AC-24 failed request reverts star, inline error | `SCRIPT` `flush()` catch branch | TC-94, TC-95, TC-96 e2e | delivered |
| AC-25 403 for non-JSON, foreign Origin, foreign Host | `guard_writes` (app.py) | TC-65-70 tests/test_web_bookmarks.py; TC-71, TC-93 e2e | delivered |
| AC-26 hostile names escaped everywhere; internal paths hidden | render.py `escape` in every position; `_GroupCache._build` drops internal paths | TC-72, TC-73, TC-74 tests/test_web_viewer.py; TC-87 e2e | delivered |
| AC-27 duplicates exclude failed/skipped | db.py:453 `AND scan_status IN ('processed', 'matched')` | TC-75, TC-77 tests/test_database.py and TC-78 tests/test_cli.py pass; **TC-76 fails because of a defect in the test** (see Unresolved) | partial: code done, one locked proof red |
| AC-28 static report, `search_matches`, `find` unchanged | not touched | TC-79 tests/test_report_compat.py; TC-80 tests/test_web_viewer.py; all existing report tests pass | delivered |
| AC-29 10k photos + 500 videos within 1.5 s; cached grouping | `_GroupCache` (app.py) | TC-81, TC-82 tests/test_web_viewer_perf.py; TC-64, TC-83 tests/test_web_viewer.py | delivered |
| AC-30 card hooks; old tests updated; browser coverage | `render_card` (render.py) | TC-84 tests/test_web_viewer.py; TC-85, TC-86 tests/test_web_app.py; TC-87-97 tests/e2e/test_web_browser.py | delivered |
| BR-002 (amended) | db.py:453 | TC-75, TC-77, TC-78 pass; TC-76 red (test defect) | partial: code done, one locked proof red |
| BR-005 copy rule | grouping.py | TC-12-25 | delivered |
| BR-006 one card per file | db.py `viewer_items` | TC-1-9 | delivered |
| BR-007 path-keyed bookmarks | schema.py, db.py, app.py | TC-52-63 | delivered |
| BR-008 listed statuses, no internal folders | db.py `LISTED_STATUSES`, app.py `is_internal_path` | TC-9, TC-10, TC-11, TC-74 | delivered |
| BR-009 write guard | `guard_writes` (app.py) | TC-65-71, TC-93 | delivered |
| T1 schema and data access | schema.py, db.py | as AC-1-3, 20-23, 27 | delivered (TC-76 red, see above) |
| T2 config | settings.py, config.example.yaml | TC-26, TC-27 | delivered |
| T3 grouping module | photos_finder/web/grouping.py | tests/test_web_grouping.py | delivered |
| T4 parsing and pagination | photos_finder/web/paging.py | tests/test_web_paging.py | delivered |
| T5 viewer page | app.py `index`, render.py | tests/test_web_viewer.py, tests/test_web_app.py | delivered |
| T6 bookmark API and write guard | app.py routes + `guard_writes`, render.py `SCRIPT` | tests/test_web_bookmarks.py, e2e | delivered |
| T7 docs | docs/schema.md, README.md, docs/architecture.md, app.py docstring, .factory/conventions.md | review of diff | delivered |

## Deviations from spec

Option A was followed. Differences in detail:

- **HTML lives in a new `web/render.py`.** The spec put HTML in app.py. The split keeps all escaping in one module, and conventions.md was updated to match.
- **Group cache key.** The spec proposed `PRAGMA data_version` plus max id/`scanned_at` as the change token. The implementation runs `viewer_items()` on every request and keys the cache on a tuple of each row's (id, path, type, sha256, phash, dhash). This invalidates exactly when grouping inputs change, and AC-29's 1.5 s budget passes (TC-81/82). The trade-off: every request still runs the full `viewer_items` window-function query over all matches, and only the grouping step is skipped. Filtering, ordering and paging happen in Python on every request, which Option A allowed.
- **`viewer_items()` takes no filter arguments.** T1 described it with filters. Filters are applied in app.py instead. It returns `(rows, total)` because TC-2 requires a total, but the caller ignores that total (see the critic nit).
- **Path sort and tiebreak** compare `path.lower()` first, then the exact path. The spec says "path ascending". The order is still deterministic, and TC-36/37 pass.
- **Group label** always says "Same photo · N copies", including for byte-identical videos. The spec gives this only as an example.
- **Origin check** is strict: the Origin must equal `http://<Host header>`. A page loaded from `localhost:<port>` that posts to `127.0.0.1:<port>` is rejected. The viewer always posts to its own origin, so this does not affect normal use.

## Side effects and risks

- **Viewer behaviour change:** far fewer cards (one per file, not one per face or frame), paged at 50, with copies grouped. Search and type filtering moved from client-side JS to server-side GET parameters. The `#q`/`#t` ids are kept.
- **`photos-finder duplicates` output changes:** pairs involving `failed`, `skipped` or `pending` rows no longer appear.
- **New table `bookmarks`:** created on first open with `CREATE TABLE IF NOT EXISTS`. No migration, no backfill. Bookmarks for vanished files stay in the table silently, by design (BR-007).
- **New config key `viewer.copy_max_distance`:** optional, default 4. A value outside 0-16 now fails config loading.
- **First write endpoints on the local server:** `PUT`/`DELETE /api/media/{id}/bookmark`, protected by `guard_writes`. The server still binds to 127.0.0.1. No CORS middleware was added (TC-70).
- **Performance:** the grouping cost lands on the first request after the data changes. Each request still reads every listed file's representative row from SQLite. The perf budget (TC-81/82) passed on this machine. The perf tests carry a `perf` marker so thresholds can be tuned on other runners.
- **Memory:** one cached group snapshot per server process, sized by the number of matched files.
- **Dependencies:** none added. `pyproject.toml` only gains the `perf` pytest marker. `uv.lock` is unchanged.
- **Two "bookmark count" definitions:** the header counts listed, non-internal bookmarked files (app.py:124). `Database.bookmark_count()` does not exclude internal paths and is called only from tests (see critic minor).
- **Environment noise, unrelated to this CR:** every gate command prints a `VIRTUAL_ENV ... does not match` warning, and there is a Starlette `httpx` deprecation warning from a CR-001 test. Neither affects results.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests (`uv run python -m pytest -q`) | **fail** | 1 failed, 410 passed, 1 skipped. The only failure is TC-76, `tests/test_database.py:165`. **Evidence points at the locked test, not the code.** The skip is `test_realmodel_smoke.py` (needs `PF_REAL_MODEL=1`), which is expected. All 33 browser (e2e) and perf tests ran and passed. |
| lint (`ruff check .`) | pass | All checks passed |
| typecheck (`mypy photos_finder`) | pass | No issues in 28 source files |
| coverage | **fail (tool exit only)** | Failed because the pytest run inside it exits 1 on TC-76. **Evidence points at the locked test, not the code or the coverage numbers.** Rule (.factory/config.json): total ≥ 80%, changed lines ≥ 80%, tolerance 0. Total: **96%** (1321 statements, 56 missed). The baseline was 15.54%. Changed lines: **346/350 = 98.9%**. The gate did not evaluate changed lines because the command failed. I computed this figure from the gate's `coverage/lcov.info` against `git diff ce993f24`. The 4 uncovered lines are grouping.py:49, 51 and 114 (malformed-hash and no-shared-hash guards) and paging.py:104 (flushing a partial page before an oversized group). New modules: app.py 100%, render.py 100%, paging.py 99%, grouping.py 97%. Both thresholds would pass. |
| locked_tests | pass | No locked test file was modified or deleted |

## Critic findings

The critics ran once, on escalation after round 2. None of their findings went through a fix round.

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | correctness, design, spec-fit (all three) | TC-76 (tests/test_database.py:165) can never pass. It substring-matches "failed"/"skipped" against full paths, and pytest's `tmp_path` for this test is `.../test_cr2_tc76_failed_and_skipp0/`. Its first assertion requires non-empty groups, so the two assertions contradict each other. | **Open: needs your approval to unlock the test.** Disputed by the implementer in rounds 1-2, who rightly did not edit a locked test or hack the code. Independently confirmed for this review: the same seed rows in a neutral temp folder return H1 → {h1_matched.jpg, h1_processed.jpg} and H3 → {h3_matched.jpg, h3_processed.jpg}, count 2 each, with H2/H4/H5 absent, and every TC-76 assertion passes. In a folder whose name contains "failed", the same correct result fails. The code is correct. |
| minor | correctness, spec-fit | `Database.bookmark_count()` (db.py:432) is unused by the viewer and, unlike the header count (app.py:124), does not exclude internal paths. | Follow-up. Keep one definition: either have the header use it after applying the internal-path rule, or document it as the database-level count. Required by T1 and used by tests, so don't simply delete it. |
| minor | correctness, design | `duplicate_groups` (db.py:453) hard-codes `('processed', 'matched')` instead of using `LISTED_STATUSES`. design also flags `search_matches` (db.py:347), which is CR-001 code that this CR did not touch. | Follow-up. One-line change to an f-string with `LISTED_STATUSES`. It can go with the TC-76 fix or later. |
| nit | correctness | `viewer_items()` returns `(rows, len(rows))`, and app.py discards the total. | Follow-up, optional. TC-2 asserts a total, so keep the tuple unless that test changes. |

## Unresolved / follow-ups

**What is still failing:** exactly one test, `tests/test_database.py::test_cr2_tc76_failed_and_skipped_rows_never_join_a_duplicate_group`. The coverage check fails only as a consequence. Both failing checks are caused by the locked test. The implementation of AC-27/BR-002 is correct: TC-75, TC-77 and TC-78 pass, the TC-76 scenario passes outside pytest's test-named folder, and all three critics agree. Another implementation round cannot fix this, which is why the run escalated.

**Options:**

1. **Unlock `tests/test_database.py` and fix the assertion (recommended).** Replace line 165 with a check on file names only, preferably the exact set:
   ```python
   assert {Path(p).name for p in paths} == {f"{digest.lower()}_processed.jpg", f"{digest.lower()}_matched.jpg"}
   ```
   or minimally `assert not any("failed" in Path(p).name or "skipped" in Path(p).name for p in paths)`. Then re-lock and re-run the gate. With the other 410 tests already passing and coverage at 96% total / 98.9% changed, the gate is expected to pass. Do not change `photos_finder/database/db.py`.
2. **Accept with the known red test.** Not recommended: the branch would carry a permanently failing test and a failing coverage command.
3. **Reject or rework the change.** Not warranted by the evidence. The failure is in test code, not the feature.

**Follow-ups (non-blocking, from the critics):**

- Unify the two bookmark-count definitions (`Database.bookmark_count()` vs app.py:124).
- Use `LISTED_STATUSES` in `duplicate_groups` (and optionally in `search_matches`).
- Optional: drop the unused total from `viewer_items()` if TC-2 is revised.
