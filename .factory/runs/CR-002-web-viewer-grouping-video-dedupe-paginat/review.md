# CR-002 review gate

- **Verdict:** escalated
- **Fix rounds used:** 2 / 2. Before these rounds, one targeted fix to locked test TC-76 was approved and the tests were re-locked.

**In short:** the gate passes: 413 passed, 1 skipped, lint and typecheck clean, 94.56% total coverage and 94.37% on changed lines. One major critic finding is still open, and it is a regression introduced in fix round 2. If any listed photo has a signed hex perceptual hash such as `-ff` or `-1`, grouping raises `OverflowError` and **every viewer page returns 500** until that row is fixed. I reproduced this end to end: `/`, `/?page=2` and `/?type=video` all return 500. The scanner never writes such values (imagehash produces plain hex), so only a corrupted or hand-edited database triggers it. The fix is a few lines in `_parse_hash` (photos_finder/web/grouping.py:38-45) and needs no locked test changes. Round 2 also replaced the spec's sub-quadratic candidate search with a vectorised all-pairs comparison. You need to accept that deviation explicitly (see Deviations).

## What was built

`photos-finder web` now serves a paged viewer with one card per matched file. Before, it showed one card per face match. A photo's card uses its best match. A video's card uses the first moment the face appears and shows that timestamp (for example `0:03`), with the video's best similarity as the score. Files in the app's own output and reference folders are hidden, as in the static report.

Copies are placed next to each other under a "Same photo · N copies" label. Two files are copies when they have identical content (sha256). Two photos are also copies when their perceptual hashes (phash and dhash) are within `viewer.copy_max_distance` bits. That is a new config setting: default 4, allowed 0-16. Grouping is transitive, and a group is never split across pages. Videos group only when byte-identical. Groups are computed in memory and cached until the grouping inputs (id, path, type, sha256, phash, dhash of the listed rows) change. To find near-duplicate photos, the grouping XORs every distinct 64-bit hash against every other in blocks of 256 rows and counts the differing bits with numpy (`_close_pairs`). Hashes wider than 64 bits, which the scanner never produces, still use the older chunk multi-index.

The page has a GET form for search text, type, "Bookmarked only", sort (best match, newest file, path) and page size (10/20/50/100/200, default 50), plus previous/next navigation. All of this state is kept in the URL. Invalid parameters fall back to the defaults. Each card has a star that toggles a bookmark in place through `PUT`/`DELETE /api/media/{id}/bookmark`. Bookmarks are stored by file path in a new `bookmarks` table, so they survive rescans and pruning. These are the server's first write endpoints. A reusable `guard_writes` dependency protects them and accepts only local, same-origin JSON requests (BR-009).

Separately, `duplicate_groups` and `photos-finder duplicates` now only consider `processed`/`matched` media (BR-002 amendment). The static `results.html`/markdown report, `search_matches` and `find` are unchanged.

New modules: `photos_finder/web/grouping.py`, `photos_finder/web/paging.py` and `photos_finder/web/render.py` (all escaped HTML and the inline script). `photos_finder/web/app.py` was rewritten. There is one new unlocked test, `tests/test_grouping_skewed_perf.py`.

## Spec vs delivered

Test references are to the locked CR-002 tests (TC numbers from test-plan.md), and all of them pass in the final gate.

| Spec item | Delivered | Evidence (file / test) | Status |
|-----------|-----------|------------------------|--------|
| AC-1 photo: one card, best match | `Database.viewer_items` ROW_NUMBER ranking (db.py:372) | TC-1, TC-7, TC-9 tests/test_web_viewer.py; TC-2 tests/test_database_viewer.py; TC-85 tests/test_web_app.py | delivered |
| AC-2 video: earliest timestamp, `m:ss`, best score | db.py ranking; `clock()` render.py:114 | TC-3, TC-8 tests/test_web_viewer.py | delivered |
| AC-3 NULL timestamps last; all-NULL uses best similarity | db.py ranking (`CASE ... timestamp IS NOT NULL`) | TC-4, TC-5, TC-6 tests/test_web_viewer.py | delivered |
| AC-4 sha256 copies adjacent with label | `build_groups` grouping.py:134; `render_groups` render.py:144 | TC-11, TC-12, TC-35 tests/test_web_viewer.py; TC-91 e2e | delivered |
| AC-5 resized/re-saved copy grouped | grouping.py `_close_pairs` (numpy XOR + popcount) + `compatible()` | TC-13 tests/test_web_viewer.py; TC-14 tests/test_web_grouping.py | delivered |
| AC-6 bursts not grouped | grouping.py `_within` / `_close_pairs` limit | TC-16 tests/test_web_viewer.py; TC-15 tests/test_web_grouping.py | delivered |
| AC-7 transitive groups; no-hash file alone | grouping.py union-find | TC-17 tests/test_web_viewer.py; TC-18-21 tests/test_web_grouping.py | delivered. Robustness gap: TC-20's "malformed hashes never 500" contract is broken for signed hex (open major) |
| AC-8 videos group only by sha256 | grouping.py (perceptual hashes parsed only for `image`) | TC-22 tests/test_web_viewer.py; TC-23 tests/test_web_grouping.py | delivered |
| AC-9 `copy_max_distance` 0 / out of range | `ViewerConfig` settings.py:61-64, config.example.yaml | TC-24 tests/test_web_viewer.py; TC-25 tests/test_web_grouping.py; TC-26, TC-27 tests/test_config.py | delivered |
| AC-10 in-group order; group placed at its best member | `order_groups` paging.py:82 | TC-28 tests/test_web_viewer.py; TC-29 tests/test_web_paging.py | delivered |
| AC-11 130 cards, 50/50/30, nav | `paginate` paging.py:92; `render_nav` render.py:202 | TC-30 tests/test_web_viewer.py; TC-31 tests/test_web_paging.py; TC-86 tests/test_web_app.py; TC-90 e2e | delivered |
| AC-12 page-size menu, default 50 | `parse_params` paging.py:56; form auto-submit in `SCRIPT` | TC-32, TC-40 tests/test_web_viewer.py; TC-90, TC-92 e2e | delivered |
| AC-13 groups never split; oversized group gets its own page | `paginate` | TC-33, TC-34 tests/test_web_paging.py; TC-35 tests/test_web_viewer.py | delivered |
| AC-14 sorts with path tiebreak | `_rank_key` paging.py:73 | TC-36, TC-37 tests/test_web_viewer.py | delivered (path comparison is case-insensitive first, see Deviations) |
| AC-15 invalid params give 200 with defaults | `parse_params`, clamp in `paginate` | TC-38-40, TC-42 tests/test_web_viewer.py; TC-41 tests/test_web_paging.py | delivered |
| AC-16 `q` filter across pages | app.py `index` (lines 103-110, case-insensitive substring) | TC-43-46 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-17 `type` filter | app.py `index` | TC-46, TC-47 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-18 `bookmarked=1` filter | app.py `index` | TC-48, TC-49 tests/test_web_viewer.py; TC-88 e2e | delivered |
| AC-19 URL carries state; form pre-filled; filter change resets page | `page_url`, `render_form` render.py:160, 183 | TC-50, TC-51, TC-72 tests/test_web_viewer.py; TC-92 e2e | delivered |
| AC-20 star toggles in place, row stored, count +/-1 | `set_bookmark` db.py:424; routes app.py:143-149; `SCRIPT` | TC-52 tests/test_web_bookmarks.py; TC-53 tests/test_database_viewer.py; TC-93, TC-96 e2e | delivered (header count is adjusted client-side by +/-1 and can drift across tabs, minor) |
| AC-21 bookmark survives rescan / `--full-scan` | path-keyed `bookmarks` table, no FK (schema.py:51) | TC-55 tests/test_web_bookmarks.py; TC-54 tests/test_database_lifecycle.py | delivered |
| AC-22 survives prune; hidden while missing | same; `viewer_items` lists only present rows | TC-56, TC-57 tests/test_web_bookmarks.py | delivered |
| AC-23 unknown / unlisted / non-int id gets 404/422; idempotent | `MEDIA_ID` regex app.py:24, `listed_media_path`, `is_internal_path` | TC-58-63 tests/test_web_bookmarks.py; TC-97 e2e | partial: `PUT /api/media/1%0A/bookmark` and `/api/media/%D9%A1/bookmark` (Arabic-Indic "1") both return 200 and bookmark media 1. I verified this. The spec requires 404/422 with no row change for a non-integer id. Only already-listed ids can be hit, so this is not a security hole |
| AC-24 failed request reverts star, inline error | `SCRIPT` catch branch | TC-94, TC-95, TC-96 e2e | delivered |
| AC-25 403 for non-JSON, foreign Origin, foreign Host | `guard_writes` app.py:29-42 | TC-65-70 tests/test_web_bookmarks.py; TC-71, TC-93 e2e | delivered |
| AC-26 hostile names escaped; internal paths hidden | render.py escapes every position; `_GroupCache._build` app.py:77 drops internal paths | TC-72, TC-73, TC-74 tests/test_web_viewer.py; TC-87 e2e | delivered |
| AC-27 duplicates exclude failed/skipped | `duplicate_groups` db.py:450-457 (`LISTED_STATUSES`) | TC-75, TC-76 (fixed and re-locked), TC-77 tests/test_database.py; TC-78 tests/test_cli.py | delivered |
| AC-28 static report, `search_matches`, `find` unchanged | `search_matches` only swaps the literal for the identical `LISTED_STATUSES` string | TC-79 tests/test_report_compat.py; TC-80 tests/test_web_viewer.py; existing report tests | delivered |
| AC-29 10k photos + 500 videos within 1.5 s; cached grouping | `_GroupCache` app.py:54-86; numpy `_close_pairs` | TC-64, TC-83 tests/test_web_viewer.py; TC-81, TC-82 tests/test_web_viewer_perf.py; new tests/test_grouping_skewed_perf.py | delivered at the specified 10k size. Grouping measured 0.115 s for 10k random or skewed hashes at limits 4-16, and 0.91 s at 30k. Cost grows quadratically past that (see Deviations) |
| AC-30 card hooks; old tests updated; browser coverage | `render_card` render.py:120 | TC-84 tests/test_web_viewer.py; TC-85, TC-86 tests/test_web_app.py; TC-87-97 tests/e2e/test_web_browser.py | delivered |
| BR-002 (amended) | db.py `duplicate_groups` | TC-75-78 | delivered |
| BR-005 copy rule | grouping.py | TC-12-25 | delivered (malformed signed hash crashes, open major) |
| BR-006 one card per file | db.py `viewer_items` | TC-1-9 | delivered |
| BR-007 path-keyed bookmarks | schema.py, db.py, app.py | TC-52-63 | delivered |
| BR-008 listed statuses, no internal folders | db.py `LISTED_STATUSES`, app.py `is_internal_path` | TC-9, TC-10, TC-11, TC-74 | delivered |
| BR-009 write guard | `guard_writes` app.py | TC-65-71, TC-93 | delivered |
| T1 schema and data access | schema.py, db.py | as AC-1-3, 20-23, 27 | delivered |
| T2 config | settings.py, config.example.yaml | TC-26, TC-27 | delivered |
| T3 grouping module | photos_finder/web/grouping.py | tests/test_web_grouping.py, tests/test_grouping_skewed_perf.py | partial: the Hamming helper, union-find and in-group ordering are delivered. The "sub-quadratic candidate search" was replaced by vectorised all-pairs (deviation), and signed hex hashes now crash grouping (open major) |
| T4 parsing and pagination | photos_finder/web/paging.py | tests/test_web_paging.py | delivered |
| T5 viewer page | app.py `index`, render.py | tests/test_web_viewer.py, tests/test_web_app.py | delivered |
| T6 bookmark API and write guard | app.py routes + `guard_writes`, render.py `SCRIPT` | tests/test_web_bookmarks.py, e2e | delivered (see AC-23 id check) |
| T7 docs | docs/schema.md, README.md, docs/architecture.md, app.py docstring, .factory/conventions.md | diff review | delivered. Two stale "read-only" strings remain outside the required set: the `web` command help (cli/app.py:224) and conventions.md:7 |

## Deviations from spec

Option A was followed, with these differences:

- **Candidate search is all-pairs, not sub-quadratic (round 2).** Spec section 8 Option A asks for a search where "the comparison is not n²", T3 asks for a "sub-quadratic candidate search", and TC-82 describes the search as "not quadratic". The first two implementations used a chunk multi-index. Critics measured it at up to 50 s for 10k photos at `copy_max_distance` 16, 1.34 s at limit 7, and 49-117 s on hashes sharing 24 high bits. The final code compares every distinct 64-bit hash pair with blocked numpy XOR and popcount. Measured here: 0.115 s at 10k (random or skewed hashes, any limit) and 0.91 s at 30k. Critics measured 3.5 s at 60k and 2.5 s at 50k, where the old index took 1.0 s on uniform hashes. Memory per 256-row block is about 256 × n × 8 bytes for the XOR array (about 20 MB at 10k and about 205 MB at 100k), plus temporaries. In short, the worst case is now bounded and does not depend on the hash values, but large libraries pay quadratic growth. AC-29's 10k target is met with large headroom. **You should accept or reject this explicitly.**
- **HTML lives in a new `web/render.py`.** The spec placed it in app.py. The split keeps all escaping in one module, and conventions.md was updated to match.
- **Group cache key.** The spec proposed `PRAGMA data_version` plus max id/`scanned_at` as the change token. The implementation runs `viewer_items()` on every request and keys the cache on each row's (id, path, type, sha256, phash, dhash). The cache is invalidated exactly when grouping inputs change. Every request still runs the full `viewer_items` window query, and filtering, ordering and paging run in Python on every request.
- **`viewer_items()` takes no filter arguments.** T1 described it with filters, but filters are applied in app.py. It returns `(rows, total)` because locked TC-2 unpacks a total, and the caller ignores that total.
- **Path sort and tiebreak** compare `path.lower()` first, then the exact path (paging.py:74). The spec says "path ascending". The order is still deterministic.
- **Group label** always says "Same photo · N copies", even for byte-identical videos.
- **Origin check is strict:** the Origin must equal `http://<Host header>`. A page loaded from `localhost:<port>` that posts to `127.0.0.1:<port>` is rejected. The viewer always posts to its own origin, so normal use is unaffected.
- **Header bookmark count** is computed from the listed, non-internal rows (app.py:124), not from `Database.bookmark_count()`, which cannot exclude the app's own folders. Locked TC-74 requires the exclusion. `bookmark_count()` is kept because locked tests call it.

## Side effects and risks

- **Open regression: whole-viewer 500 on a signed hex hash.** `_parse_hash` (grouping.py:43) uses `int(text, 16)`, which accepts a leading sign. `_close_pairs` then builds a `uint64` array (grouping.py:117) and raises `OverflowError`. Grouping runs over all listed rows in `_GroupCache._build`, so a single such row takes down every page. The failed build is not cached, so each request retries and fails. Bookmark API calls still work. The scanner never writes such values. Only a corrupted or hand-edited `media.phash`/`media.dhash` triggers it. The committed (pre-round-2) grouping handled the same input without error. Other malformed forms (`+ff`, ` ff`, `0xff`, `f_f`) do not crash but are parsed as hashes of unusual width instead of being treated as missing.
- **Viewer behaviour change:** far fewer cards (one per file, not one per face or frame), 50 per page, with copies grouped. Search and type filtering moved from client-side JS to server-side GET parameters. The `#q`/`#t` ids are kept.
- **`photos-finder duplicates` output changes:** pairs involving `failed`, `skipped` or `pending` rows no longer appear.
- **New table `bookmarks`:** created on open with `CREATE TABLE IF NOT EXISTS`, so there is no migration or backfill. Bookmarks for vanished files stay in the table silently, by design (BR-007).
- **New config key `viewer.copy_max_distance`:** optional, default 4. A value outside 0-16 now makes config loading fail.
- **First write endpoints on the local server:** `PUT`/`DELETE /api/media/{id}/bookmark`, guarded by `guard_writes`. The server still binds to 127.0.0.1, and no CORS middleware was added. The id check accepts a trailing newline and non-ASCII digits (AC-23 partial above).
- **Performance:**
  - Grouping cost lands on the first request after the inputs change, which means every request while a scan is running.
  - Grouping itself is about 0.12 s at 10k files and grows quadratically (about 0.9 s at 30k, about 3.5 s at 60k).
  - The cache rebuild also calls `is_internal_path` per row, which re-resolves three folders each time. A critic measured 0.69 s for 10.5k rows, on top of grouping.
  - Each request reads every listed file's representative row from SQLite.
  - TC-81/82 passed on this machine. They carry the `perf` marker so the thresholds can be tuned per runner.
- **Memory:** one cached group snapshot per server process, plus the transient per-block numpy arrays during a rebuild (above).
- **Dependencies:** no new packages. `grouping.py` now imports numpy at runtime. numpy was already declared (`numpy>=1.26.4`) and the lock pins 2.5.1. On numpy < 2.0 a hand-written SWAR popcount is used, and no test runs it. `pyproject.toml` only gains the `perf` pytest marker.
- **Environment noise, unrelated to this CR:** every gate command prints a `VIRTUAL_ENV ... does not match` warning, and there is a Starlette `httpx` deprecation warning from a CR-001 test. Neither affects results.

## Gate checks

| Check | Result | Detail |
|-------|--------|--------|
| tests (`uv run python -m pytest -q`) | pass | 413 passed, 1 skipped (real-model smoke test, needs `PF_REAL_MODEL=1`). Includes the 2 new cases in tests/test_grouping_skewed_perf.py. |
| lint (`uv run ruff check .`) | pass | All checks passed |
| typecheck (`uv run python -m mypy photos_finder`) | pass | No issues in 28 source files |
| coverage | pass | Total 94.56% (1287/1361). Changed lines 94.37% (369/391). Rule: existing repo, total >= baseline 15.54% and changed lines >= 80%. Uncovered changed lines: grouping.py 51, 53, 77-82 (`_chunks`), 98-101 (numpy < 2 popcount fallback), 166, 210-217 (wide-hash chunk-index branch); paging.py 104. |
| locked_tests | pass | No locked test file modified or deleted |

No gate check fails. The open item is a critic finding, and the evidence points at **the code** (`_parse_hash` in grouping.py), not at a locked test. Locked TC-20 only feeds `'zzzz'` and `''`, so it never exercises the signed-hex case. Fixing it does not require changing any locked test.

## Critic findings

Blockers and majors:

| Severity | Critic | Finding | Resolution |
|----------|--------|---------|------------|
| blocker | (build stage) | TC-76 could never pass: its substring check matched pytest's `tmp_path` folder name. | Fixed by an approved targeted test change before the fix rounds. TC-76 now asserts exact file names, and the tests were re-locked. |
| major | correctness, round 0 | Chunk multi-index becomes nearly all-pairs at `copy_max_distance` 8-16: 2.6 s to 50 s at 10k photos (grouping.py:133). | Fixed in round 1. Narrow chunks were routed to the numpy XOR/popcount path. |
| major | correctness, round 1 | Chunk index slow at limits 5-7 (1.34 s at 7) and quadratic on hashes with shared bits (49-117 s at 10k) (grouping.py:198). | Fixed in round 2. All hashes of 64 bits or fewer go through `_close_pairs`, and the new skewed-hash test was added. Re-measured here: 0.115 s at 10k with 24 shared bits at limits 4 and 7. |
| **major** | correctness, round 2 | Signed hex hash (`-ff`, `-1`) crashes grouping with `OverflowError`, so every viewer page returns 500. Regression of TC-20's "malformed hashes never break the page" (grouping.py:43/117). design flagged the same defect as minor. | **Open.** No fix rounds left. Reproduced here end to end. |

Minors and nits, deduplicated across critics and rounds:

| Severity | Critic(s) | Finding | Resolution |
|----------|-----------|---------|------------|
| minor | correctness r2, design r2, spec-fit r0/r1/r2 | Candidate search is all-pairs (quadratic growth, about 200 MB per block at 100k), against the spec's "not n²", and it was undocumented. | Documented in Deviations. The performance trade-off is open. |
| minor | correctness r1, design r1 | `MEDIA_ID` regex (`^\d{1,18}$` with `.match`) accepts a trailing newline and Unicode digits (app.py:24). | Open. AC-23 marked partial. |
| minor | correctness r0, spec-fit r0 | `web` command help still says "read-only" (cli/app.py:224). conventions.md:7 says the same. | Open |
| minor | correctness r0 | Header bookmark count is adjusted client-side by +/-1 and can drift across tabs (render.py:75). | Open |
| minor | design r0, design r1 | `_GroupCache._build` re-implements `filter_internal_matches` and re-resolves three roots per row (about 0.69 s per rebuild at 10.5k rows) (app.py:77). | Open |
| minor | design r0 | Filter predicate sits in the route instead of pure `paging.py` (app.py:104-110). | Open |
| minor | design r0, spec-fit r0 nit | `hamming_distance` is used only by tests, and `_within` duplicates the Hamming logic (grouping.py:25, 48). | Open. Locked TC-14 imports `hamming_distance`. |
| minor | design r1, design r2, spec-fit r2 | Untested code: the numpy < 2 SWAR popcount fallback (grouping.py:98-101) and the > 64-bit chunk-index branch (grouping.py:75-82, 210-217). The latter only runs on hashes the scanner never produces. | Open |
| minor | correctness r2, spec-fit r2 nit | New tests/test_grouping_skewed_perf.py checks only time and partition (returning all singletons would pass), has no `perf` marker, and is not in test-plan.md. | Open |
| minor | spec-fit r1, correctness r2 | Earlier review.md did not describe the grouping rewrite. | Fixed by this report. |
| nit | design r0 | `RowSignature` type alias goes against the "No type aliases" convention (app.py:26). | Open |
| nit | design r0 | Inline script defines `confirm`, which shadows `window.confirm` (render.py:59). | Open |
| nit | spec-fit r0 | Path sort compares the lowercased path first (paging.py:74). | Documented in Deviations. Open if you want the literal ordering. |

## Unresolved / follow-ups

**Still failing (blocks "ready"):**

1. **Signed hex perceptual hash returns 500 on every viewer page** (photos_finder/web/grouping.py:43 and 117). The cause is in the code, not in a locked test. Options:
   - **A (recommended): approve one more small fix round.** Make `_parse_hash` return `None` for anything that is not plain hex digits (and optionally for widths over 64 bits, which would also let the dead chunk-index branch and `_chunks` be deleted). Add an unlocked regression test that seeds `-ff`/`-1` hashes and asserts a 200 page with each file listed once. This touches no locked test.
   - **B: accept as a known issue.** Only a corrupted or hand-edited database can trigger it. Until it is fixed, recovery is to clear the bad `phash`/`dhash` values in SQLite.
   - **C: revert grouping.py to the committed chunk-index version.** This removes the crash but brings back the round-1 major (1.3 s at limit 7, tens of seconds on skewed hashes). Not recommended.

**Decision needed:**

2. Accept or reject the all-pairs candidate search as a deviation from the spec's "not n²" wording. It meets AC-29 at 10k with large headroom but grows quadratically. If you need libraries well beyond about 30k matched photos, ask for column tiling (bounded memory) or a hybrid index with a numpy fallback for oversized buckets.

**Follow-ups (minor and nit, not blocking):** the 11 still-open items in the minors table above. The ones with user-visible effect are:
- the AC-23 id regex (`re.fullmatch(r"[0-9]{1,18}", ...)` and a `12%0A` case);
- the "read-only" help text;
- the header count drift;
- the per-row folder resolution cost on cache rebuild.

Open items total: 13 (1 major, 9 minor including the all-pairs decision, 3 nits).
