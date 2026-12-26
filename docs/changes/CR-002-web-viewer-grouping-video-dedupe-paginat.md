# CR-002: Web viewer: grouping, video dedupe, pagination, bookmarks

| | |
|---|---|
| Status | Delivered |
| Branch | cr/002-web-viewer-grouping-video-dedupe-paginat |
| Date | 2026-12-26 |
| Spec | `.factory/runs/CR-002-web-viewer-grouping-video-dedupe-paginat/spec.md` |
| Review | `.factory/runs/CR-002-web-viewer-grouping-video-dedupe-paginat/review.md` |

## Change request

Items 1, 2 and 4 of the user's feedback: the viewer should group the same or similar photos together, show only the first appearance of the face in a video, and offer bookmarks and pagination. The viewer is the local web server (`photos-finder web`). The static `results.html` stays a simple summary. Two items carried over from CR-001: `duplicate_groups` is filtered by status, and the browser tests are updated for the rebuilt viewer.

## What was built

- **One card per file.** A photo's card uses its best match. A video's card uses its earliest-timestamp match, shows the time as `m:ss`, and scores with the video's best similarity (BR-006).
- **Copy grouping.** Copies sit side by side under "Same photo · N copies". Files are copies when their sha256 is equal, or, for photos, when both phash and dhash are within `viewer.copy_max_distance` (default 4, range 0-16). Groups are transitive and never split across pages. Videos group only when byte-identical (BR-005, ADR-006).
- **Paged, filtered viewer.** `GET /` takes `q`, `type`, `bookmarked`, `sort` (best match, newest file, path), `per_page` (10, 20, 50, 100, 200; default 50) and `page`. All state is in the URL, and invalid values fall back to defaults with a 200. Files under the output and reference folders are hidden (BR-008). Empty states are shown when nothing matches (ADR-005).
- **Bookmarks.** A star on each card toggles in place through `PUT`/`DELETE /api/media/{id}/bookmark`. Bookmarks are stored by file path in a new `bookmarks` table, so they survive rescans and pruning (BR-007, ADR-007). The header shows a bookmark count and there is a "Bookmarked only" filter.
- **Write guard.** `guard_writes` is a reusable dependency: JSON content type, local Host, same Origin, otherwise 403 (BR-009, ADR-008).
- **`duplicate_groups` / `photos-finder duplicates`** now consider only `processed` or `matched` media (BR-002 amendment).
- **Card hooks.** Every card has the class `card` and `data-path`, `data-type`, `data-media-id` and `data-group`. The star has `data-bookmarked`.
- **Docs.** `docs/schema.md`, README, `docs/architecture.md`, `config.example.yaml`, `.factory/conventions.md`.

### Where the build differs from the spec

- **Near-duplicate search is all-pairs, not sub-quadratic.** The user accepted this at an escalation. It uses numpy in tiles: 0.15 s at 10,000 photos and 1.1 s at 30,000. It grows with the square of the number of distinct hashes (ADR-006).
- **A hash counts as missing unless it is 1-16 plain hex digits.** A signed hash used to crash grouping and make every page return 500.
- **HTML lives in a new `web/render.py`**, not in `app.py`.
- **Cache key:** the group cache is keyed on each listed row's (id, path, type, sha256, phash, dhash), not on `PRAGMA data_version`. Every request still runs the `viewer_items()` query.
- **`viewer_items()` takes no filter arguments.** It returns `(rows, total)` because locked TC-2 unpacks a total. Filters, ordering and paging run in `app.py` and `paging.py`.
- **Path sort** compares the lower-cased path first, then the exact path.
- **The group label** always reads "Same photo", even for byte-identical videos.
- **The Origin check is strict:** it must equal `http://<Host header>`.
- **The header bookmark count** is counted from the listed, non-internal rows, not from `Database.bookmark_count()`, which cannot exclude the app's own folders. The browser adds or subtracts 1 on a click.
- **The internal-folder filter is reimplemented** in `_GroupCache._build` using `is_internal_path`, instead of calling `filter_internal_matches`.
- **Docs gap:** three "read-only" descriptions remain (`photos-finder web --help`, `web/__init__.py`, `.factory/conventions.md` line 7).

## Why this approach

Option A: server-rendered pages with a cached group index (ADR-005). The alternatives were a JSON API with client-side rendering (more untested JavaScript, escaping moved into JavaScript) and grouping precomputed at scan time (couples the scanner to viewer policy, needs a backfill). Related decisions: ADR-006 (near-duplicate search), ADR-007 (bookmarks by path), ADR-008 (write guard).

## Where it lives in the code

| Concern | Location (file → symbol) |
|---------|--------------------------|
| `bookmarks` table | `photos_finder/database/schema.py` → `SCHEMA` (`bookmarks`) |
| One row per file with representative match (BR-006, BR-008) | `photos_finder/database/db.py` → `Database.viewer_items`, `LISTED_STATUSES` |
| Bookmark storage and lookups (BR-007) | `photos_finder/database/db.py` → `Database.set_bookmark`, `listed_media_path`, `bookmark_count` |
| `duplicate_groups` status filter (BR-002 amended) | `photos_finder/database/db.py` → `Database.duplicate_groups` |
| `search_matches` unchanged except the shared status constant | `photos_finder/database/db.py` → `Database.search_matches` |
| `viewer.copy_max_distance` config | `photos_finder/config/settings.py` → `ViewerConfig`, `AppConfig.viewer`; `config.example.yaml` → `viewer` |
| Copy grouping (BR-005) | `photos_finder/web/grouping.py` → `build_groups`, `_close_pairs`, `_popcount`, `_parse_hash`, `_within`, `_UnionFind`, `hamming_distance` |
| Query parsing, sorting, group-aware pagination | `photos_finder/web/paging.py` → `parse_params`, `order_groups`, `_rank_key`, `paginate`, `ViewerParams`, `PageSlice` |
| HTML, escaping, inline star script | `photos_finder/web/render.py` → `render_page`, `render_card`, `render_groups`, `render_form`, `render_nav`, `page_url`, `clock`, `SCRIPT`, `STYLE` |
| Viewer route, filters, internal-folder hiding | `photos_finder/web/app.py` → `create_app` (`index`), `_GroupCache._build`, `_card` |
| Group cache | `photos_finder/web/app.py` → `_GroupCache`, `_Snapshot` |
| Bookmark API | `photos_finder/web/app.py` → `create_app` (`set_bookmark`, `add_bookmark`, `remove_bookmark`), `MEDIA_ID` |
| Write guard (BR-009) | `photos_finder/web/app.py` → `guard_writes`, `LOCAL_HOST` |
| `perf` pytest marker | `pyproject.toml` |
| Docs | `docs/schema.md`, `README.md`, `docs/architecture.md`, `.factory/conventions.md` |

## Business rules introduced or changed

| ID | Rule |
|----|------|
| BR-002 (amended) | `duplicate_groups` and `photos-finder duplicates` consider only `processed` or `matched` media. |
| BR-004 (location) | HTML escaping now lives in `web/render.py`. |
| BR-005 | Copy rule: same sha256, or photos with phash and dhash both within `copy_max_distance`; transitive; videos by sha256 only. |
| BR-006 | One card per file: best match for photos, earliest timestamp for videos. |
| BR-007 | Bookmarks belong to a path and survive rescans and pruning. |
| BR-008 | The viewer lists only `processed` or `matched` media with matches, and hides the app's own folders. |
| BR-009 | State-changing requests need JSON, a local Host and a same Origin, or get 403. |

## Tests

486 passed and 1 skipped (the real-model smoke test) in the final gate. Total coverage 95.75%, changed lines 98.65%. Ruff and mypy are clean.

| Test file | What it proves |
|-----------|----------------|
| `tests/test_web_viewer.py` | One card per file, video timestamps, copy grouping, filters, sorting, paging, URL state, escaping and the group cache through TestClient (AC-1 to AC-19, AC-26, AC-28, AC-29) |
| `tests/test_web_grouping.py` | `build_groups`: sha256 and perceptual grouping, transitivity, thresholds, videos by sha256 only |
| `tests/test_web_paging.py` | `parse_params` defaults and `paginate`: no repeats, groups never split, oversized groups, clamping |
| `tests/test_web_bookmarks.py` | Bookmark API: toggling, idempotence, 404/422 for bad ids, survival across rescan and prune, `guard_writes` 403 cases |
| `tests/test_web_bookmark_ids.py` | Ids such as `1%0A` and non-ASCII digits are refused on PUT and DELETE, and no row is stored (unlocked) |
| `tests/test_grouping_hash_parsing.py` | Malformed hashes (sign, `0x`, whitespace, too long) count as missing; the numpy < 2 popcount path (unlocked) |
| `tests/test_grouping_skewed_perf.py` | Planted close pairs and skewed hashes still group, within time (unlocked) |
| `tests/test_web_viewer_perf.py` | Pages respond within 1.5 s at 10,000 photos and 500 videos, and grouping is cached (marker `perf`) |
| `tests/test_database_viewer.py` | `viewer_items` ranking and bookmark flag |
| `tests/test_database_lifecycle.py` | Bookmarks survive rescan, `--full-scan` and pruning |
| `tests/test_database.py` | `duplicate_groups` ignores `failed` and `skipped` rows |
| `tests/test_cli.py` | `photos-finder duplicates` output after the status filter |
| `tests/test_config.py` | `viewer.copy_max_distance` default and the 0-16 range |
| `tests/test_report_compat.py` | The static report and `search_matches` are unchanged |
| `tests/test_web_app.py` | Updated CR-001 tests (one card per file, paging instead of 1000 cards); escaping tests keep their intent |
| `tests/e2e/test_web_browser.py` | Chromium: URL filters, pagination, page size, star toggling and revert on failure, group adjacency, hostile names |
| `tests/helpers/db_seed.py`, `tests/helpers/viewer.py`, `tests/helpers/web.py`, `tests/conftest.py` | Seeding with hashes, viewer parsing helpers, live-server fixtures |

## Side effects and compatibility

- The viewer shows far fewer cards (one per file, 50 per page). Search and type filtering moved from browser JavaScript to GET parameters.
- The static `results.html`, the markdown report, `search_matches` and `find` are unchanged.
- `photos-finder duplicates` no longer reports pairs that involve `failed`, `skipped` or `pending` rows.
- The `bookmarks` table is created on open; no migration. Bookmarks of vanished files stay in the table, unlisted.
- A config with `viewer.copy_max_distance` outside 0-16 fails to load.
- These are the server's first write endpoints. It is still bound to 127.0.0.1 and has no CORS middleware.
- Malformed hash values in existing databases are treated as missing.
- Performance: grouping is rebuilt when a grouping input changes, so during a scan that can be every request. A rebuild also resolves the internal folders for every row (about 0.69 s at 10.5k rows, measured by a critic), which leaves less headroom under the 1.5 s target.
- `grouping.py` imports numpy at runtime. It was already a declared dependency.

## Follow-ups

1. Replace the "read-only" text in `photos-finder web --help` (`cli/app.py:224`), `web/__init__.py` and `.factory/conventions.md:7`.
2. Call `filter_internal_matches`, or resolve the internal folders once per rebuild.
3. Return the current bookmark count from PUT/DELETE instead of adding or subtracting 1, to avoid drift with two tabs.
4. Join pairs inside `_close_pairs` per tile instead of storing them all.
5. Delete the unreachable branches in `grouping.py`.
6. Move the filter predicate into `paging.py`.
7. Add the three unlocked test files to the test plan.
8. Nits: `hamming_distance` validation, the `RowSignature` alias, the inferred triangular flag, the path sort casing, the `confirm` shadowing in the inline script.
9. If libraries much larger than about 30,000 matched photos are expected, revisit the all-pairs search (ADR-006).
