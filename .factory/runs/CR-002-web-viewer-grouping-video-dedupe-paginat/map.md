# CR-002 codebase map

## Summary
- The web viewer is one FastAPI route (`GET /`) in photos_finder/web/app.py:16-60. It loads every match (`search_matches(limit=100000)`), builds cards by f-string, and filters client-side with `#q`/`#t`. It has no pagination, grouping, bookmarks or write routes.
- Hashes exist only for matched media: sha256 only when `result.matches` is non-empty, phash/ahash/dhash only for matched images (photos_finder/scanner/scan.py:130-137). Videos and unmatched files have NULL hashes. Similar-photo grouping therefore has no data outside matched images unless the scan changes. No Hamming-distance helper exists.
- `duplicate_groups` has no scan_status filter (photos_finder/database/db.py:369-380), while `search_matches` does (db.py:344). `upsert_media` COALESCEs old hashes (db.py:103-146), so stale rows can be grouped.
- Video matches are one row per face per sampled frame with `timestamp` (scanner/processor.py:104-134), so "first instance per video" is min(timestamp) per media_id. Image matches have NULL timestamp (processor.py:81).
- Many tests pin the current unpaginated, one-card-per-match page (tests/test_web_app.py tc48 and tc52, tests/e2e/test_web_browser.py, shared helpers). The static results.html tests must stay unchanged.

## Affected areas (file → symbol, why)
- photos_finder/web/app.py → `create_app`, `index` (lines 16-58): rewrite for pagination, grouping, video dedupe and bookmarks.
  - `/thumbnails` StaticFiles mount at line 20; keep it.
  - Cards are `<article class="card" data-path data-type>` (line 36).
  - Inline JS filter uses `#q`, `#t`, `.card`, `dataset.path`, `dataset.type` (lines 54-57).
  - `ensure_output_dirs` runs at app creation (line 19). Each request opens a new `Database` (line 24).
  - The module docstring says "read-only" (line 1) and must be updated once bookmark writes exist.
  - `index` does NOT call `filter_internal_matches`, so output and reference paths can appear in the web page.
  - The per-card loop (lines 28-43) is the CR-3 delete seam. A delete action would key on the media id, available as `m.media_id` via `m.*`.
- photos_finder/cli/app.py → `web` (lines 218-226): `uvicorn.run(create_app(loaded), host="127.0.0.1", port=8765)`, no auth. Test: tests/test_cli.py:14-22 (tc53). It monkeypatches `uvicorn.run`, so it is unaffected unless the `create_app` signature changes.
- photos_finder/cli/app.py → `duplicates` (lines 157-164): the only caller of `duplicate_groups`.
- photos_finder/cli/app.py:146 → `find`: a caller of `search_matches`.
- photos_finder/database/db.py → `search_matches` (335-367): filters scan_status IN (processed, matched), ORDER BY similarity DESC, LIMIT only. It has no OFFSET, count or sort key. Callers: web/app.py:25, reports/generator.py:21 and :99, cli/app.py:146. Changing its signature affects all of them, and the static report shares this path. Add a new method rather than altering it.
- photos_finder/database/db.py → `duplicate_groups` (369-380): GROUP BY hash over all media with hash NOT NULL, HAVING count > 1, GROUP_CONCAT(path). Add `scan_status IN ('processed','matched')` (deferred item 12, docs/changes/CR-001-automation-and-end-to-end-test-suite.md:126-136).
- photos_finder/database/db.py → `stats()` (316-333): feeds the web header.
- photos_finder/database/db.py → `Database.__init__` (49-55): runs `executescript(SCHEMA)` on every open, so a new `CREATE TABLE IF NOT EXISTS` bookmarks table needs no migration.
- photos_finder/database/schema.py:16-49: tables `media` (path, hash=sha256, phash, ahash, dhash, media_type, scan_status, size, modified_time) and `matches` (media_id, identity_id, face_index, similarity, timestamp, frame_number, thumbnail_path). Indexes at :67-75 (idx_media_hash, idx_media_status, idx_matches_similarity, idx_matches_media). There is no index on phash/ahash/dhash and no bookmark table.
- photos_finder/scanner/scan.py:130-153: where hashes are written. Hashing unmatched media would be a scan change (out of CR-2 scope unless confirmed).
- Docs: docs/business-rules.md BR-002 (matches only for processed/matched) and BR-004 (HTML escaping in `/`; app.py:32-39 escapes path, name, media_type). docs/schema.md for the new table. README.md:56-59 and :80 for `photos-finder web`.

## Reuse candidates
- Query pattern: db.py:335-367 `search_matches` builds WHERE from fixed fragments with bound params. Follow it for a new paged method (`LIMIT ? OFFSET ?` plus a COUNT, deterministic ORDER BY with a tiebreaker).
- `Database.duplicate_groups` for exact sha256 grouping, once status-filtered.
- Hashing: photos_finder/utils/files.py:38 `sha256_file`. photos_finder/vision/hashing.py:12-31 `perceptual_hashes` returns hex strings and swallows all exceptions (imagehash is imported lazily). Hamming distance on the hex strings must be written new (grep for hamming/bit_count/hex_to_hash found nothing).
- Internal-path filter: photos_finder/reports/generator.py:209 `filter_internal_matches`, :214 `is_internal_path`, :228 `safe_resolve`, :186 `relative_to_report`. The report uses them (lines 21, 99). Reuse them in the viewer if decided.
- Thumbnail naming: processor.py:61 (`{sha1}_{index}.jpg`), processor.py:126 (video keys include frame). web/app.py:32 uses only the file name under `/thumbnails`.
- `html.escape` (imported at web/app.py:5) for all interpolated values (BR-004).
- Test seeding: tests/helpers/db_seed.py:50 `seed_media` (status default `processed`, `sha256`, `timestamp`, `faces`, `media_type` params; no phash/ahash/dhash param). `OK_STATUSES` at :152, and `prune` at :39 shows the Database wrapper pattern.
- Test hooks: tests/helpers/html_tools.py:12-22 (`parse_page`, `Page.cards()`, `card_paths()` select class `card` and read `data-path`). tests/helpers/web.py:12-24 (`web_page`, TestClient) and :43-50 (`listed_in_report`). Keeping `.card`/`data-path` minimizes churn.
- Not found (searched paginat, bookmark, group, offset, favorite, hamming, bit_count, imagehash, session, cookie): no existing pagination, grouping, bookmark, similarity or write-route code. No JS bundle or template engine in use. Jinja2 is declared at pyproject.toml:22 but unused; HTML is f-strings (web/app.py, reports/generator.py:130-181).

## Conventions to follow
- (.factory/conventions.md)
  - Parameterized SQL only, with fixed fragments for the WHERE builder.
  - DB writes go through `Database` methods with an immediate commit.
  - Schema is `CREATE ... IF NOT EXISTS` in photos_finder/database/schema.py. No migration framework (docs/schema.md).
  - HTML escaping per BR-004.
  - Inline HTML via f-strings, no Jinja.
- BR-002: only processed/matched media count as matches. This is the rule `duplicate_groups` must adopt.
- Tests are plain pytest functions (tests/conftest.py) with an offline and socket-guard fixture (`_offline_isolation`).
- Quality gates (.factory/config.json): `uv run python -m pytest -q`, ruff, mypy on photos_finder, coverage min_changed 80 with enforcement. CI says 75 (CR-001 follow-up 13).

## Existing tests and infrastructure
- Tests pinning the current web UI (need updates):
  - tests/test_web_app.py: tc44a/b, tc45a/b, tc46, tc47 (escaping; `.card`, a, small, img, data-path, data-type; security-relevant, keep the contract); tc48 (line 123-137, one card per match, 3 cards for 2 files); tc49-50 (thumbnail route, keep); tc51 (line 189, zero cards); tc52 (line 200-207, 1000 cards untruncated, conflicts with pagination).
  - tests/e2e/test_web_browser.py: tc56 (line 35, hostile name, `#q`, `.card`), tc73 (line 60, `#q` and `#t`, synchronous `visible_paths` right after fill, will race if filtering becomes server-side), tc74 (line 88, server cycle). Selector uses are at lines 48-52, 75, 79-84, 99-100.
  - tests/helpers/browser.py:101-118 `visible_paths(page, selector=".card")` and `thumbnails_loaded` (`.card img`). They are shared with tests/e2e/test_report_browser.py, so do not change their defaults.
  - tests/test_reports.py:30-41 (tc31, parametrized web surface), :55, :74-77, :115.
  - tests/test_scan_match_lifecycle.py:51, :122, :126-132 (tc26b, failed file absent from `/`).
- Must stay green, because the static report remains a simple summary: tests/e2e/test_report_browser.py (`.card`, `#search`, `#type`, lines 46, 69, 96), tests/test_reports.py, and tests/e2e/test_pipeline.py tc59.
- Duplicates tests:
  - tests/test_database.py:78-100 (tc86) seeds only status=processed, so the new filter is untested. Add a failed or skipped row sharing a hash.
  - tests/e2e/test_pipeline.py:118-127 (tc60d, count=2 for an identical pair) and :189-215 (tc64, a re-encoded twin is NOT listed, which pins the sha-only rule for the CLI `duplicates`).
  - tc63: empty output on an empty root.
- tests/test_database_lifecycle.py tc30 covers the `search_matches` status filter and can be extended for paging and bookmarks.
- Infrastructure: `chromium_page` and `live_server` fixtures in tests/helpers/browser.py (uvicorn in a thread on a free port). Browser tests need Chromium and fail rather than skip (`launch_chromium_or_fail`), so e2e changes can only be verified where Chromium is installed. tests/test_web_app.py via TestClient runs without Chromium.
- Gaps:
  - No tests for pagination, bookmarks, grouping, Hamming distance or threshold.
  - tests/test_files.py tc85 covers identical images and junk input only.
  - No test asserts schema contents.
  - phash/ahash/dhash cannot be seeded, so `seed_media` needs an extension for similarity tests.

## Risks and fragile areas
- Stale hashes: `upsert_media` COALESCEs sha256 and the perceptual hashes (db.py:103-146), so a file that later fails, is skipped or stops matching keeps its old hash. This is why `duplicate_groups` needs the status filter.
- Hash coverage: similar-photo grouping only sees matched images, and videos never have a phash.
- Shared query path: changing `search_matches` changes the static report, the CLI `find` and the web page together.
- Internal paths: output and reference paths can show in the web page, because it skips `filter_internal_matches`.
- Security: a first write endpoint (bookmarks) on an unauthenticated local server (127.0.0.1:8765). Keep escaping (BR-004) and bound params, and validate ids. Any future delete (CR-3) will need the same care, so give each card a stable media id attribute.
- Bookmark lifecycle: a bookmark tied by foreign key to media would be deleted with the row when pruned. Media is upserted by path, so a path key survives rescans.
- Client-side filter (`#q`, `#t`) only sees the current page once paginated. Filtering must move server-side or the e2e tests give misleading results.
- Perceptual similarity is O(n^2) without an index. phash/ahash/dhash are unindexed and exceptions are swallowed in `perceptual_hashes`.
- The `search_matches(limit=100000)` call loads everything today. It is a performance and memory risk for large libraries until paging is in place.
- Browser e2e can only be run with Chromium.

## Open questions for the requester
Removed because the code or request already answers them:
- Writable bookmark endpoint: the request asks for bookmarks in SQLite, so writes are implied.
- Stale-hash fix: the request specifies the scan_status filter.
- CLI `duplicates` stays sha-only: pinned by tc64.

1. Similarity definition: exact sha256 only (reusing `duplicate_groups`), or also perceptual near-duplicates? If the latter, which hash (phash/ahash/dhash), what Hamming threshold, and should it be a config key?
2. Should unmatched photos be hashed too? Today only matched media have hashes. Hashing them needs a scan change and a rescan, and adds scan time. Or is grouping among matched media enough?
3. Group display: one card per group with its members listed, or separate cards placed next to each other?
4. Images with several matched faces: one card per media file or one per match? tc48 currently asserts one per match. Does the video rule (one per video) extend to images?
5. Video rule: is "first" the earliest timestamp of any matched face in the video (one card per video)? How should a match with a NULL timestamp be handled?
6. Bookmarks: keyed per media file (path) or per match row? Should they survive rescans and pruning of the media row?
7. Pagination: page size, default sort (similarity DESC with a path tiebreaker, or another key), and should the filters (`#q`, `#t`) become server-side query parameters? May tc52 (1000 cards on one page) be replaced by paging assertions?
8. Should the web viewer hide output and reference paths like the reports do (`filter_internal_matches`), or show them?
