# CR-002: Web viewer: grouping, video dedupe, pagination, bookmarks

- **Status:** approved
- **Mode:** full
- **Source:** chat
- **Branch:** cr/002-web-viewer-grouping-video-dedupe-paginat

## 1. Request (verbatim)

> 1. the html generated should group or show similar or same photos together.
> 2. in case of videos, if there are multiple instances of the face, then show only one instance or first instance.
> 4. it should let me bookmark and should have pagination

Context agreed earlier: the viewer lives in the local web server (`photos-finder web`, FastAPI), and the static `results.html` stays a simple summary. Carried over from CR-001:
- `duplicate_groups` is filtered by status;
- the browser tests are updated for the rebuilt viewer.

## 2. Problem and goal

`GET /` (photos_finder/web/app.py:16-60) loads every match with `search_matches(limit=100000)` and renders one card per face match. Today:
- a photo with two matched faces shows twice;
- a video shows once per sampled frame where the face appears;
- copies of the same photo saved in different folders or at different sizes are scattered;
- there's no paging, so large libraries render thousands of cards;
- there's no way to mark favourites.

Goal: a paged viewer with one card per file. Each video shows its first appearance of the face. Copies of the same photo sit side by side under a shared label. Results can be starred, and search, type and bookmark filters work across all results, with their state kept in the URL.

## 3. Scope

**In scope**
- A new paged query with server-side filters (search text, type, bookmarked only), a sort option and pagination. It returns one entry per media file. The viewer must not use `search_matches(limit=100000)`.
- One card per file:
  - **Photo:** its best (highest-similarity) match.
  - **Video:** its earliest-timestamp match, with the timestamp shown.
- Copy grouping for matched photos, using identical content (sha256) or the same picture at a different size or re-save (perceptual hashes within a tight threshold, configurable). Groups are shown as adjacent cards with a shared label and are never split across pages.
- Bookmarks:
  - a star on each card that toggles in place;
  - persisted in a new `bookmarks` table keyed by file path;
  - a "Bookmarked only" filter and a bookmark count in the header.
- Page-size menu (10, 20, 50, 100, 200; default 50), page navigation, and a sort menu (best match by default, newest file, path).
- Hide the app's own output and reference folders in the viewer, as the static report does.
- Protection for state-changing endpoints (BR-009), reused by CR-3's delete.
- Stable per-card hooks for CR-3: `data-media-id` on every card.
- `duplicate_groups` and the `duplicates` CLI include only `processed` or `matched` media (BR-002 amendment).
- Update the CR-001 tests that pin the old viewer: tests/test_web_app.py tc48 and tc52, and tests/e2e/test_web_browser.py tc56, tc73 and tc74. The escaping contract tests (tc44-47) keep their intent.
- Docs:
  - `docs/schema.md`: the bookmarks table and any new index;
  - README: the viewer section;
  - the module docstring, which must no longer say "read-only".

**Non-goals**
- Delete or any file operation (CR-3).
- Face detection or threshold changes (CR-4).
- Changing the static `results.html` or markdown report. Their tests must stay green unchanged.
- Hashing unmatched files, or scan changes to compute new hashes. Only matched files appear in the viewer, and matched photos already have hashes.
- Grouping similar but different shots, such as bursts or the same moment from another angle.
- Perceptual grouping for videos (they have no perceptual hash). Videos group only when byte-identical.
- The CLI `duplicates` staying sha256-only (pinned by tc64). It does not adopt perceptual grouping.
- Auth or multi-user support. The server stays bound to 127.0.0.1.
- A JavaScript framework or build step: plain HTML from Python plus a small inline script.

## 4. Business rules

| ID | Rule | Source |
|----|------|--------|
| BR-002 (amended) | In addition to search, reports and the web UI, `duplicate_groups` (and so `photos-finder duplicates`) considers only media whose `scan_status` is `processed` or `matched`. | CR-001 deferred item, accepted with this CR |
| BR-005 | Two matched files are **copies** when they have the same sha256. Two matched **photos** are also copies when both their `phash` and `dhash` are present and each Hamming distance is ≤ `viewer.copy_max_distance` (config, default 4, allowed 0–16). Copy groups are transitive (if A~B and B~C, then A, B and C form one group). Files with a missing hash are compared only by the hashes they have, and a file with no hash is a group of one. Videos are grouped only by sha256. | User ("same photo stored at different locations or resolutions") |
| BR-006 | The viewer shows exactly one card per matched media file. A photo's card uses its highest-similarity match. A video's card uses its match with the earliest `timestamp`, with ties broken by higher similarity; NULL timestamps count as later than any real one. The card's similarity score is the file's best similarity. | User (item 2, "one per file") |
| BR-007 | A bookmark belongs to a file path. It survives rescans, and it survives pruning of that path's media row: when the file reappears and is rescanned, it shows as bookmarked again. Only paths currently in the viewer's result set can be bookmarked or unbookmarked through the API. Bookmarks for paths that are not currently shown stay in the table and are not listed. | User ("per file, survives rescans") |
| BR-008 | The viewer lists only media with `scan_status` `processed` or `matched` (BR-002), and excludes files inside the app's own output or reference folders, using the same rule as `filter_internal_matches` in the static report. | User ("hide them") |
| BR-009 | A request that changes state (the bookmark API now, delete in CR-3) is accepted only when all of these hold: it has `Content-Type: application/json`, any `Origin` header it sends matches the server's own origin, and its `Host` header is `127.0.0.1:<port>` or `localhost:<port>`. Otherwise it is rejected with 403 and changes nothing. GET requests never change state. | Claude (local-server CSRF and DNS-rebinding protection), confirm at checkpoint 1 |

## 5. Acceptance criteria

**Cards and dedupe**
- **AC-1** (BR-006): Given a photo with 3 matched faces at similarities 0.71, 0.82 and 0.64, when the viewer is loaded, then exactly one card is shown for it, with score 0.82 and the thumbnail of that 0.82 match.
- **AC-2** (BR-006): Given a video with matches at timestamps 12.0 s, 3.5 s and 7.0 s, when the viewer is loaded, then exactly one card is shown, using the 3.5 s match's thumbnail, labelled with the timestamp `0:03`. Its score is the video's best similarity.
- **AC-3** (BR-006): Given a video whose matches all have NULL timestamps, or a mix of NULL and real ones, when the viewer is loaded, then one card is shown, using the earliest real timestamp, or the highest-similarity match if all are NULL.

**Copy grouping**
- **AC-4** (BR-005): Given matched photos A and B with identical sha256 in different folders, when the viewer is loaded, then their cards are adjacent and share a group label naming the number of copies, for example "Same photo · 2 copies".
- **AC-5** (BR-005): Given matched photo A and a resized and re-saved copy B (different sha256, phash and dhash each within 4 bits), when the viewer is loaded, then A and B are grouped as in AC-4.
- **AC-6** (BR-005): Given two different matched photos whose phash or dhash differs by more than `copy_max_distance`, for example burst shots, when the viewer is loaded, then they are not grouped.
- **AC-7** (BR-005): Given A~B by sha256 and B~C by perceptual hash, then A, B and C form one group of 3. Given a matched photo with NULL perceptual hashes and a unique sha256, it is a group of one.
- **AC-8** (BR-005): Given two videos with the same sha256, they are grouped. Given two videos with different sha256, they are never grouped.
- **AC-9** (BR-005): Given `viewer.copy_max_distance` set to 0, only exact perceptual matches or identical sha256 group. Given a value outside 0–16, config loading fails with a validation error.
- **AC-10:** Given a group's members, they are ordered within the group by the active sort. The group sits in the page order at the position of its best-ranked member.

**Pagination and sorting**
- **AC-11:** Given 130 single cards and `per_page=50`, when pages 1, 2 and 3 are requested, then they show 50, 50 and 30 cards with no card repeated or missing. The page navigation shows the current page, the total pages and the total count, and has working previous and next links.
- **AC-12:** Given the page-size menu, when 10, 20, 50, 100 or 200 is chosen, then the page reloads with that size and page 1, and other filters are kept. Without a `per_page`, the default is 50.
- **AC-13:** Given a copy group of 4 whose members would straddle a page boundary, when pages are built, then the whole group is placed on one page; the page may run up to group size − 1 over `per_page`. A group bigger than `per_page` gets a page of its own.
- **AC-14:** Given `sort=similarity` (the default), `sort=newest` or `sort=path`, then cards are ordered by best similarity descending, file `modified_time` descending, or path ascending, with path as the tiebreaker in every case. The order is deterministic across reloads.
- **AC-15:** Given invalid parameters, then the request gets a 200 page with the defaults applied, never a 500:
  - `page=0`, `-1` or `abc`;
  - `page` beyond the last page, which clamps to the last page;
  - `per_page=37`;
  - `sort=bogus`;
  - `type=gif`.

**Filters**
- **AC-16:** Given `q=holiday`, then only files whose path contains "holiday" (case-insensitive) are listed, across all pages, and the total count reflects the filter.
- **AC-17:** Given `type=image` or `type=video`, then only that media type is listed.
- **AC-18:** Given `bookmarked=1`, then only bookmarked files are listed.
- **AC-19:** Given any combination of `q`, `type`, `bookmarked`, `sort`, `per_page` and `page`, the URL query string reflects it, and loading that URL reproduces the same page. Filter controls are pre-filled from the URL. Changing a filter resets to page 1.

**Bookmarks**
- **AC-20** (BR-007): Given an unbookmarked card, when its star is clicked, then the star turns on without a page reload, a `bookmarks` row is stored for that path, and the header bookmark count goes up by 1. Clicking again turns it off and removes the row.
- **AC-21** (BR-007): Given a bookmarked file, when it is rescanned, including `--full-scan`, then it is still bookmarked.
- **AC-22** (BR-007): Given a bookmarked file, when the file is deleted and pruned, and then a file is restored at the same path and rescanned, then it is bookmarked again. While it is missing, the bookmark is not listed and not counted.
- **AC-23** (BR-007): Given `PUT` or `DELETE /api/media/{media_id}/bookmark` for an unknown id, a media id not in the viewer's result set, or a non-integer id, then the response is 404 or 422 and no row changes. Repeating a `PUT` or a `DELETE` gives the same final state.
- **AC-24:** Given the bookmark request fails (server stopped, or a 4xx or 5xx), when the star was clicked, then the star reverts to its previous state and an inline error message is shown.

**Safety**
- **AC-25** (BR-009): Given a bookmark `PUT` or `DELETE` with a non-JSON content type, a foreign `Origin` (`http://evil.example`), or a `Host` other than `127.0.0.1:<port>` or `localhost:<port>`, then it gets 403 and no row changes. The same request from the viewer page succeeds.
- **AC-26** (BR-004, BR-008): Given hostile file names (`<script>`, quotes, `&`), they stay escaped in every attribute and text position of the new markup: cards, group labels, filter inputs pre-filled from the URL, and pagination links. A `q` value containing `"><script>` is escaped in the input value and the links. Files under `output_dir` or the reference folders are not listed.

**Duplicates and compatibility**
- **AC-27** (BR-002 amended): Given two media rows with the same sha256 where one is `failed` or `skipped`, when `duplicate_groups` or `photos-finder duplicates` runs, then that pair is not reported. Two `processed` or `matched` rows with the same sha256 still are.
- **AC-28:** Given the static report (`photos-finder report`), its output and all existing report tests are unchanged. `search_matches` keeps its signature and behaviour. `find` is unchanged.
- **AC-29:** Given the viewer with a library of 10,000 matched photos and 500 videos (seeded), when any page is requested, then the server responds within 1.5 s on the CI runner. Grouping is not recomputed from scratch per request when the database hasn't changed. The test is marked so it can be tuned; it is not a micro-benchmark.

**Tests and markup hooks**
- **AC-30:** Every card has the class `card` and the attributes `data-path`, `data-type`, `data-media-id` and `data-group` (empty for groups of one). The bookmark control has `data-bookmarked="true"/"false"`. The CR-001 tests that pinned one card per match or 1000 cards on one page are updated to the new contract. The browser tests cover:
  - search, type and bookmark filters through the URL;
  - pagination and page size;
  - star toggling;
  - group adjacency.

## 6. Edge cases and error handling

| Case | Expected behaviour | AC |
|------|--------------------|----|
| No matches at all | Empty-state message ("No matches yet — run a scan"), no pagination controls, 200 | AC-15 |
| Filters match nothing | "No results for these filters" with a link that clears them | AC-16–18 |
| Bookmarked file later becomes `failed`/`skipped` | Not listed (BR-008), bookmark row kept | AC-22 |
| Video with a NULL `timestamp` only | Uses the best-similarity match, and no timestamp is shown | AC-3 |
| Photo missing perceptual hashes (hashing failed) | Grouped only by sha256 | AC-7 |
| Copy members of different media types (photo sha256 equals a video's) | Impossible in practice. If it happens, they are grouped by sha256 like any other | AC-4 |
| Group member is internal (under output/reference) | Excluded before grouping | AC-26 |
| Database changed mid-session (scan running) | Next request reflects the new data, and the group cache is invalidated | AC-29 |
| Unicode or spaces in paths, `q` with `%` or `_` | Matched literally (escaped LIKE), escaped in HTML | AC-16, AC-26 |
| Very long group (e.g. 300 copies) | Its own page, labelled with the count | AC-13 |
| Two browser tabs toggle the same star | The final state is the last request; idempotent API | AC-23 |

## 7. Current implementation (from the codebase map)

- **Viewer:** web/app.py:16-60 serves one route that loads all matches and renders f-string cards. Client-side JS filters with `#q`/`#t`. `/thumbnails` StaticFiles mount at :20 (kept). Escaping is in place (BR-004). It does not call `filter_internal_matches`.
- **Data:**
  - `media` has `hash` (sha256), `phash`, `ahash`, `dhash`, `media_type`, `scan_status` and `modified_time`. Hashes are written only for matched files, and perceptual hashes only for matched images (scan.py:130-137).
  - `matches` stores one row per face per sampled frame, with `timestamp` for videos and NULL for images.
  - `upsert_media` COALESCEs old hashes (db.py:103-146). With BR-002/BR-008 filtering by status, stale hashes on non-processed rows are excluded.
- **Queries:**
  - `search_matches` (db.py:335-367) is shared with the static report and `find`, so it stays unchanged and a new method is added.
  - `duplicate_groups` (db.py:369-380) lacks a status filter.
  - `Database.__init__` runs the schema script on every open, so a `CREATE TABLE IF NOT EXISTS bookmarks` needs no migration.
- **Reuse:**
  - `filter_internal_matches` / `is_internal_path` / `safe_resolve` (reports/generator.py:209-228);
  - `html.escape`;
  - the parameterized-SQL pattern;
  - test helpers `seed_media` (needs a phash/dhash parameter), `parse_page`/`card_paths` (keyed on `.card`/`data-path`, kept), `web_page`, and the `live_server`/`chromium_page` fixtures.
- **Not present:** a Hamming-distance helper; pagination, bookmark or write routes.
- **Tests pinning the old viewer:**
  - tc48 (one card per match) and tc52 (1000 cards on one page) in tests/test_web_app.py;
  - tc56, tc73 and tc74 in tests/e2e/test_web_browser.py (client-side `#q`/`#t`).
  - The static report tests must stay unchanged.

## 8. Solution options

### Option A — Server-rendered pages with a cached group index (recommended)
- **Approach:**
  - A new `Database.viewer_items()` query returns one row per matched media file, with the chosen representative match (BR-006), status filtering (BR-008) and bookmark state.
  - A pure `photos_finder/web/grouping.py` builds copy groups (BR-005) with union-find. It buckets by sha256 first, then compares perceptual hashes using a prefix-bucketed or BK-tree index, so the comparison is not n².
  - The result is cached in memory and keyed by a cheap "database changed" token (the `PRAGMA data_version` counter plus the max `media.id`/`scanned_at`).
  - Pagination is computed over groups in Python after sorting and filtering.
  - HTML stays f-strings, like today.
  - A small inline script handles the star (fetch `PUT`/`DELETE`) and the page-size and filter forms (plain GET forms, so the URL carries the state).
  - The bookmark API lives in the same FastAPI app, with a BR-009 dependency guarding state-changing routes.
- **Reuses:** the FastAPI app, the `/thumbnails` mount, `filter_internal_matches`, the escaping approach and the test helpers.
- **Effort / risk:** medium. Most of the logic sits in pure functions (grouping, pagination and parameter parsing), which are easy to unit-test.
- **Trade-offs:** the first request after a scan pays the grouping cost (target < 1.5 s at about 10k matched files). The cache is per process, which is fine for a single-user local server.

### Option B — JSON API plus client-side rendering
- **Approach:** `/api/items?page=…` returns JSON, and a hand-written JS app renders cards, groups and pagination.
- **Trade-offs:** cleaner for future UI work, but much more JavaScript with no build step, and almost every criterion would need browser tests rather than TestClient tests. Escaping moves into JS. It's a bigger CR for the same user value.

### Option C — Precompute groups at scan time
- **Approach:** store a `copy_group_id` on `media` during or after each scan, and page purely in SQL.
- **Trade-offs:** fastest pages, but it couples the scanner to viewer policy. Changing `copy_max_distance` would need a regroup command, and existing databases would need a backfill. Option A's cache gets most of the speed without these costs.

**Chosen:** Option A. Server-rendered pages keep the testing mostly on TestClient and keep escaping in Python, where BR-004 is already enforced. The pure grouping and pagination modules are unit-testable, and the cache meets the performance target without coupling the scanner.

## 9. Tasks

1. [ ] **T1 — Schema and data access:**
   - add the `bookmarks(path TEXT PRIMARY KEY, created_at)` table and any needed index;
   - add `Database.viewer_items(...)` (representative match per file, status filter, bookmark flag), `set_bookmark(path, on)` and `bookmark_count()`;
   - add the status filter to `duplicate_groups`.

   Files: photos_finder/database/schema.py, photos_finder/database/db.py. Satisfies AC-1–3, AC-21–23, AC-27, AC-28.
2. [ ] **T2 — Config:** add a `viewer` section with `copy_max_distance` (default 4, range 0–16). Files: photos_finder/config/settings.py, config.example.yaml. Satisfies AC-9.
3. [ ] **T3 — Grouping module:**
   - a Hamming-distance helper on hex hashes;
   - union-find copy grouping per BR-005, with sub-quadratic candidate search;
   - in-group ordering.

   Files: photos_finder/web/grouping.py (new). Satisfies AC-4–10.
4. [ ] **T4 — Query parsing and pagination:**
   - pure functions that validate and normalise `page`, `per_page`, `sort`, `type`, `q` and `bookmarked` (AC-15 defaults);
   - group-aware pagination (AC-11, AC-13);
   - sorting (AC-14).

   Files: photos_finder/web/paging.py (new). Satisfies AC-11–19.
5. [ ] **T5 — Viewer page:** rewrite `GET /`, covering:
   - header (counts, bookmark count);
   - filter, sort and page-size form (GET);
   - cards with the AC-30 attributes;
   - group labels;
   - pagination nav;
   - empty states;
   - escaping everywhere;
   - internal-path filtering;
   - the group cache keyed by the database-change token.

   Files: photos_finder/web/app.py. Satisfies AC-1–19, AC-26, AC-29, AC-30.
6. [ ] **T6 — Bookmark API and write guard:**
   - `PUT`/`DELETE /api/media/{media_id}/bookmark`;
   - a BR-009 guard dependency reusable by CR-3;
   - the inline star script with optimistic toggle, revert and error message.

   Files: photos_finder/web/app.py (or photos_finder/web/api.py). Satisfies AC-20, AC-23–25.
7. [ ] **T7 — Docs:**
   - docs/schema.md (bookmarks table);
   - README viewer section;
   - the web/app.py docstring;
   - .factory/conventions.md (web module layout, write-guard pattern).

   Satisfies AC-30.

## 10. Risks, side effects, migration

- **Visible behaviour change:** the viewer shows far fewer cards (one per file, not one per face or frame), and copies sit together. The static report is unchanged and still lists one card per match.
- **New table:** `bookmarks` is created automatically on first open (`CREATE TABLE IF NOT EXISTS`), with no migration. Bookmarks for files that no longer exist stay in the table silently (BR-007). CR-3's delete removes the bookmark with the file.
- **`duplicates` output:** pairs involving failed or skipped files disappear.
- **First write endpoint on the local server:** guarded by BR-009. The server stays bound to 127.0.0.1.
- **Performance:**
  - grouping cost lands on the first request after a scan;
  - the target is 1.5 s at about 10k matched photos;
  - pages no longer load every match at once, which is an improvement for large libraries.
- **False groupings:** with `copy_max_distance` = 4 on both phash and dhash, unrelated photos are very unlikely to group. Heavy crops or edits of the same photo won't group, which is intended ("same photo at different resolution").
- **Tests:** CR-001's locked viewer tests (tc48, tc52, tc56, tc73, tc74) are rewritten in this CR's tests stage. The helpers `visible_paths`/`thumbnails_loaded` keep their defaults, because the static report tests share them.

## 11. Open questions

None. Confirmed by the user at checkpoint 1: BR-009 write protection, default page size 50, `copy_max_distance` = 4.
