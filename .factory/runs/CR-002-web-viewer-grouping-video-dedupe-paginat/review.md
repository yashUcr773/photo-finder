# CR-002 review gate

- **Verdict:** ready
- **Fix rounds used:** 1 / 2 in this build run. Before this run there were two escalated build runs: one for a defect in locked test TC-76 (fixed and re-locked) and one for a signed-hex crash in grouping. That second escalation came back with your guidance: strict hex parsing, drop the chunk index, and accept the tiled all-pairs search as a deviation.

**In short:** the gate passes. 486 tests passed and 1 was skipped, lint and typecheck are clean, total coverage is 95.75% and coverage on changed lines is 98.65%. This run's single major finding is fixed: the bookmark API accepted `1%0A` and non-ASCII digits as media ids (AC-23). In round 1 all three critics passed with no blockers or majors. What remains is 7 minor findings and 5 nits, none blocking. The one thing to keep in mind is that near-duplicate search is all-pairs, so its cost grows quadratically. You accepted this. It takes 0.15 s at 10k photos and 1.1 s at 30k photos, which I re-measured for this report.

## What was built

`photos-finder web` now serves a paged viewer with one card per matched file. Before, it showed one card per face match. A photo's card uses its best match. A video's card uses the first moment the face appears and shows that timestamp (for example `0:03`), with the video's best similarity as the score. As in the static report, files in the app's own output and reference folders are hidden.

Copies sit next to each other under a "Same photo · N copies" label. Two files are copies when their content is identical (sha256). Two photos are also copies when both their phash and dhash are within `viewer.copy_max_distance` bits. This is a new config setting: default 4, allowed range 0-16. Grouping is transitive, and a group is never split across pages. Videos group only when they are byte-identical. Groups are computed in memory and cached until a grouping input of a listed row changes (id, path, type, sha256, phash or dhash). Near-duplicate candidates come from one search, `_close_pairs` in `photos_finder/web/grouping.py`. It XORs every distinct hash against every other in tiles of 256 x 2048 and counts the differing bits with numpy. A hash counts as missing unless it is 1 to 16 plain hex digits. That means no sign, no `0x`, no whitespace and nothing wider than 64 bits, so malformed values can no longer crash the page.

The page has a GET form with search text, type, "Bookmarked only", sort (best match, newest file, path) and page size (10/20/50/100/200, default 50), plus previous and next links. All of this state lives in the URL, and invalid values fall back to the defaults. Each card has a star that toggles a bookmark in place through `PUT`/`DELETE /api/media/{id}/bookmark`. Bookmarks are stored by file path in a new `bookmarks` table, so they survive rescans and pruning. These are the server's first write endpoints. A reusable `guard_writes` dependency protects them and accepts only same-origin JSON requests to a local host (BR-009). Media ids must now be 1-18 ASCII digits, matched in full.

Separately, `duplicate_groups` and `photos-finder duplicates` now consider only `processed`/`matched` media (BR-002 amendment). The static `results.html`, the markdown report, `search_matches` and `find` are unchanged.

New modules: `photos_finder/web/grouping.py`, `photos_finder/web/paging.py` and `photos_finder/web/render.py`. `render.py` holds all the escaped HTML and the inline script. `photos_finder/web/app.py` was rewritten. Three new test files are not locked: `tests/test_grouping_skewed_perf.py`, `tests/test_grouping_hash_parsing.py` and `tests/test_web_bookmark_ids.py`.

## Spec vs delivered

TC numbers refer to the locked CR-002 tests in test-plan.md. All of them pass in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 photo: one card, best match | `Database.viewer_items` ranking with ROW_NUMBER (db.py) | TC-1, TC-7, TC-9 tests/test_web_viewer.py; TC-2 tests/test_database_viewer.py; TC-85 tests/test_web_app.py | delivered |
| AC-2 video: earliest timestamp, `m:ss`, best score | db.py ranking; `clock()` in render.py | TC-3, TC-8 tests/test_web_viewer.py | delivered |
| AC-3 NULL timestamps sort last; all NULL uses best similarity | db.py ranking (`CASE ... timestamp IS NOT NULL`) | TC-4, TC-5, TC-6 tests/test_web_viewer.py | delivered |
| AC-4 sha256 copies adjacent, with label | `build_groups` grouping.py; `render_groups` render.py | TC-11, TC-12, TC-35 tests/test_web_viewer.py; TC-91 e2e | delivered |
| AC-5 resized or re-saved copy is grouped | grouping.py `_close_pairs` plus `compatible()` | TC-13 tests/test_web_viewer.py; TC-14 tests/test_web_grouping.py; planted pairs in tests/test_grouping_skewed_perf.py | delivered (all-pairs search, accepted deviation) |
| AC-6 burst shots not grouped | grouping.py `_within` and the `_close_pairs` limit | TC-16 tests/test_web_viewer.py; TC-15 tests/test_web_grouping.py | delivered |
| AC-7 transitive groups; a file with no hash stands alone | union-find in grouping.py | TC-17 tests/test_web_viewer.py; TC-18-21 tests/test_web_grouping.py; tests/test_grouping_hash_parsing.py (malformed hashes count as missing) | delivered |
| AC-8 videos group only by sha256 | grouping.py (perceptual hashes are parsed only for `image`) | TC-22 tests/test_web_viewer.py; TC-23 tests/test_web_grouping.py | delivered |
| AC-9 `copy_max_distance` of 0; values out of range rejected | `ViewerConfig` settings.py; config.example.yaml | TC-24 tests/test_web_viewer.py; TC-25 tests/test_web_grouping.py; TC-26, TC-27 tests/test_config.py | delivered |
| AC-10 order inside a group; group placed at its best member | `order_groups` paging.py | TC-28 tests/test_web_viewer.py; TC-29 tests/test_web_paging.py | delivered |
| AC-11 130 cards split 50/50/30, with navigation | `paginate` paging.py; `render_nav` render.py | TC-30 tests/test_web_viewer.py; TC-31 tests/test_web_paging.py; TC-86 tests/test_web_app.py; TC-90 e2e | delivered |
| AC-12 page-size menu, default 50 | `parse_params` paging.py; form auto-submit in `SCRIPT` | TC-32, TC-40 tests/test_web_viewer.py; TC-90, TC-92 e2e | delivered |
| AC-13 groups never split; an oversized group gets its own page | `paginate` | TC-33, TC-34 tests/test_web_paging.py; TC-35 tests/test_web_viewer.py | delivered |
| AC-14 three sorts, path as tiebreak | `_rank_key` paging.py:73 | TC-36, TC-37 tests/test_web_viewer.py | delivered (path order ignores case first, see Deviations) |
| AC-15 invalid parameters give a 200 page with defaults | `parse_params`; clamping in `paginate` | TC-38-40, TC-42 tests/test_web_viewer.py; TC-41 tests/test_web_paging.py | delivered |
| AC-16 `q` filter applies across pages | `index` in app.py (case-insensitive substring) | TC-43-46 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-17 `type` filter | `index` in app.py | TC-46, TC-47 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-18 `bookmarked=1` filter | `index` in app.py | TC-48, TC-49 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-19 URL carries state; form pre-filled; changing a filter resets the page | `page_url`, `render_form` render.py | TC-50, TC-51, TC-72 tests/test_web_viewer.py; TC-92 e2e | delivered |
| AC-20 star toggles in place, row stored, count changes by 1 | `set_bookmark` db.py; routes app.py:133-150; `SCRIPT` | TC-52 tests/test_web_bookmarks.py; TC-53 tests/test_database_viewer.py; TC-93, TC-96 e2e | delivered. The header count is updated in the browser by +1/-1 and can drift when two tabs are open (minor, open) |
| AC-21 bookmark survives a rescan and `--full-scan` | path-keyed `bookmarks` table with no foreign key (schema.py) | TC-55 tests/test_web_bookmarks.py; TC-54 tests/test_database_lifecycle.py | delivered |
| AC-22 bookmark survives pruning and is hidden while the file is missing | same table; `viewer_items` lists only rows that exist | TC-56, TC-57 tests/test_web_bookmarks.py | delivered |
| AC-23 unknown, unlisted or non-integer id gets 404/422; repeats are idempotent | `MEDIA_ID = re.compile(r"[0-9]{1,18}")` with `fullmatch` (app.py:24, 134), `listed_media_path`, `is_internal_path` | TC-58-63 tests/test_web_bookmarks.py; TC-97 e2e; tests/test_web_bookmark_ids.py (`1%0A`, `%D9%A1`, `%EF%BC%91`, PUT and DELETE) | delivered (fixed in round 1) |
| AC-24 failed request reverts the star and shows an inline error | catch branch in `SCRIPT` | TC-94, TC-95, TC-96 e2e | delivered |
| AC-25 403 for non-JSON, a foreign Origin or a foreign Host | `guard_writes` app.py:29 | TC-65-70 tests/test_web_bookmarks.py; TC-71, TC-93 e2e | delivered |
| AC-26 hostile names escaped; internal paths hidden | render.py escapes every position; `_GroupCache._build` app.py:77 drops internal paths | TC-72, TC-73, TC-74 tests/test_web_viewer.py; TC-87 e2e | delivered |
| AC-27 duplicates exclude failed and skipped rows | `duplicate_groups` db.py (`LISTED_STATUSES`) | TC-75, TC-76 (fixed and re-locked), TC-77 tests/test_database.py; TC-78 tests/test_cli.py | delivered |
| AC-28 static report, `search_matches` and `find` unchanged | `search_matches` only swaps its status literal for the identical `LISTED_STATUSES` constant | TC-79 tests/test_report_compat.py; TC-80 tests/test_web_viewer.py; existing report tests | delivered |
| AC-29 10k photos plus 500 videos within 1.5 s; grouping cached | `_GroupCache` app.py:54; numpy `_close_pairs` | TC-64, TC-83 tests/test_web_viewer.py; TC-81, TC-82 tests/test_web_viewer_perf.py; tests/test_grouping_skewed_perf.py | delivered at the specified size. Grouping takes 0.15 s at 10k and grows quadratically (see Deviations) |
| AC-30 card hooks; old tests updated; browser coverage | `render_card` render.py | TC-84 tests/test_web_viewer.py; TC-85, TC-86 tests/test_web_app.py; TC-87-97 tests/e2e/test_web_browser.py | delivered |
| BR-002 (amended) | `duplicate_groups` db.py | TC-75-78 | delivered |
| BR-005 copy rule | grouping.py | TC-12-25; tests/test_grouping_hash_parsing.py | delivered |
| BR-006 one card per file | `viewer_items` db.py | TC-1-9 | delivered |
| BR-007 bookmarks keyed by path | schema.py, db.py, app.py | TC-52-63; tests/test_web_bookmark_ids.py | delivered |
| BR-008 listed statuses only, no internal folders | `LISTED_STATUSES` db.py; `is_internal_path` app.py | TC-9, TC-10, TC-11, TC-74 | delivered (the filter is reimplemented rather than calling `filter_internal_matches`, minor, open) |
| BR-009 write guard | `guard_writes` app.py | TC-65-71, TC-93 | delivered |
| T1 schema and data access | schema.py, db.py | as AC-1-3, 20-23, 27 | delivered |
| T2 config | settings.py, config.example.yaml | TC-26, TC-27 | delivered |
| T3 grouping module | photos_finder/web/grouping.py | tests/test_web_grouping.py, tests/test_grouping_hash_parsing.py, tests/test_grouping_skewed_perf.py | delivered, with one accepted deviation: the candidate search is a tiled all-pairs search, not a sub-quadratic one |
| T4 parsing and pagination | photos_finder/web/paging.py | tests/test_web_paging.py | delivered |
| T5 viewer page | `index` app.py, render.py | tests/test_web_viewer.py, tests/test_web_app.py | delivered |
| T6 bookmark API and write guard | app.py routes and `guard_writes`; `SCRIPT` in render.py | tests/test_web_bookmarks.py, tests/test_web_bookmark_ids.py, e2e | delivered |
| T7 docs | docs/schema.md, README.md, docs/architecture.md, app.py docstring, .factory/conventions.md | diff review | partial. The required docs are updated. Three "read-only" descriptions remain: the `web` command help (cli/app.py:224, the text users see in `--help`), the package docstring (web/__init__.py:1) and conventions.md:7 |

## Deviations from spec

Option A was followed, with these differences:

- **The candidate search is all-pairs, not sub-quadratic.** You accepted this when the second build run escalated. Option A, T3 and TC-82's description ask for a search that is "not n²". The first two implementations used a chunk multi-index, which critics measured at up to 50 s for 10k photos at `copy_max_distance` 16 and 49-117 s on hashes that share high bits. The final code compares every distinct hash pair using numpy XOR and popcount in 256 x 2048 tiles. Its cost does not depend on the hash values or the limit. I re-measured it for this report with uniformly random hashes:

  | Photos | Limit 4 | Limit 16 |
  |--------|---------|----------|
  | 10,000 | 0.15 s | 0.16 s |
  | 30,000 | 1.12 s | 1.12 s |

  An earlier round measured about 4.1 s at 60k photos. Tiling keeps the numpy temporaries at a few MB whatever the library size. Run time still grows with the square of the number of distinct hashes.
- **HTML lives in a new `web/render.py`** instead of app.py. This keeps all escaping in one module, and conventions.md was updated to match.
- **Group cache key.** The spec suggested `PRAGMA data_version` plus max id/`scanned_at` as the change token. Instead, every request runs `viewer_items()` and the cache is keyed on each listed row's (id, path, type, sha256, phash, dhash). The cache is therefore invalidated exactly when a grouping input changes. The cost is that every request runs the full `viewer_items` window query and does its filtering, ordering and paging in Python.
- **`viewer_items()` takes no filter arguments.** Filters are applied in app.py. The method returns `(rows, total)` because locked TC-2 unpacks a total, and the caller ignores that total.
- **Path sort** compares `path.lower()` first and then the exact path (paging.py:74). The spec says "path ascending". The order is still deterministic.
- **The group label** always reads "Same photo · N copies", even for byte-identical videos.
- **The Origin check is strict:** the Origin must equal `http://<Host header>`. A page loaded from `localhost:<port>` that posts to `127.0.0.1:<port>` is rejected. The viewer always posts to its own origin, so normal use is not affected.
- **The header bookmark count** is computed from the listed, non-internal rows, not from `Database.bookmark_count()`, because that method cannot exclude the app's own folders and locked TC-74 requires the exclusion. `bookmark_count()` is kept because locked tests call it.

## Side effects and risks

- **Viewer behaviour changes:** far fewer cards (one per file instead of one per face or frame), 50 per page, with copies grouped. Search and type filtering moved from browser JavaScript to server-side GET parameters. The `#q`/`#t` element ids are kept.
- **`photos-finder duplicates` output changes:** pairs that involve `failed`, `skipped` or `pending` rows no longer appear.
- **New `bookmarks` table:** created on open with `CREATE TABLE IF NOT EXISTS`, so no migration or backfill is needed. By design (BR-007), bookmarks for files that have vanished stay in the table without being shown.
- **New optional config key `viewer.copy_max_distance`:** default 4. A config with a value outside 0-16 now fails to load.
- **First write endpoints on the local server:** `PUT`/`DELETE /api/media/{id}/bookmark`, guarded by `guard_writes`. The server still binds to 127.0.0.1, and no CORS middleware was added. Media ids are now checked as ASCII digits only.
- **Malformed hashes in existing databases:** values with a sign, a `0x` prefix, whitespace, more than 16 digits or non-hex characters are now treated as missing. Before, a signed value made every viewer page return 500. A row with such a value is still listed and groups on its other hash or its sha256.
- **Performance:**
  - The grouping cost is paid on the first request after its inputs change. While a scan is running, that means every request.
  - Grouping grows quadratically: 0.15 s at 10k files and 1.1 s at 30k.
  - A cache rebuild also calls `is_internal_path` for every row, which resolves the three internal folders again each time. A critic measured 0.69 s for this at 10.5k rows, on top of grouping, which leaves less headroom under AC-29's 1.5 s.
  - Every request reads each listed file's representative row from SQLite.
  - TC-81 and TC-82 passed on this machine. They carry the `perf` marker so their thresholds can be tuned for each runner.
- **Memory:** one cached group snapshot per server process, plus a few MB of numpy tiles during a rebuild. `_close_pairs` stores every close pair before any of them is joined. In a library with a large cluster of mutually close hashes, that list grows with the square of the cluster size (critic minor, open).
- **Dependencies:** no new packages. `grouping.py` now imports numpy at runtime. numpy was already declared (`numpy>=1.26.4`), and the lock file pins 2.5.1. On numpy below 2.0 a hand-written popcount is used instead, and tests/test_grouping_hash_parsing.py forces that path. `pyproject.toml` gains only the `perf` pytest marker.
- **Unlocked regression tests:** the three new test files are not in test-plan.md and are not locked, so a later change could edit them without the locked-tests check noticing.
- **Noise in the gate output, unrelated to this CR:** every gate command prints a `VIRTUAL_ENV ... does not match` warning, and there is a Starlette `httpx` deprecation warning. Neither affects the results.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests (`uv run python -m pytest -q`) | pass | 486 passed, 1 skipped (the real-model smoke test, which needs `PF_REAL_MODEL=1`). Includes the 6 new cases in tests/test_web_bookmark_ids.py. |
| lint (`uv run ruff check .`) | pass | All checks passed |
| typecheck (`uv run python -m mypy photos_finder`) | pass | No issues found in 28 source files |
| coverage | pass | Total 95.75% (1284/1341). Changed lines 98.65% (366/371). Rule: existing repo, so total must be at least the 15.54% baseline and changed lines at least 80%. Uncovered changed lines: grouping.py 54 (`_within` None branch, unreachable), 56 (hashes of different widths, reachable but untested), 121 (the tile-skip `continue`, unreachable), 163 (`if not shared`, unreachable); paging.py 104 (flushing a part-filled page before an oversized group). |
| locked_tests | pass | No locked test file was modified or deleted |

## Critic findings

All three critics (correctness, design, spec-fit) ran in round 0 and again after fix round 1. In round 1 all three returned `pass`.

**Blockers and majors**

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| major | spec-fit, round 0 (correctness and design rated it minor) | The bookmark API accepted ids that are not integers. `^\d{1,18}$` with `.match` let `1%0A`, `%D9%A1` (Arabic-Indic one) and `%EF%BC%91` (fullwidth one) through, and each returned 200 and stored a bookmark for media 1. AC-23 requires 404/422 with no row change. | Fixed in round 1. app.py now uses `re.compile(r"[0-9]{1,18}")` with `fullmatch`. tests/test_web_bookmark_ids.py sends all three ids with both PUT and DELETE and asserts 404/422 and an empty bookmarks table. No critic re-raised it in round 1. |

Earlier escalated build runs, for context. These were resolved before this run's round 0:

| Severity | Source | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | build run 1 | TC-76 could never pass because its substring check matched pytest's `tmp_path` folder name. | Approved targeted test fix. TC-76 now asserts exact file names, and the tests were re-locked. |
| major | earlier critic rounds | The chunk multi-index was slow at higher limits and on hashes sharing bits (up to 50-117 s at 10k photos). | The chunk index was removed. The tiled all-pairs numpy search is the only path (accepted deviation). |
| major | build run 2 | A signed hex hash (`-ff`, `-1`) crashed grouping with `OverflowError`, so every viewer page returned 500. | Strict `_parse_hash` (1-16 plain hex digits). Regression tests in tests/test_grouping_hash_parsing.py. |

**Minors and nits (follow-ups, none blocking)**, combined across critics and rounds:

| Severity | Critic(s) | Finding | Status |
|----------|-----------|---------|--------|
| minor | correctness r0/r1, spec-fit r0/r1 | Stale "read-only" text: the `web` command help (cli/app.py:224), web/__init__.py:1 and conventions.md:7. The server now has write endpoints. | Open |
| minor | all three, r0 and r1 | `_GroupCache._build` (app.py:77) reimplements `filter_internal_matches`, which the spec's reuse list names, and resolves the three internal folders again for every row (about 0.69 s per rebuild at 10.5k rows). | Open |
| minor | correctness r0/r1, spec-fit r1 | The header bookmark count is adjusted in the browser by +1/-1 (render.py:54, `bump`). Two tabs starring the same file each add 1, so the count over-counts until the page is reloaded. | Open |
| minor | correctness r0 | `_close_pairs` collects every close pair before any union. A dense cluster of k mutually close hashes costs O(k²) memory. | Open |
| minor | design r0/r1 | Unreachable code in grouping.py: the tile-skip `continue` (lines 120-121), the `_within` None branch (53-54) and `if not shared` (162-163). These are three of the five uncovered changed lines. | Open |
| minor | design r0 | The q/type/bookmarked filter is in the route (app.py, `index`) instead of the pure `paging.py`, so AC-16 to AC-18 can only be tested through TestClient. | Open |
| minor | correctness r1, spec-fit r1 | The three new regression test files are not listed in test-plan.md, so they are not locked. | Open |
| nit | correctness r0, design r1 | `hamming_distance` (grouping.py:25) still uses `int(x, 16)`, which accepts signs and prefixes, and it is a third copy of the XOR/popcount logic. Only locked TC-14 calls it. | Open |
| nit | design r0 | The `RowSignature` type alias (app.py:26) goes against the "No type aliases" convention. | Open |
| nit | design r1 | Triangular mode is inferred from `len(rows) == len(cols)` (grouping.py:196). That is correct today but the call site does not make the invariant visible. | Open |
| nit | spec-fit r0 | The path sort compares lowercased paths first (paging.py:74). | Documented under Deviations. Open if you want the literal ordering. |
| nit | design, earlier run | The inline script defines `confirm`, which shadows `window.confirm` (render.py:59). | Open |

## Unresolved / follow-ups

**Still failing:** nothing. Every gate check passes, and no blocker or major finding is open.

**Accepted, not open:** the all-pairs candidate search (quadratic growth, 1.1 s at 30k photos). If libraries much larger than about 30k matched photos are expected, the near-duplicate search will need revisiting.

**Follow-ups, minor:**
1. Replace the "read-only" text in `photos-finder web --help`, web/__init__.py and conventions.md:7.
2. Call `filter_internal_matches`, or resolve the internal folders once per rebuild. This is the main avoidable cost while a scan is running.
3. Return the current bookmark count from PUT/DELETE and display it, instead of adding or subtracting 1.
4. Join pairs inside `_close_pairs` as each tile is processed, instead of storing them all first.
5. Delete the unreachable branches in grouping.py.
6. Move the filter predicate into paging.py.
7. Add the three new test files to test-plan.md so they get locked.

**Nits:** `hamming_distance` validation, the `RowSignature` alias, the inferred triangular flag, the path sort casing, and the `confirm` shadowing.

Open items total: 12 (7 minor, 5 nits).
