# CR-002 test plan

Traceability: every acceptance criterion has at least one positive test; every business rule and error path has a negative test.

Conventions used below. `seed_media`, `seed_identity`, `open_db`, `query`, `count`, `prune`, `matched_paths` come from tests/helpers/db_seed.py. `make_config` and `ScanEnv` come from tests/helpers/scan_env.py. `web_page`, `test_client`, `report_texts` come from tests/helpers/web.py. `parse_page` (`cards()`, `card_paths()`, `by_tag()`, `text_in()`, `attribute_names()`) comes from tests/helpers/html_tools.py. Fixtures `scanned_env`, `make_scan_env`, `cli_env` come from tests/conftest.py. `live_server`, `chromium_page`, `visible_paths`, `thumbnails_loaded` come from tests/helpers/browser.py. "Guarded client" means the extended `test_client(config, base_url="http://127.0.0.1:8765", raise_server_exceptions=False)` and headers `Content-Type: application/json`, `Host: 127.0.0.1:8765`, optional matching `Origin`. Bookmark API means `PUT` or `DELETE /api/media/{id}/bookmark`; any 2xx counts as success because the spec gives no code. "404 or 422" is the spec's refusal for bad ids.

## Coverage matrix

| AC / BR | Positive | Negative | Edge |
|---------|----------|----------|------|
| AC-1 | TC-1, TC-2 | TC-9 | TC-7 |
| AC-2 | TC-3 | TC-3 (score is not the 3.5 s match's) | TC-8 |
| AC-3 | TC-4, TC-5 | TC-5 (NULL never beats a real timestamp) | TC-6 |
| AC-4 | TC-12 | TC-11 | TC-35 |
| AC-5 | TC-13, TC-14 | TC-16 | TC-15 |
| AC-6 | TC-16 | TC-16 | TC-15 |
| AC-7 | TC-17, TC-21 | TC-20 | TC-18, TC-19 |
| AC-8 | TC-22 | TC-22 | TC-23 |
| AC-9 | TC-24, TC-26 | TC-27 | TC-25 |
| AC-10 | TC-28 | - | TC-29 |
| AC-11 | TC-30 | - | TC-31 |
| AC-12 | TC-32 | TC-40 | TC-32 |
| AC-13 | TC-33 | - | TC-34, TC-35 |
| AC-14 | TC-36 | TC-40 | TC-37 |
| AC-15 | TC-41 | TC-38, TC-39, TC-40, TC-42 | TC-39 |
| AC-16 | TC-43 | TC-45, TC-46 | TC-44 |
| AC-17 | TC-47 | TC-40 | - |
| AC-18 | TC-48 | TC-46 | TC-49 |
| AC-19 | TC-50, TC-51, TC-92 | TC-72 | TC-51 |
| AC-20 | TC-52, TC-53, TC-93 | - | TC-54, TC-96 |
| AC-21 | TC-55 | - | TC-54 |
| AC-22 | TC-56 | TC-57 | TC-54 |
| AC-23 | TC-58 | TC-59, TC-60 | TC-63, TC-97 |
| AC-24 | TC-94 | TC-94, TC-95 | TC-96 |
| AC-25 | TC-65, TC-93 | TC-66, TC-67, TC-68, TC-71 | TC-65 |
| AC-26 | TC-74 | TC-72, TC-73 | TC-73 |
| AC-27 | TC-75, TC-78 | TC-76 | TC-76, TC-77 |
| AC-28 | TC-79 | TC-80 | TC-79 |
| AC-29 | TC-81 | TC-80 | TC-82, TC-83, TC-64 |
| AC-30 | TC-84, TC-85, TC-86, TC-87, TC-88, TC-89, TC-90, TC-91 | - | TC-84 |
| BR-002 | TC-75, TC-78 | TC-76 | TC-77 |
| BR-004 | TC-72, TC-73, TC-87 | TC-72, TC-73 | TC-73 |
| BR-005 | TC-12, TC-13, TC-17, TC-21 | TC-16, TC-20 | TC-15, TC-18, TC-19, TC-25 |
| BR-006 | TC-1, TC-2, TC-3, TC-4, TC-5 | TC-9 | TC-6, TC-7 |
| BR-007 | TC-52, TC-55, TC-56 | TC-57, TC-60, TC-62 | TC-54, TC-61 |
| BR-008 | TC-74 | TC-9, TC-10, TC-11 | TC-74 |
| BR-009 | TC-65 | TC-66, TC-67, TC-68, TC-69, TC-70, TC-71 | TC-68 |

## Test cases

Rows marked `[REWRITES tcNN]` replace a pre-existing test (see "Pre-existing tests modified"). Rows marked `expect_red: false` are invariants (see "Invariants").

### Cards and dedupe

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-1 | positive | integration | AC-1 | One photo seeded with 3 faces, similarities 0.71, 0.82, 0.64, thumbnail_names t71.jpg, t82.jpg, t64.jpg (seed_media needs a per-face `similarities` list) | GET / via web_page, parse_page | Exactly one `.card` for the path; score reads 0.82; img src is /thumbnails/t82.jpg | tests/test_web_viewer.py |
| TC-2 | positive | integration | AC-1, BR-006 | Database with a photo at 0.71/0.82/0.64 (distinct thumbnail_path per match), a single-face photo at 0.5, and a failed and a skipped row that have matches | `db.viewer_items(...)` with default filters (paged query that also returns a total) | Two items; the failed and skipped rows are absent; the first photo carries similarity 0.82 and the 0.82 match's thumbnail_path; total is 2 | tests/test_database_viewer.py |
| TC-3 | positive | integration | AC-2 | One video with matches at timestamps 12.0, 3.5, 7.0, similarities 0.95, 0.70, 0.80, thumbnails t12/t3/t7 (seed_media needs per-face `timestamps`) | GET / | One card; img src /thumbnails/t3.jpg; card text contains 0:03; shown score is 0.95 (file's best, not the 3.5 s match's 0.70) | tests/test_web_viewer.py |
| TC-4 | positive | integration | AC-3 | One video, 3 matches all with timestamp None, similarities 0.6, 0.9, 0.7, thumbnails t6/t9/t7 | GET / | One card; img src /thumbnails/t9.jpg; score 0.9; no m:ss timestamp in the card text | tests/test_web_viewer.py |
| TC-5 | positive | integration | AC-3, BR-006 | V1 matches: (None, 0.99, tn), (20.0, 0.5, ta), (9.0, 0.6, tb). V2 matches: two at timestamp 4.0, similarities 0.5 (tc) and 0.8 (td) | GET / | V1 uses /thumbnails/tb.jpg and shows 0:09 although the NULL match has the best similarity; V2 uses /thumbnails/td.jpg and shows 0:04 (tie goes to higher similarity) | tests/test_web_viewer.py |
| TC-6 | edge | integration | BR-006 | Video with matches at timestamp 0.0 (sim 0.5), 3.5 (sim 0.9), NULL (sim 0.99) | GET / | One card using the 0.0 match's thumbnail, labelled 0:00, score 0.99; falsy 0.0 is not treated as missing | tests/test_web_viewer.py |
| TC-7 | edge | integration | BR-006, AC-1 | Photo P1 with two matches tied at 0.8 and different thumbnails. Photo P2 whose best match (0.9) has thumbnail_path NULL and a lower match (0.7) with a thumbnail | GET / three times | One card each, no 500. P1 shows the same thumbnail on every load. P2 has no img and does not borrow the 0.7 match's thumbnail | tests/test_web_viewer.py |
| TC-8 | edge | integration | AC-2 | Videos whose earliest matches are at 3.5, 59.9, 60.0, 125.0 s | GET / | Labels are 0:03, 0:59, 1:00, 2:05 (seconds truncated, no wrong minute carry) | tests/test_web_viewer.py |
| TC-9 | negative | integration | BR-008, AC-1 | 5 processed photos with 11 matches in total; a processed row with zero matches; failed and skipped rows with stale matches; a pending row with matches | GET / | Exactly 5 cards; nav total count is 5 (files, not 11 matches); none of the other rows appear | tests/test_web_viewer.py |
| TC-10 | negative | integration | BR-008 | Rows: ok (processed, 1 face), m (matched, 1 face), p (pending, stale match), n (processed, faces=0), f (failed), s (skipped) | GET / | Cards are exactly ok and m. `expect_red: false`, invariant (see Invariants) | tests/test_web_viewer.py |
| TC-11 | negative | integration | BR-008, AC-4 | Photo A processed with sha 'S' and phash/dhash 'p'; row B failed (variant: skipped) with the same sha and hashes, with a stale match | GET / | Only A is listed; its data-group is empty; no 'copies' label; B's path absent | tests/test_web_viewer.py |

### Copy grouping

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-12 | positive | integration | AC-4, BR-005 | /a/x.jpg and /b/x.jpg share sha256 S1 with no perceptual hashes; /c/other.jpg has S2 and a similarity ranking between the pair | GET / | The two copies are adjacent in document order with the same non-empty data-group; the unrelated card has empty data-group; 'Same photo · 2 copies' appears once | tests/test_web_viewer.py |
| TC-13 | positive | integration | AC-5, BR-005 | Photos A and B with different sha256, phash 'ffff000000000000' vs 'ffff00000000000f' (4 bits), dhash 3 bits apart (seed_media needs `phash`, `dhash`) | GET / | A and B adjacent, same non-empty data-group, label 'Same photo · 2 copies' | tests/test_web_viewer.py |
| TC-14 | positive | unit | AC-5, BR-005 | The Hamming helper in photos_finder/web/grouping.py | Called with identical hashes, 1 bit apart, 4 bits apart, 'ffffffffffffffff' vs '0000000000000000', 'ABCDEF0123456789' vs lowercase form, arguments swapped | 0, 1, 4, 64, 0 (hex case ignored), symmetric | tests/test_web_grouping.py |
| TC-15 | edge | unit | AC-6, BR-005 | Grouping with copy_max_distance 4; different sha256 pairs: (phash 4, dhash 4), (phash 4, dhash 5), (phash 5, dhash 0), (phash 0, dhash 5), (phash 5, dhash 5); bit flips built by a new `flip_bits(hex, n)` helper | Build groups | Only the (4, 4) pair groups; every other pair stays two singles (both hashes must be within the limit) | tests/test_web_grouping.py |
| TC-16 | negative | integration | AC-6 | Burst-like photo pairs with different sha256: (phash 5, dhash 0), (phash 0, dhash 5), (phash 5, dhash 5) | GET / | Both cards of each pair are shown, every data-group is empty, no 'copies' label | tests/test_web_viewer.py |
| TC-17 | positive | integration | AC-7, BR-005 | A and B share sha256; B and C differ in sha256 but are within 4 bits on phash and dhash; A and C have different sha256 and are 8 bits apart | GET / | One group of 3 (same data-group on A, B, C); label 'Same photo · 3 copies' | tests/test_web_viewer.py |
| TC-18 | edge | unit | BR-005 | Photos A, B, C, D in a chain: neighbours 4 bits apart, ends 12 apart, different sha256; unrelated E | Build groups on the given order and on shuffled orders | A, B, C, D form one group; E is single; membership identical for every input order | tests/test_web_grouping.py |
| TC-19 | edge | unit | BR-005, AC-7 | Photo N with NULL phash/dhash and unique sha256; two photos with NULL sha256 and NULL hashes; two photos with NULL sha256 whose phash and dhash are within 4 bits | Build groups | N is alone; the two all-NULL photos are two singles (NULL never equals NULL); the two with NULL sha256 but close hashes group | tests/test_web_grouping.py |
| TC-20 | negative | integration | AC-7 | Matched photos: P1 and P2 with NULL hashes; P3 with phash 'zzzz' and dhash ''; P4 with an 8-hex-char phash and P5 with a 16-hex-char one; all different sha256 | GET / | 200; every file appears exactly once; none are grouped; no 500 from the Hamming helper | tests/test_web_grouping.py |
| TC-21 | positive | unit | BR-005 | Photos P and Q with different sha256, phash within 4 bits, both with dhash missing; photos R and S with phash 5 bits apart and dhash missing | Build groups | P and Q group on the hash they have; R and S do not | tests/test_web_grouping.py |
| TC-22 | positive | integration | AC-8 | Videos V1 and V2 same sha256; V3 and V4 different sha256; identical phash/dhash seeded on all four; a photo whose phash/dhash equals theirs | GET / | V1 and V2 form one group labelled with 2 copies; V3, V4 and the photo each have an empty data-group | tests/test_web_viewer.py |
| TC-23 | edge | unit | BR-005 | A photo and a video with the same sha256; a photo and a video with different sha256 but identical phash/dhash | Build groups | The same-sha pair groups (spec edge table: grouped by sha256 like any other); the stray-hash pair does not | tests/test_web_grouping.py |
| TC-24 | positive | integration | AC-9 | make_config(viewer={'copy_max_distance': 0}); pair X identical phash and dhash, different sha256; pair Y phash 1 bit apart; pair Z identical sha256, no hashes | GET / | X grouped, Z grouped, Y not grouped | tests/test_web_viewer.py |
| TC-25 | edge | unit | AC-9 | Photo pairs with different sha256 at distance 0, 1, 16 and 17 on both hashes | Group with copy_max_distance 0, then 16 | At 0 only the distance-0 pair groups; at 16 the pairs at 0, 1 and 16 group and 17 does not; identical sha256 groups at 0 with no hashes | tests/test_web_grouping.py |
| TC-26 | positive | unit | AC-9 | AppConfig() and load_config on YAML files; config.example.yaml | Read the default; set viewer.copy_max_distance to 0 and 16; load a YAML with `viewer: {}` and one with no viewer section; load config.example.yaml | Default 4; 0 and 16 load; empty and missing sections give 4; config.example.yaml documents the key and loads as 4 | tests/test_config.py |
| TC-27 | negative | unit | AC-9 | YAML or AppConfig(viewer=...) with copy_max_distance -1, 17, 100, 4.5, 'abc' | load_config and AppConfig construction | Each raises a pydantic ValidationError (a ValueError) naming copy_max_distance | tests/test_config.py |
| TC-28 | positive | integration | AC-10 | Group G with members g1 (sim 0.60, /z/g1.jpg) and g2 (sim 0.90, /y/g2.jpg); singles s1 (0.80) and s2 (0.50) | GET /?sort=similarity and GET /?sort=path | Similarity: g2, g1, s1, s2 (group at its best member's position, members by similarity). Path: group at its smallest-path member's position and members path-ascending | tests/test_web_viewer.py |
| TC-29 | edge | unit | AC-10 | A group whose members rank 1st and 5th, singles ranking 2nd to 4th, for sort similarity, newest and path | Order items with the pure ordering function | Group at its best-ranked member's position, members adjacent and in sort order, singles follow; identical across repeated runs | tests/test_web_paging.py |

### Pagination, sorting and parameters

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-30 | positive | integration | AC-11 | 130 matched photos with distinct sha256, no hashes (bulk or plain seed) | GET /?per_page=50&page=1, 2, 3 | 50, 50, 30 cards; union of data-path is all 130 with no repeats; nav shows current page, total pages 3, total count 130; page 1 has next and no previous, page 2 both, page 3 previous and no next; the hrefs load the adjacent pages | tests/test_web_viewer.py |
| TC-31 | edge | unit | AC-11 | The pure paginator with 0, 1, 49, 50, 51, 130 single items at per_page 50 | Request every page | 0 pages for 0 items (no controls); 1 page for 1, 49, 50; 2 pages (50, 1) for 51; 3 pages (50, 50, 30) for 130; total_items equals the item count; ordering preserved, nothing repeated or missing | tests/test_web_paging.py |
| TC-32 | positive | integration | AC-12 | 260 matched photos | GET / with no per_page, then per_page 10, 20, 50, 100, 200, then 11, 199, 201 | Default gives 50 cards; allowed sizes give exactly that many cards on page 1; 11, 199, 201 give the 50-card default; the per_page select offers exactly 10, 20, 50, 100, 200 with the effective one selected | tests/test_web_viewer.py |
| TC-33 | positive | unit | AC-13 | per_page 50: 49 singles, a 4-copy group, 10 singles. Separately 50 singles then a 3-copy group | Build pages | First case: page 1 has 53 cards (49 plus the whole group, over by group size minus 1), page 2 has 10. Second case: page 1 has the 50 singles, page 2 the group. No group split, nothing repeated or missing | tests/test_web_paging.py |
| TC-34 | edge | unit | AC-13 | per_page 10: a group of exactly 10 cards; a group of 11 cards, each alone in the library | Build pages | One page of exactly 10; one page of 11; not split | tests/test_web_paging.py |
| TC-35 | edge | integration | AC-13, AC-4 | per_page=10 and a library of one 300-copy group (identical sha256) | GET /?per_page=10, then GET /?per_page=10&page=9999 | Page 1 holds all 300 cards; total pages 1; label reads 'Same photo · 300 copies'; page=9999 returns 200 with that same page | tests/test_web_viewer.py |
| TC-36 | positive | integration | AC-14 | Photos with equal-similarity pairs and distinct modified_time values (seed_media needs `modified_time`); /m/b.jpg and /m/a.jpg both sim 0.8 | GET /, ?sort=similarity, ?sort=newest, ?sort=path, each fetched twice | Similarity: best similarity descending, path ascending on ties; newest: modified_time descending, path ascending on ties; path: path ascending; two fetches identical; no sort equals sort=similarity | tests/test_web_viewer.py |
| TC-37 | edge | integration | AC-14 | 20 photos with identical similarity and modified_time, inserted in shuffled order | GET with sort similarity, newest, path, twice each | All three orders are path ascending and stable across reloads | tests/test_web_viewer.py |
| TC-38 | negative | integration | AC-15 | 60 matched photos with distinct similarities; default response recorded | GET /?page=0, -1, abc, empty, 1.5, %00 (parametrized) | 200 each time; same 50 cards in the same order as the default; nav says page 1 of 2, total 60 | tests/test_web_viewer.py |
| TC-39 | negative | integration | AC-15 | 60 matched photos at default per_page 50 | GET ?page=999, ?page=99999999999999999999999999, ?page=3; GET ?q=zzz-nothing&page=5 | 200 each; first three show the last page (the final 10 cards, none repeated from page 1), nav page 2 of 2; the filtered case shows 'No results for these filters' | tests/test_web_viewer.py |
| TC-40 | negative | integration | AC-15, AC-12, AC-14, AC-17 | 40 images and 20 videos with distinct similarities; default response recorded | One at a time: per_page=37, 0, -5, abc, 10000; sort=bogus; type=gif; type=; bookmarked=abc; also page=abc combined with q=beta | 200 each; per_page invalid gives 50 cards; sort=bogus equals the default order; type=gif and type= list images and videos together; bookmarked=abc gives 200; a valid q=beta stays applied next to an invalid page | tests/test_web_viewer.py |
| TC-41 | positive | unit | AC-15 | The query parameter parser in photos_finder/web/paging.py | Feed invalid values from AC-15 and valid ones (page=2, per_page=100, sort=path, type=video, q=' Holiday ', bookmarked=1) | Invalid values normalise to page 1, per_page 50, sort similarity, type all; valid values pass through; bookmarked=1 is true, anything else false | tests/test_web_paging.py |
| TC-42 | negative | integration | AC-15 | make_config with identity and no media; a second state with only failed and skipped rows | GET /, GET /?page=7 | 200; body contains 'No matches yet' with the run-a-scan hint; zero cards; no pagination controls; no division-by-zero 500 | tests/test_web_viewer.py |

### Filters and URL state

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-43 | positive | integration | AC-16 | 120 photos, 70 paths containing 'Holiday' in mixed case, 50 not | GET /?q=holiday&per_page=50, pages 1 and 2 | 50 then 20 cards, only matching paths, total shown is 70 | tests/test_web_viewer.py |
| TC-44 | edge | integration | AC-16 | Paths '/s/50%.jpg', '/s/500.jpg', '/s/a_b.jpg', '/s/axb.jpg', a path with a backslash, '/s/My Holiday 2024.jpg', '/s/ünï.jpg' | GET with q=50%, a_b, the backslash path, HOLIDAY, 'my holiday', ünï (URL-encoded) | Each lists only the literal match (% and _ are not wildcards); ASCII case-insensitive; space literal; unicode matches same-case text; total reflects each filter | tests/test_web_viewer.py |
| TC-45 | negative | integration | AC-16 | A seeded library and row counts for media, matches, bookmarks | GET with q=' OR 1=1 --, q='; DROP TABLE media; --, q=%00, q=%ff, a 10,000-char q, a q of 2,000 combining marks, q empty | 200 each; injection strings match nothing and show 'No results for these filters'; empty q behaves as no filter; the three tables keep their row counts; long q is escaped in the input | tests/test_web_viewer.py |
| TC-46 | negative | integration | AC-16, AC-17, AC-18 | Three matched files, none containing 'zzz'; a library with no bookmarks | GET /?q=zzz&type=video&bookmarked=1; GET /?bookmarked=1 on the no-bookmark library | 200; zero cards; 'No results for these filters' (not the first-run message); the clear link's href has no q, type or bookmarked and following it returns the cards; no pagination controls | tests/test_web_viewer.py |
| TC-47 | positive | integration | AC-17 | 3 images and 2 videos matched | GET /?type=image, GET /?type=video | 3 image cards then 2 video cards; every data-type equals the choice; total reflects the filter | tests/test_web_viewer.py |
| TC-48 | positive | integration | AC-18 | 5 matched photos, 2 bookmarked via `db.set_bookmark(path, True)` | GET /?bookmarked=1 | Only the 2 bookmarked cards, each data-bookmarked true; total 2 | tests/test_web_viewer.py |
| TC-49 | edge | integration | AC-18, AC-16 | Three copies (same sha256) in /s/holiday, /s/work, /s/misc; only /s/work bookmarked | GET /?q=holiday, GET /?bookmarked=1 | q lists only the holiday copy, total 1; bookmarked lists only the work copy, total 1; no 500 | tests/test_web_viewer.py |
| TC-50 | positive | integration | AC-19 | A library with images and videos | GET with q=beta, type=video, sort=path, per_page=20, bookmarked=1; and with no parameters | Input q is beta; type, sort, per_page selects have the matching option selected; bookmarked checkbox checked; with no parameters controls show defaults (empty, all, similarity, 50, unchecked) | tests/test_web_viewer.py |
| TC-51 | positive | integration | AC-19 | 25 photos whose paths contain 'a&b #1+é' and a script-like suffix; q matches all; type=image, sort=path, per_page=10, bookmarked=1 (all bookmarked) | Load page 1, parse the next and previous links with parse_qs after HTML decoding, fetch the next link | Next href carries the same q (exact), type, sort, per_page, bookmarked and page=2; page 1 has no previous link, last page no next link; fetching it returns page 2 with controls pre-filled; the form is GET and has no field named page (changing a filter lands on page 1) | tests/test_web_viewer.py |

### Bookmarks

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-52 | positive | integration | AC-20, BR-007 | One matched photo, guarded client, empty bookmarks table | PUT bookmark, read page and table; DELETE, read again | After PUT: 2xx, one bookmarks row for the photo's path, GET / shows data-bookmarked true and header count 1. After DELETE: row gone, false, count 0 | tests/test_web_bookmarks.py |
| TC-53 | positive | integration | AC-20 | Database with 2 matched photos | set_bookmark(path, True), again, then False; check bookmark_count and table | Count 0, 1, 1, 0; bookmarks keyed by path text with a created_at value | tests/test_database_viewer.py |
| TC-54 | edge | integration | BR-007, AC-20, AC-21, AC-22 | A SQLite file built with the pre-CR-2 schema (no bookmarks table) holding media and matches rows | Open with Database; set_bookmark twice; set_bookmark(absent path, False); upsert_media again for the path; prune_missing_media for it | Opening creates bookmarks without touching existing rows; two calls leave one row; unbookmarking an absent path raises nothing; the row survives upsert and prune; path is the primary key; bookmark_count counts only listed paths | tests/test_database_lifecycle.py |
| TC-55 | positive | integration | AC-21 | scanned_env with a bookmarked matched image | env.scan() with full_scan False and True (parametrized) | File still listed with data-bookmarked true; bookmarks row still exists | tests/test_web_bookmarks.py |
| TC-56 | positive | integration | AC-22 | scanned_env with a bookmarked matched file; file deleted and env.scan() prunes the media row | GET / while missing; write the same image back and env.scan() again | While missing: not listed, header count 0, bookmarks row still present. After rescan: listed bookmarked, count 1 | tests/test_web_bookmarks.py |
| TC-57 | negative | integration | BR-007, AC-22 | A processed (bookmarked), B failed with a match, C skipped with a match, all three bookmarked through set_bookmark | GET / and GET /?bookmarked=1; then set B back to processed | Only A is a card in both; header count 1; bookmarks table holds 3 paths. After B returns to processed it is listed bookmarked and counted | tests/test_web_bookmarks.py |
| TC-58 | positive | integration | AC-23 | One matched photo, guarded client | DELETE, PUT, PUT, PUT, DELETE, DELETE, PUT, checking the table after each | DELETE on an unbookmarked file succeeds with no row; repeated PUT leaves one row; repeated DELETE leaves none; repeats return the same status as the first call; final state bookmarked, one row | tests/test_web_bookmarks.py |
| TC-59 | negative | integration | AC-23 | One matched media row plus the guarded client, `raise_server_exceptions=False`; control PUT on the valid id returns 2xx | PUT and DELETE for ids 999999, 0, -1, abc, 1.5, 1e3, ' 1', 2**63, 10**30, and the blank path /api/media//bookmark | 404 or 422 each time, never 500, never 2xx; only the control row exists | tests/test_web_bookmarks.py |
| TC-60 | negative | integration | BR-007, AC-23 | Existing media ids that are not in the result set: failed, skipped, pending, processed with no matches, a file under output_dir, a file under reference_path; a pre-existing bookmark row for the failed path; control PUT on a listed file | PUT then DELETE for each | 404 or 422; PUT adds no row; DELETE does not remove the pre-existing row | tests/test_web_bookmarks.py |
| TC-61 | edge | integration | BR-007 | Files '/a/Photo.jpg', '/a/photo.jpg', '/a/ünï "q" 50%.jpg' (data-path in the markup is lowercased) | Bookmark '/a/Photo.jpg' by media id, then the unicode path; reload | bookmarks.path equals the exact stored string, not the lowercased data-path; only the bookmarked cards are true; header count equals the bookmarked rows listed | tests/test_web_bookmarks.py |
| TC-62 | negative | integration | BR-007 | Listed media id, guarded client, Database.set_bookmark monkeypatched to raise sqlite3.OperationalError | PUT bookmark; then remove the patch and PUT again | 5xx (not 2xx); bookmarks table empty; the repeat PUT succeeds with one row | tests/test_web_bookmarks.py |
| TC-63 | edge | integration | AC-23 | App where every request opens its own Database; 16 threads PUT the same id; a second wave interleaves PUT and DELETE on another id | Run concurrently through the TestClient | No 5xx and no 'database is locked'; first id ends with exactly one row; second id has at most one row and matches the last completed request | tests/test_web_bookmarks.py |
| TC-64 | edge | integration | AC-29, BR-007 | A viewer that has served a page; no change to media or matches | Set a bookmark via the API (or set_bookmark on another connection), GET /; remove it, GET / | First page shows data-bookmarked true and count 1; next shows false and 0 (bookmark flag is not in the cached group index) | tests/test_web_viewer.py |

### Write guard (BR-009, AC-25)

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-65 | positive | integration | AC-25, BR-009 | One photo; `test_client` extended with `base_url` | PUT with Content-Type application/json and each of Host 127.0.0.1:8765 or localhost:8765 combined with no Origin or Origin http://same-host:8765; also GET / | Every combination is 2xx and stores the bookmark; GET / never changes the bookmarks table | tests/test_web_bookmarks.py |
| TC-66 | negative | integration | AC-25, BR-009 | A listed id and one pre-existing bookmark on another file; valid Host | PUT and DELETE with Content-Type text/plain, application/x-www-form-urlencoded, multipart/form-data, application/jsonp, 'text/plain; application/json', and none | 403 each time; the bookmarks table is identical before and after. Control with application/json succeeds | tests/test_web_bookmarks.py |
| TC-67 | negative | integration | AC-25, BR-009 | Same setup, JSON content type, Host 127.0.0.1:8765 | PUT and DELETE with Origin http://evil.example, http://127.0.0.1:9999, http://localhost.evil.example, http://127.0.0.1:8765.evil.example, null, https://127.0.0.1:8765, and an empty Origin | 403 and no row change each time. Controls: matching Origin and no Origin succeed | tests/test_web_bookmarks.py |
| TC-68 | negative | integration | AC-25, BR-009 | JSON content type; Host values evil.example, evil.example:8765, 127.0.0.1.evil.example:8765, localhost.evil.example:8765, 0.0.0.0:8765, localhost:abc, localhost: and the default 'testserver'; for the evil hosts Origin equals the same host | PUT and DELETE | 403 and no row change. Control: Host localhost:8765 with Origin http://localhost:8765 succeeds | tests/test_web_bookmarks.py |
| TC-69 | negative | integration | BR-009 | A listed id, valid guard headers, control PUT on another file | GET, POST, PATCH, HEAD, OPTIONS on the bookmark route; GET / with q=x&bookmarked=1&page=2 and extra params named bookmark, add | Route answers 403, 404 or 405, never 2xx; table holds only the control row; page loads change nothing | tests/test_web_bookmarks.py |
| TC-70 | negative | integration | BR-009 | create_app(config), a listed id | OPTIONS bookmark route with Origin http://evil.example, Access-Control-Request-Method PUT and Access-Control-Request-Headers content-type | Response has no access-control-allow-origin, -methods or -headers. `expect_red: false`, invariant (see Invariants) | tests/test_web_bookmarks.py |
| TC-71 | negative | e2e | BR-009, AC-25 | Two live servers A (one card) and B; chromium_page open on B's URL | From B's page, fetch A's bookmark URL with PUT and application/json; and a no-cors fetch with text/plain | Both reject or return non-2xx; `count(config_A, 'bookmarks') == 0`. Control: the same PUT from A's own page succeeds with one row | tests/e2e/test_web_browser.py |

### Escaping, internal paths, duplicates, compatibility, performance

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-72 | negative | integration | AC-26, BR-004, AC-19 | 60 photos (2 pages); q='"><script>alert(1)</script>' and q='"'; hostile sort, type, per_page, page values such as '"><img src=x onerror=alert(1)>' | GET / with them URL-encoded, pages 1 and 2 | 200; the q input value round-trips exactly; no onerror or onload in attribute_names; script count equals the no-parameter page; every anchor href parses with q equal to the original and has no raw quote, less-than or greater-than; invalid sort, type, per_page, page are not reflected | tests/test_web_viewer.py |
| TC-73 | negative | integration | AC-26, BR-004 | Photos '<script>x</script>"&.jpg' and "o'k.jpg" in different folders sharing a sha256 that is itself hostile ('"><img src=x onerror=alert(1)>'); a hostile media_type row | GET / | One group (same non-empty data-group) with an escaped label; no onerror attribute; '<script>x' appears only escaped; data-media-id values are plain integers; card_paths round-trips to the stored paths | tests/test_web_viewer.py |
| TC-74 | positive | integration | AC-26, BR-008 | Matched photos under config.output_dir, config.reference_path and config.reference_store_path, one internal file sharing sha256 with a normal photo, two normal photos, look-alike siblings 'outputs_old/x.jpg' and 'reference2/y.jpg' | GET / and GET /?bookmarked=1 after bookmarking an internal media id directly in the table | Only the external files and look-alikes are listed; the normal photo has an empty data-group (internal excluded before grouping); totals and header count ignore internal files | tests/test_web_viewer.py |
| TC-75 | positive | unit | AC-27, BR-002 | Rows with sha h1 (processed plus matched), h2 (processed plus failed), h3 (processed plus skipped), h4 (processed plus pending) | `db.duplicate_groups()` | Only h1 (count 2) is reported | tests/test_database.py |
| TC-76 | negative | unit | AC-27, BR-002 | Hash H1 with three rows (processed, matched, failed); H2 with two failed rows; H3 with three rows (processed, matched, skipped); H4 with a row later set failed that keeps its hash plus a processed row; H5 with two NULL hashes | `db.duplicate_groups()` | H1 and H3 each report count 2, and the set of file names in the path list is exactly {hN_processed.jpg, hN_matched.jpg} (file names compared, not full paths), so the failed and skipped paths are absent; H2, H4, H5 are absent | tests/test_database.py |
| TC-77 | edge | unit | AC-27, BR-002 | Two rows with sha h1, one processed and one matched | `db.duplicate_groups()` | One group with count 2 holding both paths. `expect_red: false`, invariant (see Invariants) | tests/test_database.py |
| TC-78 | positive | integration | AC-27 | Config database with a processed plus matched pair sharing a sha256 and a processed plus failed pair sharing another; `write_config_file` | `cli_env.run('duplicates', config_path)` | Output lists the processed and matched pair; the failed pair's paths are absent; a variant with a skipped partner also absent; an all-ineligible database prints nothing (like tc63) | tests/test_cli.py |
| TC-79 | edge | integration | AC-28 | A photo with 2 matches and a video with 3 matches seeded | `search_matches` with each keyword (min_similarity, media_type, path_contains, limit); report_texts(config) | Same keyword-only signature, ordering by similarity descending; static HTML has 5 cards (one per match) and the markdown has 5 rows; path_contains='50%' keeps its LIKE behaviour. `expect_red: false`, invariant (see Invariants). Viewer half is covered by TC-1 and TC-3 | tests/test_report_compat.py |
| TC-80 | negative | integration | AC-29, AC-28 | A seeded library and `Database.search_matches` monkeypatched to raise AssertionError | GET / and GET /?q=a&page=2 | Both 200 with cards, so the viewer uses the new paged query and not `search_matches(limit=100000)` | tests/test_web_viewer.py |
| TC-81 | positive | integration | AC-29 | Bulk-seeded database (one transaction) with 10,000 matched photos (about 20 percent in copy groups of 2 to 5, hashes set) and 500 videos with 1 to 6 matches; test carries a new `perf` marker; the grouping builder wrapped with a call counter | First GET / (cold); pages 1, a middle one and the last at per_page 50 and 200 and with sort, q, type filters on the unchanged DB; then add a media row and GET / | Every response is 200 in under 1.5 s; the builder ran once for all unchanged requests; after the change it runs again and the new file appears | tests/test_web_viewer_perf.py |
| TC-82 | edge | integration | AC-29 | Bulk-seeded 3,000 photos with distinct sha256 and identical phash/dhash; a second dataset of 10,000 photos with random hashes; `perf` marker | Build groups and request the page | The identical-hash set forms one group of 3,000 within the 1.5 s budget (candidate search is not quadratic); the random set yields no groups; neither raises | tests/test_web_viewer_perf.py |
| TC-83 | edge | integration | AC-29 | A viewer that has just served a page; changes applied through a second Database connection within the same second | After each change, GET /: (a) upsert_media sets a row to failed, (b) replace_matches raises a photo's similarity, (c) a third copy of a group's sha256 is added, (d) a middle row is removed with prune_missing_media, (e) an existing row's sha256 changes | (a) card disappears, (b) new score and order, (c) label shows 3 copies, (d) card disappears, (e) grouping changes; the cache token is not just max id plus whole-second scanned_at | tests/test_web_viewer.py |

### Markup hooks and rewritten pre-existing tests

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-84 | positive | integration | AC-30 | A bookmarked photo, an unbookmarked photo, a video, a 2-copy group, 3 singles including one in a hostile-named second group | GET / and parse_page | Every card has class card and data-path, data-type, data-media-id (integer string equal to media.id, unique) and data-group (empty for singles, shared and non-empty within a group, different between groups); each card has a control with data-bookmarked 'true' or 'false' matching the stored state; each label states its own count | tests/test_web_viewer.py |
| TC-85 | positive | integration | AC-30, AC-1 | [REWRITES tc48] make_scan_env with duo.jpg ['me','me'] and one.jpg 'me', scanned | GET / and `db.search_matches(limit=1000)` | search_matches still returns 3 rows and matched_paths is {duo, one}; the page has exactly 2 cards whose data-path set equals the two files (replaces one-card-per-match) | tests/test_web_app.py |
| TC-86 | positive | integration | AC-30, AC-11 | [REWRITES tc52] 1000 seeded matched photos, similarity 0.5 + index/10000 | GET / by default; then GET /?per_page=200&page=1..5 | Default page shows 50 cards and states a total of 1000 over 20 pages; the five 200-card pages cover all 1000 paths with no repeats, in similarity-descending order (replaces 1000 cards on one page) | tests/test_web_app.py |
| TC-87 | positive | e2e | AC-30, AC-26, BR-004 | [REWRITES tc56] seed_web with the HOSTILE image; live_server; dialog and pageerror listeners | goto /?q=HOSTILE (URL-encoded); check card and input; click the star; submit the form with q=zzz-nothing and wait for the URL to change | No dialog or pageerror throughout; one card whose inner_text contains the hostile text; q input holds the exact string; the star toggles; after the nothing-search there are no cards and 'No results for these filters' is shown (replaces client-side fill plus synchronous visible_paths) | tests/e2e/test_web_browser.py |
| TC-88 | positive | e2e | AC-30, AC-16, AC-17, AC-18 | [REWRITES tc73] seed_web with Alpha.jpg, Beta.jpg (images), Gamma.avi (video), thumbnails; Beta bookmarked in the DB | goto /; submit q=beta through the form; clear and choose type video; goto /?bookmarked=1; goto /?q=beta&type=image | Each action navigates (wait_for_url or wait for cards to change, never a synchronous read right after fill); visible_paths are all 3, [beta], [gamma], [beta], [beta]; thumbnails_loaded is true | tests/e2e/test_web_browser.py |
| TC-89 | positive | e2e | AC-30 | [REWRITES tc74] Two consecutive seed_web configs and live_server instances (first, second) | For each: goto /?q=name, record visible_paths, server.stop() | Rows are [[first.jpg], [second.jpg]]; the thread is dead and the port is closed after each stop | tests/e2e/test_web_browser.py |
| TC-90 | positive | e2e | AC-30, AC-11, AC-12 | 130 seeded photos (no thumbnails) and a type filter in the URL | goto /; click next; choose per_page 10 in the select | After next: URL has page=2 and 50 cards, previous unavailable on page 1; after choosing 10: URL has per_page=10 and page 1 with 10 cards, other filters preserved | tests/e2e/test_web_browser.py |
| TC-91 | positive | e2e | AC-30, AC-4 | Two same-sha256 photos and one unrelated photo ranked between them | goto / | visible_paths lists the two copies adjacently; 'Same photo · 2 copies' is visible; both copies share the same data-group | tests/e2e/test_web_browser.py |
| TC-92 | positive | e2e | AC-19, AC-12 | 60 mixed photos and videos with bookmarks; URL with q, type, sort=path, per_page=10, page=2; 25 mixed cards for the navigation check | Capture visible_paths, open the same URL in a fresh page; change a filter and the page size through the form; page 2, change type, press back, reload | Both loads show identical paths in identical order with controls pre-filled; changing a filter or the size lands on page 1 with other parameters kept; back returns to the previous URL and cards; reload reproduces page, filters and star states | tests/e2e/test_web_browser.py |
| TC-93 | positive | e2e | AC-20, AC-25 | seed_web with two photos; a window marker set with page.evaluate before the click | Click the first star; reload; goto ?bookmarked=1; click the star again | data-bookmarked true with the marker still present (no reload); header count 0 to 1; a bookmarks row exists; reload and ?bookmarked=1 show it starred; second click returns to false, count 0, row removed (same request from the viewer page succeeds under BR-009) | tests/e2e/test_web_browser.py |
| TC-94 | negative | e2e | AC-24 | live_server with two cards (one pre-bookmarked via db.set_bookmark); `page.route('**/api/media/*/bookmark')` fulfilling 403, 404, 500, and aborting (parametrized) | Click the star of an unbookmarked card, and of the bookmarked one | After the request settles: star back to its previous data-bookmarked, an inline error message visible, header count back, no reload, bookmarks table unchanged. Uses explicit waits | tests/e2e/test_web_browser.py |
| TC-95 | negative | e2e | AC-24 | live_server with one card, page loaded, then server.stop() (port_is_closed) | Click the star | data-bookmarked stays false; an inline error appears; no pageerror and no dialog | tests/e2e/test_web_browser.py |
| TC-96 | edge | e2e | AC-24, AC-20 | live_server, a card; route with a delayed response in one variant | Double-click the star quickly; click three times with a delayed response | After the page settles the star matches the last click and the bookmarks table matches the star; header count matches the table | tests/e2e/test_web_browser.py |
| TC-97 | edge | e2e | AC-23 | live_server; two pages in one Chromium context showing the same unbookmarked card | Tab 1 stars; tab 2 stars (idempotent); tab 2 unstars; reload both | Table and both reloaded pages show the last request's state (off); no error message; count 0 | tests/e2e/test_web_browser.py |

### Pre-existing tests modified (for checkpoint 2)

| Test | File | Why | Replaced by |
|------|------|-----|-------------|
| tc48 `test_tc48_one_card_per_match` (now `test_tc48_one_card_per_file`) | tests/test_web_app.py | Asserts one card per match (3 cards for 2 files); contradicts BR-006 | TC-85 |
| tc52 `test_tc52_a_thousand_matches_are_not_truncated` (now `test_tc52_a_thousand_matches_are_paged_not_truncated`) | tests/test_web_app.py | Asserts 1000 cards on one page; contradicts pagination | TC-86 |
| tc56 `test_tc56_hostile_file_name_never_runs_script_in_the_browser` (name kept) | tests/e2e/test_web_browser.py | Drove client-side `#q` fill, then a synchronous `visible_paths`; filtering is now server-side so it would race. Now loads `/?q=HOSTILE`, clicks the star, submits a no-match search and waits for the navigation | TC-87 |
| tc73 `test_tc73_live_web_ui_renders_searches_and_filters` (name kept) | tests/e2e/test_web_browser.py | Same client-side `#q`/`#t` filtering with synchronous reads. Now every step waits for a navigation; adds the `bookmarked=1` URL | TC-88 |
| tc74 `test_tc74_the_live_server_cycles_cleanly` (name kept) | tests/e2e/test_web_browser.py | Used `page.fill("#q")` and a synchronous read. Now filters with `/?q=name`; each server also holds a decoy row so a server-side filter is what makes the assertion true (otherwise the rewritten test would pass on the old page) | TC-89 |

Also edited, without changing any existing assertion: tests/helpers/db_seed.py (new optional `seed_media` parameters and new helpers), tests/helpers/web.py (`test_client` optional arguments and new guarded helpers), tests/conftest.py (registers the `perf` marker), pyproject.toml (registers the `perf` marker), tests/e2e/test_web_browser.py `seed_web` (optional third tuple element). The existing `tests/test_web_app.py` tc44a..tc47, tc49..tc51 are untouched and still pass against the old page; they must keep passing against the new one.

Existing files that only gained new tests: tests/test_config.py (TC-26, TC-27), tests/test_database.py (TC-75..77), tests/test_database_lifecycle.py (TC-54), tests/test_cli.py (TC-78). New test names carry the prefix `test_cr2_tcNN_` so they cannot be confused with CR-001's `tcNN` namespace.

Kept with their intent and expected to pass unchanged: tc44a, tc44b, tc45a, tc45b, tc46, tc47 (escaping), tc49, tc50 (thumbnail route), tc51 (zero cards for failed or skipped), tests/test_scan_match_lifecycle.py tc26b. Selector-only edits are allowed only if the markup contract forces them, and each edit must be recorded here. To avoid them the new markup must, on a single page of results, emit: no `<a>` other than the file link on each card, no `<small>` other than the path line, no `<img>` other than the thumbnail, and exactly one `<script>`.

NOT modified: tests/e2e/test_report_browser.py, tests/test_reports.py, the defaults of `visible_paths` and `thumbnails_loaded` in tests/helpers/browser.py. tc86 in tests/test_database.py and tc64 in tests/e2e/test_pipeline.py are extended or kept by adding cases, not edited.

### Helper and config changes needed by the tests

- tests/helpers/db_seed.py `seed_media`: add `phash`, `dhash`, `ahash` (written through the same path the scan uses), a per-face `similarities` list, a per-face `timestamps` list, and `modified_time`. All defaults keep today's behaviour. Add `flip_bits(hex, n)` and a bulk-seed helper (one transaction) for TC-81 and TC-82.
- tests/helpers/web.py `test_client`: optional `base_url` and `raise_server_exceptions`, because TestClient's default Host `testserver` fails BR-009. Add a guarded-client helper that sets the JSON content type and Host.
- tests/e2e/test_web_browser.py: `seed_web` extended so rows can carry sha256 and phash.
- pyproject.toml: register a `perf` marker (AC-29 says the test is marked so it can be tuned).

### Invariants

| ID | Why it passes before implementation |
|----|--------------------------------------|
| TC-10 | The current viewer reads `search_matches`, which inner-joins matches and filters scan_status IN (processed, matched). The case only asserts the set of cards, and guards the new `viewer_items` query against regressing this rule. The page total is covered by TC-9, which is red. |
| TC-70 | There is no CORS middleware and no bookmark route today, so a preflight carries no access-control headers. The case pins that the implementation must not add permissive CORS. The 403 on PUT is covered by TC-67. |
| TC-77 | The current `duplicate_groups` has no status filter and already reports a processed and matched pair. It guards the new filter against over-filtering. |
| TC-79 | Pins the static report and `search_matches` behaviour that the spec says must not change. It holds today and fails only if the implementation breaks the shared path. |

## Not tested (and why)

- Delete or any file operation (CR-3), face detection or threshold changes (CR-4): non-goals.
- Hashing unmatched files, scan-time hash changes: non-goal; the viewer only reads existing hashes.
- Perceptual grouping for videos: non-goal; TC-22 and TC-23 assert it does not happen.
- The CLI `duplicates` staying sha-only: already pinned by tc64 in tests/e2e/test_pipeline.py; kept unchanged.
- The docs deliverables (docs/schema.md, README, module docstring, conventions): reviewed by the gate, not tested. The only automated check is the viewer module no longer claiming "read-only" in the docstring, which is not worth a test.
- Behaviours the spec leaves open (see Spec gaps) are asserted only as "200, no 500, no state change" or not at all: partial hashes where only one side has a dhash, Host with no port or in other case, IPv6 hosts, `charset` on the JSON content type, JSON body format, repeated query keys, timestamps of an hour or more, a group larger than `per_page` that follows singles.
- The 1.5 s target is checked by TC-81 and TC-82 only in the `perf` marked tests; it is not a micro-benchmark.

## Regression scope

Existing tests that cover touched code and must stay green:

- tests/test_web_app.py: tc44a, tc44b, tc45a, tc45b, tc46, tc47, tc49, tc50, tc51.
- tests/test_scan_match_lifecycle.py: tc26b (failed file absent from `/`), and the other tests reading `web_page`.
- tests/test_reports.py (tc31 and the others) and tests/e2e/test_report_browser.py, which share `search_matches`, `visible_paths` and `thumbnails_loaded`.
- tests/e2e/test_pipeline.py: tc59, tc60d (count=2 for an identical pair) and tc64 (a re-encoded twin is not listed by `duplicates`).
- tests/test_database.py tc86 and tests/test_cli.py tc53 (`web` command with a monkeypatched `uvicorn.run`) and tc63 (empty `duplicates` output).
- tests/test_database_lifecycle.py tc30 (`search_matches` status filter).
- tests/test_config.py, tests/test_project_config.py (new `viewer` section and any pyproject marker checks).
- tests/test_helpers.py and tests/test_isolation.py, because tests/helpers/db_seed.py and tests/helpers/web.py are extended.

## Spec gaps

- Markup hooks beyond AC-30 are unspecified, and the tests need them. Contract assumed by this plan: a GET form with controls named q, type, bookmarked (checkbox), sort, per_page and no field named page (keep ids #q and #t if feasible); `nav.pagination` with `a[rel=prev]` and `a[rel=next]`, rendered only when there is more than one page; header count in `#bookmark-count`; the star is a `<button>` carrying `data-bookmarked`; the inline error in an element with `role="alert"`; the group label found by its text and not a `<small>`; the clear-filters link; the empty-state message. The implementer should adopt these or the plan must be revised.
- Single-page markup: tc44a asserts exactly one `<script>`; tc44b, tc46, tc47 assert the exact set of `<a>` elements and `text_in('a')`; tc46 asserts `text_in('small')`. The plan assumes a single-page result emits no pagination or clear-filter anchors and no extra `<small>`, `<img>` or `<script>`. If that is not wanted, those tests need selector-only edits, which would be recorded at checkpoint 2.
- Names and signatures of the pure modules (the Hamming helper and group builder in grouping.py, the parameter parser, paginator and ordering in paging.py) and of `Database.viewer_items` are not specified. The unit cases (TC-14, TC-15, TC-18, TC-19, TC-21, TC-23, TC-25, TC-29, TC-31, TC-33, TC-34, TC-41) and the cache spy in TC-81 must adopt the implementer's names.
- BR-005 contradicts itself on partial hashes: photos are copies "when both their phash and dhash are present" yet "files with a missing hash are compared only by the hashes they have". TC-21 assumes the second reading when both photos lack the same hash. The case of a photo with only a phash against one with both is not tested until clarified.
- BR-005 does not say how malformed (non-hex) or different-length perceptual hashes behave. TC-20 asserts only no 500 and one card per file.
- AC-13 is unclear when a group larger than `per_page` follows singles on a partly filled page (its own page, or absorbed into the current one). TC-33, TC-34 and TC-35 cover only unambiguous cases (group fits the overrun allowance, or is alone).
- Timestamp format is given only for 3.5 s as `0:03`. Seconds are assumed truncated (TC-8). Hour-long timestamps (1:00:05 or 60:05) are unspecified.
- Group-label wording for videos is unspecified; tests assert the exact "Same photo · N copies" only for photos and "N copies" for videos. What `data-group` holds is unspecified; tests assert only non-empty and shared in a group, empty for singles.
- Bookmark API: success status (200 or 204) and body, whether a JSON body is required, and the response to an invalid body are unspecified. The order of checks (403 guard before 404 id lookup) is assumed.
- BR-009 details: whether Host with no port, uppercase hostnames, `[::1]`, or `application/json; charset=utf-8` are accepted; whether an Origin with a different scheme or `null` is foreign (assumed rejected); whether a missing Origin is accepted (assumed yes); and how the guard learns the server's port, since `create_app(config)` does not know it (CLI uses 8765, `live_server` a free port). Tests use only unambiguous values.
- The `bookmarked` parameter: only `1` is specified as on. Other values (true, yes, 0), repeated keys (page=2&page=3), whitespace and uppercase variants (type=IMAGE), and whether `q` is trimmed are unspecified; TC-40 asserts only 200 and defaults for clearly invalid values.
- Whether the header bookmark count counts all currently listed bookmarks or only those matching the active filters. TC-52, TC-57 and TC-61 assume all listed.
- When q, type or bookmarked hide some members of a copy group, whether the label and `data-group` are computed from all copies or the visible ones. TC-49 asserts only the listed files and total.
- Ties: how equal-similarity matches for one photo break, how a NULL `modified_time` sorts in `sort=newest`, and whether path sort is case-sensitive. Tests require only determinism across reloads (TC-7, TC-37).
- Case-insensitive search for non-ASCII text: SQLite LIKE folds only ASCII. TC-44 tests ASCII folding and same-case unicode. NFC versus NFD names are unspecified.
- Whether the "clear filters" link also resets `sort` and `per_page`; TC-46 requires only q, type and bookmarked to be gone. Whether q on an otherwise empty library shows the first-run or the filtered message is unspecified; TC-42 avoids it.
- "Viewer's result set" for AC-23 is assumed to be the full eligible set (processed or matched, with a match, not internal), independent of active filters.
- Rapid repeated clicks on one star (TC-96) have no stated rule; the plan asserts only that the final star and the stored row agree. Concurrent PUT calls (TC-63) assume each request opens its own `Database` and SQLite waits on locks instead of failing.
- AC-29 needs a registered pytest marker and a bulk-seed path (10,500 `seed_media` calls with per-write commits would be too slow); marker name and how the cache is observed (a counter on the grouping builder) are not specified.


## As written (test stage)

Names the tests import, so the implementation must adopt them (any change needs a plan revision):

- `photos_finder/web/grouping.py`: `Fingerprint(key, media_type, sha256, phash, dhash)`, `hamming_distance(first, second) -> int`, `build_groups(items, copy_max_distance=4) -> list[list[int]]` (a partition of the item keys; singles are one-element lists; every key exactly once). The viewer must call it as `photos_finder.web.grouping.build_groups` (or bind it as `build_groups` in `photos_finder.web.app`), because TC-81 counts calls by wrapping both names.
- `photos_finder/web/paging.py`: `ViewerParams(page, per_page, sort, media_type, q, bookmarked)` with `media_type == "all"` when unfiltered, `parse_params(query: Mapping[str, str]) -> ViewerParams`, `RankedItem(key, path, similarity, modified_time)`, `order_groups(items, groups, sort) -> list[list[int]]`, `paginate(groups, page, per_page) -> PageSlice(groups, page, total_pages, total_items)`. A page takes groups while fewer than `per_page` cards are on it, so it may run over by group size minus 1 (TC-33).
- `Database.viewer_items(*, q="", media_type=None, bookmarked_only=False, sort="similarity", limit=None, offset=0) -> (rows, total)`; rows carry at least `path`, `similarity`, `thumbnail_path`. `Database.set_bookmark(path, on)`, `Database.bookmark_count()` (counts only bookmarks whose path is currently listed). Tests pass the path as `str`.
- Config: `AppConfig.viewer.copy_max_distance` (int, 0 to 16, default 4); `config.example.yaml` mentions `copy_max_distance`.
- Table `bookmarks` with `path` as the primary key and a `created_at` column; route `PUT`/`DELETE /api/media/{media_id}/bookmark`; `Database.set_bookmark` must be what the route calls (TC-62 patches it).

Markup contract adopted by the tests (the Spec gaps above, made concrete):

- Cards: class `card`, `data-path` (lower-cased path), `data-type`, `data-media-id`, `data-group`; each card holds one `<button data-bookmarked="true|false">`; score as a decimal like `0.8200` anywhere in the card text; video time as `m:ss` in the card text; thumbnail as the only `<img>`.
- Controls: one GET `<form>`, input `name=q` (id `q`), select `name=type` (id `t`, first option value `""` or `all`), select `name=sort` (values similarity, newest, path), select `name=per_page` (options 10, 20, 50, 100, 200), checkbox `name=bookmarked` (value 1), no control named `page`. Changing a select (type, sort, per_page, checkbox) submits the form on its own; Enter in `q` submits it.
- `#result-summary` (any block element, not an `<a>` or `<small>`) with `data-total` (files after filters), `data-page`, `data-pages`; present whenever there is at least one result. The plan's TC-9 and TC-30 "nav shows ... total count" is read from this element because the nav is absent on a single page.
- `nav.pagination` with `a[rel=prev]` / `a[rel=next]` only when there is more than one page; hrefs are relative to `/` and keep q, type, sort, per_page, bookmarked.
- `#bookmark-count` holds the header count (first integer in its text). An element with `role="alert"` holds the inline error. The clear-filters link is an `<a>` whose text contains "Clear" and whose href has no q, type or bookmarked; it only exists when filters are active.
- Group label: a text node containing `Same photo · N copies` (photos) or `N copies` (videos), once per group.
- Empty states: `No matches yet` plus a hint containing the word "scan" for an empty library; `No results for these filters` when filters hide everything.
- Single-page results emit exactly one `<script>`, no `<a>` other than each card's file link (plus none for pagination or clearing), and no `<small>` other than each card's path line, so tc44a..tc47 pass unchanged.

Deviations from the rows above:

- TC-63: the second wave asserts no 5xx and at most one row, then a sequential DELETE and PUT assert the final state. "Matches the last completed request" is not asserted because completion order of parallel requests is not observable without a race.
- TC-74: the internal bookmark is created with `Database.set_bookmark` instead of a raw table insert, so the case does not depend on the table existing before the implementation.
- TC-92 and TC-97: the `chromium_page` fixture creates its page through `browser.new_page()`, which cannot open a second tab in the same context. The second page therefore comes from `browser.new_page()` (a separate context of the same browser); behaviour for these cases is the same because no cookies are involved.
- TC-72 seeds 60 photos whose paths contain the hostile text, so the page-2 links exist to be checked.
- TC-13, TC-91: an unrelated photo ranked between the pair makes adjacency a real claim.
- TC-20 lives in tests/test_web_grouping.py (as in the plan) and asserts `data-group == ""` on every card, so it is red until the AC-30 hooks exist.
- TC-81 patches `build_groups` on `photos_finder.web.grouping` and, if present, on `photos_finder.web.app`.
- E2E tests set an 8 s default timeout so a missing feature fails quickly instead of after 30 s.

Test file map: tests/test_web_viewer.py (TC-1 to TC-13, 16, 17, 22, 24, 28, 30, 32, 35 to 40, 42 to 51, 64, 72 to 74, 80, 83, 84), tests/test_web_grouping.py (TC-14, 15, 18 to 21, 23, 25), tests/test_web_paging.py (TC-29, 31, 33, 34, 41), tests/test_database_viewer.py (TC-2, 53), tests/test_web_bookmarks.py (TC-52, 55 to 63, 65 to 70), tests/test_web_viewer_perf.py (TC-81, 82), tests/test_report_compat.py (TC-79), tests/test_web_app.py (TC-85, 86), tests/e2e/test_web_browser.py (TC-71, 87 to 97), plus the four existing files named above. Shared helpers: tests/helpers/viewer.py (new), tests/helpers/db_seed.py, tests/helpers/web.py.

Stubs created (all raise `NotImplementedError`): photos_finder/web/grouping.py, photos_finder/web/paging.py, and `Database.viewer_items`, `Database.set_bookmark`, `Database.bookmark_count` in photos_finder/database/db.py.
