# CR-001 test plan

Traceability: every acceptance criterion has at least one positive test; every business rule and error path has a negative test.

Style: plain pytest functions, `-> None`, no classes, no `from __future__ import annotations` in tests, inputs built inline under `tmp_path` (see `.factory/conventions.md`). Assertions are order-independent (iteration order is unsorted), and HTML assertions use stable hooks (`data-path`, `data-type`, `.card`) parsed with `html.parser`, never whole-markup compares. Parametrize with `pytest.mark.parametrize`.

## Shared infrastructure (written by the tests stage, reused by every case)

Cases below name these fixtures. They live in `tests/conftest.py` and `tests/helpers/` (new; the repo has none today).

- `app_config` factory: `AppConfig` with absolute `tmp_path` paths, `skip_network_mounts=False`, `checkpoint.every_files` and `every_seconds` settable. Scan roots never contain `output_dir` or the reference folder.
- `FakeFaceEngine` (recommended design: subclass `FaceEngine`, override only `__init__` and `detect`, so the real `build_identity_embedding` and its BR-003 filtering still run). It decodes a "face" from a solid-colour patch: "my face" colour is within the 0.45 threshold of the reference, other colours are far away, no-face images yield none. It records every image and `detect` call, so tests can assert which files the engine saw. Per-file failure injection is supported.
- Synthetic media generators: images (every output asserted > 256 bytes), multi-face images, MJPG `.avi` video (opens with `cv2.VideoCapture`, at least 1 readable frame). No real photos are committed.
- `seed_db` helper: public `Database` API (`upsert_identity`, `upsert_media`, `replace_matches`, `add_error`, `checkpoint`) to seed rows of any `scan_status`, with optional thumbnail files.
- `fake_engine_default` fixture: monkeypatches `photos_finder.scanner.scan.default_engine_factory` once; exposes a call counter.
- `scanned_env` fixture: tmp_path scan root with matched files A and B, a completed scan with `FakeFaceEngine`, `checkpoint.every_files=1`.
- `fake_face_analysis` fixture: replaces `photos_finder.vision.face_engine.FaceAnalysis` with a fake exposing `prepare` and `get`.
- Autouse guards: socket connect allows only localhost, `FaceAnalysis` raises, cwd moves to `tmp_path`, and the repo's `config.yaml`, `outputs/` and `reference/` are unreachable. These are enforced for every test (AC-18).
- `cli_env` fixture, built on a context manager helper `cli_state_guard()`: saves and restores root logging handlers and `os.getcwd()` around CLI calls, with a whitespace-collapsing output helper so rich wrapping cannot split paths.
- Browser helper: `launch_chromium_or_fail` turns a missing Chromium into `pytest.fail` with the install hint `uv run python -m playwright install chromium`, never a skip. A `live_server` fixture runs uvicorn with `create_app(config)` in a background thread on a free localhost port, then shuts down and joins the thread.
- Markers: `e2e` on tests under `tests/e2e/` and on browser tests, `browser` on Playwright tests, `realmodel` on the real-model smoke test.

## Coverage matrix

| AC / BR | Positive | Negative | Edge |
|---------|----------|----------|------|
| AC-1 | TC-01, TC-02 | TC-03 | TC-04, TC-08 |
| AC-2 | TC-05, TC-06, TC-07 | TC-06 (unpatched default hits the guard) | TC-08 |
| AC-3 | TC-09, TC-10, TC-11 | TC-19, TC-20 | TC-15, TC-16, TC-17, TC-18 |
| AC-4 | TC-12 | TC-12 | TC-13, TC-14 |
| AC-5 | TC-22 | TC-38 | TC-23, TC-24, TC-25 |
| AC-6 | TC-26, TC-27 | TC-26 | TC-28, TC-29 |
| AC-7 | TC-32, TC-33, TC-34 | TC-35, TC-36, TC-37 | TC-33 |
| AC-8 | TC-39 | TC-41 | TC-40 |
| AC-9 | TC-42 | TC-41, TC-42 | TC-42 |
| AC-10 | TC-44 | TC-45, TC-46 | TC-47 |
| AC-11 | TC-59, TC-60, TC-61 | TC-63 | TC-55, TC-62, TC-63, TC-64 |
| AC-12 | TC-66, TC-67, TC-68, TC-69 | - | TC-67, TC-69 |
| AC-13 | TC-48, TC-49, TC-53 | TC-50 | TC-50, TC-51, TC-52 |
| AC-14 | TC-57 | TC-58 | TC-57 |
| AC-15 | TC-70 | - | TC-71, TC-72 |
| AC-16 | TC-73 | - | TC-74 |
| AC-17 | TC-75 | TC-75, TC-76 | - |
| AC-18 | TC-80 | TC-77, TC-78, TC-79 | TC-81 |
| AC-19 | TC-84, TC-85, TC-86, TC-87, TC-88 | - | TC-85, TC-87, TC-89, TC-90 |
| AC-20 | TC-90, TC-91 | - | - |
| AC-21 | TC-65, TC-82 | - | TC-83 |
| BR-001 | TC-09, TC-11, TC-12 | TC-12, TC-14, TC-19, TC-20 | TC-13, TC-15 to TC-18, TC-21 |
| BR-002 | TC-30, TC-31, TC-32 | TC-35, TC-36, TC-37, TC-38 | TC-22 to TC-25 |
| BR-003 | TC-39 | TC-41, TC-42 | TC-40, TC-43 |
| BR-004 | TC-44 | TC-45, TC-46, TC-54 | TC-47, TC-56 |

## Test cases

Level key: unit, integration (wiring in-process, `CliRunner`, `TestClient`, sqlite), e2e (full pipeline or real browser). Cases marked INVARIANT carry `expect_red: false`.

### Seams (AC-1, AC-2) in tests/test_scan_engine_seam.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-01 | positive | integration | AC-1 | `app_config`, a reference image and one media image, `FakeFaceEngine` factory `f` that records the config it gets; `scan.FaceEngine` and `face_engine.FaceAnalysis` patched to raise if used | `run_scan(config, engine_factory=f)` | `f` is called with the `AppConfig`; the scan completes with `processed == 1`; neither sentinel fired | tests/test_scan_engine_seam.py |
| TC-02 | positive | integration | AC-1 | `app_config` with generated reference images, empty `Database`, factory `f`, `FaceEngine` patched to raise | `prepare_identity(config, db, engine_factory=f)` | returns the int identity id; the identity row is stored with an embedding derived from the fake engine; the engine in use is the one `f` returned; `FaceEngine` was never constructed | tests/test_scan_engine_seam.py |
| TC-03 | negative | integration | AC-1 | `engine_factory` raising `RuntimeError("boom")`, matched media on disk, no identity | `run_scan(config, engine_factory=f)` | `RuntimeError` propagates; `media`, `matches` and `identities` are empty and `pruned` never ran | tests/test_scan_engine_seam.py |
| TC-04 | edge | integration | AC-1 | a fake engine whose `detect` raises for one file, two other valid files | `run_scan(config, engine_factory=f)` | the bad file is a `failed` row with an `errors` row (stage `process`); the others are processed; `counters["failed"] == 1` | tests/test_scan_engine_seam.py |
| TC-05 | positive | unit | AC-2 | `scan.FaceEngine` patched with a recording stub; `config.face_detection.det_size` set to a non-default value | `scan.default_engine_factory(config)` | the stub is built once with `det_size` equal to the config value and its instance is returned | tests/test_scan_engine_seam.py |
| TC-06 | positive | unit | AC-2 | `fake_engine_default` patches `scan.default_engine_factory` after import; no `engine_factory` argument. Second part: default unpatched with the `FaceAnalysis` guard active | `run_scan(config)` and `prepare_identity(config, db)`; then `default_engine_factory(config)` unpatched | the patched default is called (resolved at call time, not bound at import) and its fake is used; unpatched, building the default engine hits the guard error instead of a model download | tests/test_scan_engine_seam.py |
| TC-07 | positive | integration | AC-2 | `fake_engine_default` with call counter, config from `init-config` plus edits, generated media and reference | `CliRunner` runs `scan`, `resume`, `reindex` | each exits 0, the counter increments for each, no real `FaceEngine` is built | tests/test_scan_engine_seam.py |
| TC-08 | edge | integration | AC-1 | `fake_engine_default`; existing call forms `run_scan(config)`, `run_scan(config, full_scan=True, identity_name="x")`, `prepare_identity(config, db, "name")`; `benchmark` command | each form is called | signatures stay backward compatible (`engine_factory` keyword-only, default `None`); `identity_name` and `name` are honoured; `benchmark` exits 0 and still hashes files | tests/test_scan_engine_seam.py |

### Pruning (BR-001, AC-3, AC-4) in tests/test_scan_pruning.py, tests/test_database_lifecycle.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-09 | positive | integration | AC-3 | `scanned_env` with matched A and B; B unlinked | `run_scan`, parametrized over incremental scan, `full_scan=True`, and resume (second incremental run) | B has no `media` row and no matches; A's row and matches are unchanged; `counters["pruned"] == 1` | tests/test_scan_pruning.py |
| TC-10 | positive | integration | AC-3 | `scanned_env` config on disk, B unlinked | `CliRunner` runs `scan`, `scan --full-scan` and `resume` (parametrized, each from a fresh copy of the state) | exit 0, output shows `pruned` with value 1, B gone and A intact | tests/test_scan_pruning.py |
| TC-11 | positive | unit | AC-3 | `Database` with 4 media rows, each with a match and a thumbnail path: existing in-root, missing in-root, missing outside, existing outside | the new prune method is called with `roots=[root]`, then with `roots=[]` | only the missing in-root row and its matches (FK cascade) are removed; the returned thumbnail paths are exactly that row's; `roots=[]` deletes nothing | tests/test_database_lifecycle.py |
| TC-12 | positive | integration | AC-4 | scan root `photos/`; seeded rows outside it: X (file exists) and Y (file missing), plus in-root missing row Z, each with matches. Parametrized over `scan`, `--full-scan`, `resume` | a scan runs | X and Y and their matches remain and show in `search_matches`; Z is pruned; `pruned == 1`; no exception | tests/test_scan_pruning.py |
| TC-13 | edge | integration | AC-4 | first scan over folders A and B matches files in both; config rebuilt with `scan_paths=[A]`; a file in B is then deleted | scan runs | B's rows, matches and thumbnails remain; A is intact; `pruned == 0` | tests/test_scan_pruning.py |
| TC-14 | edge | integration | BR-001 | `scan_paths=[tmp/photos]`; seeded missing-file rows at `photos/x.jpg`, `photos2/x.jpg` and `photos_old/y.jpg` | scan runs | only the `photos/` row is deleted (`pruned == 1`); containment respects the path separator, not a string prefix | tests/test_scan_pruning.py |
| TC-15 | edge | integration | AC-3 | completed scan with processed, skipped and failed rows under one root; the whole root directory then removed | scan runs again | does not raise; `pruned` equals the number of rows under the root (all statuses); no `media` or `matches` rows remain for it; its thumbnails are removed | tests/test_scan_pruning.py |
| TC-16 | edge | integration | AC-3 | `scan_paths=[root, root/sub]`, matched `root/sub/b.jpg` and `root/a.jpg`; `b.jpg` deleted | scan runs | no error; `pruned == 1` (not 2); `a.jpg` intact | tests/test_scan_pruning.py |
| TC-17 | edge | integration | AC-3 | a scan where B was deleted and pruned | scan runs two more times with no changes | `counters["pruned"] == 0` both times with the key present; A unchanged; CLI output shows `pruned` 0 | tests/test_scan_pruning.py |
| TC-18 | edge | integration | AC-3 | matched files named `café résumé 日本 & <b>.jpg` and `a b.jpg` (both deleted) and a surviving `a_b%c.jpg` | scan runs | the two deleted rows are pruned (`pruned == 2`); the survivor is untouched (no LIKE-wildcard over-matching) | tests/test_scan_pruning.py |
| TC-19 | negative | integration | BR-001 | seeded in-root row for a deleted file whose match `thumbnail_path` is inside `thumbnails_dir` but the file is missing | scan runs | no error; row pruned; `pruned == 1` | tests/test_scan_pruning.py |
| TC-20 | negative | integration | BR-001 | DB holds an in-root missing-file row; reference folder contains only `.DS_Store`; no identity stored | CLI `scan` runs | exit 1 with the BR-003 message; the missing-file row is still in the DB (no prune when setup fails before the scan completes); no identity row | tests/test_reference_filtering.py |
| TC-21 | edge | integration | BR-001 | one rescan with B deleted, C truncated below 256 bytes, D replaced by a one-face image (was two faces), E unchanged | `run_scan` once | B pruned (`pruned == 1`); C `skipped` without matches; D keeps only `_0`; E untouched; every file left in `thumbnails_dir` is referenced by exactly one remaining match (no orphans, no dangling refs) | tests/test_scan_pruning.py |

### Match lifecycle (BR-002, AC-5, AC-6, AC-7) in tests/test_scan_match_lifecycle.py, tests/test_database_lifecycle.py, tests/test_reports.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-22 | positive | integration | AC-5 | `scanned_env` file with matches and real thumbnail files (fixture sizes asserted > 256) | file truncated to under 256 bytes, then `run_scan` | row `scan_status == "skipped"`; 0 `matches` rows; old thumbnail files no longer exist; absent from `db.search_matches`, `results.md` and `results.html`; `media_total` unchanged | tests/test_scan_match_lifecycle.py |
| TC-23 | edge | integration | AC-5 | two matched files truncated to 0/255 bytes and to exactly 256 bytes (sizes asserted), mtime changed | rescan | 0 and 255 byte files are `skipped` with no matches, no thumbnails, `skipped_too_small` counted; the 256-byte file is not skipped as too small (it ends `failed` or `processed`) | tests/test_scan_match_lifecycle.py |
| TC-24 | edge | integration | AC-5 | a video with a match and thumbnail, truncated below 256 bytes | rescan | `media_type` stays `video`, status `skipped`, no matches, thumbnail files removed | tests/test_scan_match_lifecycle.py |
| TC-25 | edge | integration | AC-5 | matched file whose thumbnail file was deleted by hand, then source truncated | rescan | no error; row `skipped`; matches gone; scan completes | tests/test_scan_match_lifecycle.py |
| TC-26 | positive | integration | AC-6 | matched image with thumbnails, overwritten with more than 256 bytes of non-image bytes and mtime changed | rescan | row `failed`; no matches; old thumbnails deleted; `errors` row for the path with stage `process`; absent from `search_matches`, the report and the web page; `counters["failed"]` counts it | tests/test_scan_match_lifecycle.py |
| TC-27 | positive | integration | AC-6 | matched file; `photos_finder.scanner.scan.stat_path` monkeypatched to raise `OSError` for that path only | rescan | row `failed` with `media.error` set and an `errors` row with stage `stat`; no matches; thumbnails deleted; other files processed and the scan does not abort | tests/test_scan_match_lifecycle.py |
| TC-28 | edge | integration | AC-6 | a `failed` file with no matches that stays corrupt | scan runs twice more | reprocessed each time (failed rows always need processing); still no matches; errors accumulate; `counters["failed"] == 1` each run | tests/test_scan_match_lifecycle.py |
| TC-29 | edge | integration | AC-6 | a row that became `failed` and lost its matches; file replaced with a valid "my face" image | rescan | row `processed` with new matches whose thumbnails exist on disk | tests/test_scan_match_lifecycle.py |
| TC-30 | positive | unit | BR-002 | `seed_db` rows with `scan_status` processed, skipped, failed, pending, each carrying a match | `db.search_matches()` with no filter, `media_type`, `path_contains`, `min_similarity`, limit and offset boundaries | only the processed row's match is ever returned; `stats()` still counts every media row | tests/test_database_lifecycle.py |
| TC-31 | positive | integration | BR-002 | the `seed_db` rows of TC-30 | `generate_markdown`, `generate_html` and `GET /` via `TestClient` | each lists only the processed row's path | tests/test_reports.py |
| TC-32 | positive | integration | AC-7 | matched file; mtime changed with `os.utime`; fake engine matches again (new thumbnail name equals the old, `sha1(path)_0`) | rescan, also with `--full-scan` | matches replaced; every `thumbnail_path` referenced by the new matches exists on disk with mtime at or after the rescan | tests/test_scan_match_lifecycle.py |
| TC-33 | edge | integration | AC-7 | image with two faces scanned (thumbnails `_0`, `_1`, plus another file's thumbnails), then rewritten with one face | rescan | `_0` and its match remain; `_1` deleted; other files' thumbnails untouched | tests/test_scan_match_lifecycle.py |
| TC-34 | positive | unit | AC-7 | `Database` with a media row whose matches reference t0 and t1 in `thumbnails_dir`, plus a decoy referenced file outside it | `replace_matches` with new matches referencing only t0 | t1 deleted; t0 exists; decoy untouched | tests/test_database_lifecycle.py |
| TC-35 | negative | unit | BR-002 | matches whose thumbnail paths are a real file outside the dir, `thumbnails_dir/../precious.jpg`, a file in `thumbnails_evil/` (shared string prefix) and a symlink inside the dir pointing outside; plus one genuine unreferenced file inside | `replace_matches(media_id, [])`, and a prune of the row | none of the outside files is deleted, no error; the genuine one inside is deleted | tests/test_database_lifecycle.py |
| TC-36 | negative | unit | BR-002 | two media rows whose matches point at the same thumbnail inside `thumbnails_dir` | matches of one row replaced with `[]` (or the row pruned), then the other's | the file survives the first removal and is deleted once the last referencing match is gone | tests/test_database_lifecycle.py |
| TC-37 | negative | unit | BR-002 | a row with two matches: one `thumbnail_path` pointing inside the dir at a missing file, the other `NULL` | `replace_matches(media_id, [])` | no exception; match rows gone; DB consistent | tests/test_database_lifecycle.py |
| TC-38 | negative | integration | BR-002 | matched files A, B, C; only C truncated | scan runs | A and B keep matches and thumbnails and stay in `search_matches`; only C's are removed | tests/test_scan_match_lifecycle.py |

### Reference filtering (BR-003, AC-8, AC-9) in tests/test_reference_filtering.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-39 | positive | integration | AC-8 | reference folder with two valid generated face images (one `.JPG` upper case), plus `.DS_Store`, `Thumbs.db`, hidden `.foo.jpg` (decodable, different face), `notes.txt`, extensionless `README`, a sub-folder holding a valid image, and a directory named `album.jpg` | `prepare_identity` with `FakeFaceEngine` (real `build_identity_embedding`) | succeeds with no `IsADirectoryError` or PIL error; the engine saw only the two valid images (and their variants and tiles); the embedding equals that of the valid images alone; identity row stored | tests/test_reference_filtering.py |
| TC-40 | edge | unit | AC-8 | reference files `me.JPG`, `me2.HEIC`, `me3.CR2` (image loader monkeypatched to record paths) and `notes.txt` | `build_identity_embedding` runs | all three upper-case-extension files reach the loader (extensions are lower-cased and checked against the configured set including RAW); `notes.txt` does not | tests/test_reference_filtering.py |
| TC-41 | negative | integration | BR-003 | reference folder that is: junk only (`.DS_Store`, `.hidden.jpg`, `notes.txt`, empty sub-folder), empty, or missing | `prepare_identity` / `build_identity_embedding` | raises `ValueError` with `str(exc) == f"No reference images found in {reference_path}"` (no `FileNotFoundError`); nothing written to `reference_store_path`; no identity row | tests/test_reference_filtering.py |
| TC-42 | negative | integration | AC-9 | CLI config; reference folder junk only, empty, or missing; no identity in DB. Parametrized over `scan`, `reindex`, `resume` | `CliRunner` invokes each | exit code 1; whitespace-collapsed output contains `No reference images found in` plus the dir; no traceback (only `SystemExit`); `media` and `identities` tables empty; root logging restored | tests/test_reference_filtering.py |
| TC-43 | edge | integration | BR-003 | a prior scan stored the identity; `.DS_Store` and `notes.txt` are then added to the reference folder | CLI `scan` | exit 0; identity setup is not rerun (stored identity is never refreshed); pins current behaviour | tests/test_reference_filtering.py |

### Web UI and escaping (BR-004, AC-10, AC-13) in tests/test_web_app.py, tests/test_cli.py, tests/test_reports.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-44 | positive | integration | AC-10 | `seed_db` processed match at a path whose name has `<script>alert(1)</script>`, `"`, `'`, `&` (seeded, since `/` cannot be in a real name), plus a real-file variant `<b>"'&.jpg` with a thumbnail | `TestClient(create_app(config)).get("/")` | 200; body has no raw `<script>alert(1)`; contains `&lt;script&gt;`, `&amp;`, `&quot;`, `&#x27;`; parsed HTML has one card and no extra `script` or `img`; no `onerror` attribute; `html.unescape(data-path)` equals the original path (compared case-insensitively) | tests/test_web_app.py |
| TC-45 | negative | integration | BR-004 | rows with `media_type = '"><img src=x onerror=alert(1)>'`, and separately `thumbnail_path = <thumbnails_dir>/a"onerror="alert(1).jpg` | `GET /` | no element has `onerror`; no injected `img` beyond the card thumbnail; `data-type` round-trips via unescape; `src` is one value starting with `/thumbnails/` | tests/test_web_app.py |
| TC-46 | negative | integration | BR-004 | seeded path `/tmp/a&b/"q"/it's.jpg` | `GET /` | the anchor `href` parses back to `file://` plus the exact path; the visible link text and `<small>` are escaped; raw `"q"` appears in no attribute value | tests/test_web_app.py |
| TC-47 | edge | integration | AC-10 | files named `&amp;&lt;b&gt;.jpg` (literal entity text), `ünï 日本.jpg`, `x" onmouseover="alert(1).jpg`, in a dir `<b>dir</b>` | `GET /` | displayed text is the literal characters (double-escaped in raw HTML); `data-path` round-trips without being decoded once; unicode intact; no `onmouseover` attribute | tests/test_web_app.py |
| TC-48 | positive | integration | AC-13 | scanned DB with K matches (an image with two faces counts as 2) | `GET /` | 200 and exactly K `.card` elements, each `data-path` matching a stored match | tests/test_web_app.py |
| TC-49 | positive | integration | AC-13 | match with a thumbnail file in `thumbnails_dir` | `GET /thumbnails/<name>` | 200; bytes equal the file; content type `image/*` | tests/test_web_app.py |
| TC-50 | negative | integration | AC-13 | scanned DB with thumbnails, one named with unicode and a space | `GET /thumbnails/missing.jpg`, `/thumbnails/../config.yaml`, `/thumbnails/%2e%2e%2fconfig.yaml`, and the unicode name | missing returns 404; traversal never returns 200 or a file outside `thumbnails_dir`; the unicode name returns its bytes | tests/test_web_app.py |
| TC-51 | edge | integration | AC-13 | an empty DB, and a DB where all rows are skipped or failed with stale seeded matches | `GET /` | 200 with zero cards and no error | tests/test_web_app.py |
| TC-52 | edge | integration | AC-13 | 1,000 seeded matches | `GET /` | 200 and exactly 1,000 cards (no truncation) | tests/test_web_app.py |
| TC-53 | positive | integration | AC-13 | `uvicorn.run` monkeypatched to record args; config file | `CliRunner` invokes `web --host 127.0.0.1 --port 9123`, and `web` with defaults | exit 0; `uvicorn.run` called once with an app object and the given host and port (defaults 127.0.0.1 and 8765). INVARIANT (expect_red false): the `web` command already works this way, so this passes before implementation | tests/test_cli.py |
| TC-54 | negative | unit | BR-004 | `seed_db` hostile path (as in TC-44) | `generate_html` and `generate_markdown` | no raw `<script>alert(1)`; `data-path` round-trips; markdown written without error. INVARIANT: `reports/generator.py` already escapes these values, so it passes before implementation | tests/test_reports.py |
| TC-55 | edge | integration | AC-11 | matched files `my photo é 日本.jpg` and `a&b "q".jpg` seeded | `report` via `CliRunner`, read `results.md` and `results.html` | each path is listed exactly once in each report; HTML special characters are escaped; `data-path` round-trips. INVARIANT: the generator already behaves this way | tests/test_reports.py |
| TC-56 | edge | e2e | BR-004 | `live_server` over a seeded row at `/tmp/<img src=x onerror=alert(1)>.jpg` (seeded); Playwright `dialog` and `pageerror` listeners (marked `e2e`, `browser`) | page opens and the explicit wait for `.card` completes; type that string into `#q` | no dialog or pageerror fires; exactly one card; its visible text contains the literal string; the search box still filters by it | tests/e2e/test_web_browser.py |

### CLI misc (AC-14) in tests/test_cli.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-57 | positive | integration | AC-14 | `output_dir` under `tmp_path` populated (db, thumbnails, reports), a sentinel file in a sibling dir and scan-root media; test asserts `output_dir` resolves inside `tmp_path` | `clean --confirm DELETE`, then again with the dir gone | first run exit 0 and `output_dir` removed, sentinel and media untouched; second run no traceback and nothing else touched. INVARIANT: `clean` already behaves this way (`cli/app.py:126-132`) | tests/test_cli.py |
| TC-58 | negative | integration | AC-14 | same environment; parametrized `--confirm` values `""`, `delete`, `DELETE ` (trailing space), ` DELETE`, `yes`, `DELET`, plus no `--confirm` with prompt input `no\n` | `clean` | exit 1 and output contains `Aborted`; `output_dir` and every file intact; sentinel and media untouched. INVARIANT: `clean` already aborts for non-DELETE input (`cli/app.py:127-129`) | tests/test_cli.py |

### Pipeline (AC-11, AC-21) in tests/e2e/test_pipeline.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-59 | positive | e2e | AC-11 | `tmp_path` scan root with my-face images, a my-face MJPG `.avi`, other-face images and no-face images (sizes asserted > 256); reference images of my face; config from `init-config` edited to absolute paths and `skip_network_mounts: false`; `fake_engine_default`; `cli_env` | `CliRunner` runs `init-config`, `scan`, `report` | all exit 0; my-face images and the video each have at least 1 match; other-face and no-face files have none; `results.md` and `results.html` exist and list exactly the matched paths (order-independent, via `data-path`) | tests/e2e/test_pipeline.py |
| TC-60 | positive | e2e | AC-11 | the DB from TC-59 including two byte-identical matched images | `stats`, `verify`, `find`, `duplicates`, `reclassify-noise` | each exits 0; `stats` counts equal `db.stats()`; `verify` reports ok; `find` lists the matched paths; `duplicates` lists the identical pair as one group; `reclassify-noise` leaves matched rows unchanged | tests/e2e/test_pipeline.py |
| TC-61 | positive | e2e | AC-11 | none | invoke `photos_finder.cli.app:app` with `--help` through `CliRunner`, as the console script does | exit 0; the command list includes `scan`, `resume`, `report`, `web`. INVARIANT: the app already exposes these commands | tests/e2e/test_pipeline.py |
| TC-62 | edge | integration | AC-11 | images whose colour is just inside, just outside the 0.45 threshold, another face and none | scan | the inside image has a match; the outside, other and no-face images have none | tests/e2e/test_pipeline.py |
| TC-63 | edge | e2e | AC-11 | a scan root with no media at all | `scan`, `report`, `stats`, `find`, `duplicates` | all exit 0; reports list zero matches; stats show zeros; find and duplicates print nothing matched | tests/e2e/test_pipeline.py |
| TC-64 | edge | e2e | AC-11 | two byte-identical my-face images, a re-encoded copy, and a byte-identical non-matching copy | scan then `duplicates` | the identical matched pair is in one group; the non-matching copy is absent (hashes only exist for matched media) | tests/e2e/test_pipeline.py |
| TC-65 | positive | integration | AC-21 | two independent `tmp_path` environments built from the same generators | the same scan and report flow runs in each | sorted relative matched paths and counters are equal | tests/e2e/test_pipeline.py |

### Incremental scan (AC-12) in tests/test_scan_incremental.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-66 | positive | integration | AC-12 | completed scan of N files (all at least 256 bytes), `checkpoint.every_files=1` | `resume`, then `scan`, with no changes | `counters["processed"] == 0` each time and `counters["skipped"] == N`; the fake engine's `detect` call count does not increase | tests/test_scan_incremental.py |
| TC-67 | positive | integration | AC-12 | completed scan of N=5 files | `os.utime` changes one file's mtime, then `resume` (and, separately, `scan`); then `resume` again | first run `processed == 1`, N-1 skipped, the fake saw only that file; second run `processed == 0`; unchanged rows keep identical data | tests/test_scan_incremental.py |
| TC-68 | positive | integration | AC-12 | completed scan of N files including a corrupt file and a tiny file | `scan --full-scan` via `CliRunner`, twice | `processed` equals the number of files at least 256 bytes both times (every one reprocessed, fake call log covers all); the tiny file counts under `skipped_too_small`; results compared as sorted sets; second run identical | tests/test_scan_incremental.py |
| TC-69 | edge | integration | AC-12 | `every_seconds` very large; `every_files=1` with 3 files, then `every_files=3` with 3 files | scan; then an all-unchanged resume | `checkpoints` has 3 rows in the first case and 1 in the second; an unchanged resume writes none | tests/test_scan_incremental.py |

### Browser (AC-15, AC-16, AC-17)

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-70 | positive | e2e | AC-15 | `results.html` from `generate_html` over a seeded DB with image and video matches (one name with unicode, spaces and special characters); opened with `file://` in Chromium (`page` fixture; markers `browser`, `e2e`) | page loads; type part of a path in `#search`; select Videos in `#type` | all `.card` elements visible initially; non-matching cards hidden and matching ones kept; Videos shows only video cards; every visible thumbnail has `naturalWidth > 0` | tests/e2e/test_report_browser.py |
| TC-71 | edge | e2e | AC-15 | same report plus a `pageerror` listener | type a query matching nothing; type a mixed-case part of a path; clear the box; type the unicode substring; select Videos then type a path that matches only an image | 0 visible cards for no-match; mixed case matches; clearing restores all; unicode substring shows its card; Videos plus image-only query shows 0; no JS errors | tests/e2e/test_report_browser.py |
| TC-72 | edge | e2e | AC-15 | report generated from an empty database | open in Chromium, type in `#search`, change `#type` | page loads with 0 cards and no JS errors | tests/e2e/test_report_browser.py |
| TC-73 | positive | e2e | AC-16 | `live_server` (uvicorn running `create_app(config)` in a background thread on a free localhost port) over a seeded DB with image and video matches | Chromium opens the page; type in `#q`; pick a value in `#t` | cards render; search and type filter hide and show cards correctly (explicit waits, no sleeps); thumbnails have `naturalWidth > 0`; the server is shut down after the test | tests/e2e/test_web_browser.py |
| TC-74 | edge | e2e | AC-16 | the `live_server` fixture used by two consecutive tests | each test opens the page, filters, and the server stops | each gets a working free port; the thread stops and the port is released; no leaked thread; no state shared | tests/e2e/test_web_browser.py |
| TC-75 | negative | unit | AC-17 | a stub Playwright whose `chromium.launch` raises the "Executable doesn't exist" error | `launch_chromium_or_fail` is called | raises `pytest.fail` (a `Failed` exception), not `Skipped` or xfail, with a message containing `uv run python -m playwright install chromium` | tests/test_browser_guard.py |
| TC-76 | negative | integration | AC-17 | an inner `python -I -m pytest` run on a tiny browser-marked test using the suite's browser fixture, with `PLAYWRIGHT_BROWSERS_PATH` pointing at an empty tmp dir | the inner run executes | non-zero return code; output contains the install hint; the summary shows failed or error and no skipped | tests/test_browser_guard.py |

### Policy (AC-18, AC-21) in tests/test_test_policy.py, tests/test_realmodel_smoke.py, tests/test_isolation.py

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-77 | negative | unit | AC-18 | autouse socket guard active; a loopback listener on an ephemeral port | connect to `127.0.0.1:<port>`, `::1`, `localhost`; then to `192.0.2.1:80` and a public hostname | loopback connects succeed; the others raise immediately with an error naming the blocked host. INVARIANT: the guard is test infrastructure written in the tests stage with no production dependency, so no honest red state exists | tests/test_test_policy.py |
| TC-78 | negative | unit | AC-18 | default run, `PF_REAL_MODEL` unset | `FaceEngine(det_size=(640, 640))` and `FaceAnalysis(...)` are built outside the `realmodel` marker; a test using only the `engine_factory` fake | the guard raises a clear error; no model download or onnxruntime session starts; the fake path never touches the guard. INVARIANT: guard is test infrastructure | tests/test_test_policy.py |
| TC-79 | negative | unit | AC-18 | default run with the suite's cwd isolation | resolve `Path("config.yaml")`, `Path("outputs")`, `Path("reference")`; call `AppConfig()` defaults and `load_config(None)` | none resolves inside the repo root; cwd is under `tmp_path`; default paths point into `tmp_path`; the repo's tracked `config.yaml` is not read. INVARIANT: isolation fixture is test infrastructure | tests/test_test_policy.py |
| TC-80 | positive | integration | AC-18 | test marked `realmodel` and gated on `PF_REAL_MODEL=1`; blank generated image under `tmp_path` | a real `FaceEngine` is built and `detect` runs on the image | returns 0 faces; with `PF_REAL_MODEL` unset the test is skipped and the default run builds no real engine. INVARIANT: skipped in the default run, only opt-in runs it | tests/test_realmodel_smoke.py |
| TC-81 | edge | integration | AC-18 | inner pytest subprocess collecting the real-model smoke test with `PF_REAL_MODEL` unset, `0`, empty, `yes`, `true` | each inner run executes | the test is skipped in every case, no `FaceEngine` is built; only the exact value `1` enables it (that case is not run in the default suite). INVARIANT: skip logic is test infrastructure | tests/test_test_policy.py |
| TC-82 | positive | integration | AC-21 | root handlers and `os.getcwd()` captured; `cli_state_guard()` context | inside it, run `stats` (exit 0) and `verify` with a missing reference path (exit 1), both through `CliRunner`, which call `cfg()` and `setup_logging` | after the guard exits, root handlers equal the captured list (no leaked `app.log` or `errors.log` handler) and cwd is unchanged. INVARIANT: the restore fixture is test infrastructure and uses commands that need no seam | tests/test_isolation.py |
| TC-83 | edge | integration | AC-21 | inner `python -I -m pytest -p no:cacheprovider` runs over `tests/test_scan_engine_seam.py` and `tests/test_cli.py` | run in order A,B; run in order B,A; run twice | the same pass set each time, so nothing leaks through the patched default factory, env vars or tmp dirs | tests/test_isolation.py |

### Unit coverage and config (AC-19, AC-20)

| ID | Category | Level | Criterion | Given | When | Then | File |
|----|----------|-------|-----------|-------|------|------|------|
| TC-84 | positive | unit | AC-19 | `fake_face_analysis` (fake with `prepare` and `get`) | call `FaceEngine.__init__`, `_providers`, `prepare_detector`, `normalize`, `cosine_similarity`, `detect`, `build_identity_embedding`, `load_image_bgr`, `create_thumbnail`, `reference_image_variants`, `reference_image_tiles`, `tile_starts` | specified values: normalized vectors have unit norm; cosine of identical is 1 and of opposite is -1 and the zero vector does not raise; tiles cover the image, the last tile aligned to the end with no duplicates, for lengths below, equal to and just above the tile size; thumbnail file written and decodable. INVARIANT: characterizes existing code, passes before implementation | tests/test_face_engine.py |
| TC-85 | edge | unit | AC-19 | generated images, an empty file, a non-image file, a broken symlink, a root that does not exist, an empty root, an ignore path nested in a root | `perceptual_hashes`, `sha256_file`, `stat_path`, `human_size` (0, 1023, 1024, 1048576), `iter_media_files` with `skip_network_mounts=False` | identical images give equal hashes; non-image input gives all-`None` hashes without raising; the empty-input SHA-256 digest is exact; sizes format correctly; missing and empty roots yield nothing and do not raise; a broken symlink does not crash iteration; ignored paths excluded (set comparisons). INVARIANT: existing behaviour | tests/test_files.py |
| TC-86 | positive | unit | AC-19 | `Database` on `tmp_path`, seeded through the public API | `needs_processing`, `upsert_media`, `duplicate_groups`, `stats`, `verify_integrity`, `add_error`, `checkpoint` | `needs_processing` is true on changed inode, size or mtime and false when unchanged; `upsert_media` updates in place; `duplicate_groups` groups equal hashes; `stats` counts; `verify_integrity` is ok; error and checkpoint rows are written. INVARIANT: existing behaviour | tests/test_database.py |
| TC-87 | edge | unit | AC-19 | `FakeFaceEngine`, a generated image, a short MJPG video, a 1-frame clip, a clip reporting fps 0, a non-video file named `.avi` | `MediaProcessor.process` | image match and no-match; video match records a timestamp and frame number; the 1-frame clip processes without error; fps 0 falls back to 30; the bad file returns `failed` with the "cannot open" error rather than raising. INVARIANT: existing behaviour | tests/test_processor.py |
| TC-88 | positive | unit | AC-19 | `seed_db` with matched, internal-path (inside `output_dir`) and failed rows | markdown and HTML report generation, `filter_internal_matches`, `is_internal_path`, `split_failed_media` | reports list only matched, non-internal paths; failed media appears in its own section; files written under `reports_dir`. INVARIANT: existing behaviour | tests/test_reports.py |
| TC-89 | edge | unit | AC-19 | the media generators and `FakeFaceEngine` | called twice with the same arguments, for every colour and size parameter | identical bytes and embeddings; every fixture is over 256 bytes (asserted in the helper); video opens with `cv2.VideoCapture` and has at least 1 frame; embeddings are L2-normalised; "my face" versus other straddles the 0.45 threshold. INVARIANT: test infrastructure only | tests/test_helpers.py |
| TC-90 | positive | unit | AC-20 | `.github/workflows/ci.yml` parsed with `yaml` | read `runs-on` and the steps | `macos-14`; steps in order: `uv sync --extra dev`, `ruff check .`, `mypy photos_finder`, `python -m playwright install chromium`, pytest with `--cov=photos_finder` and `--cov-fail-under=75` | tests/test_project_config.py |
| TC-91 | positive | unit | AC-20 | `pyproject.toml` parsed with `tomllib`; `uv.lock` read as text | read the dev extra and pytest ini options | `httpx` and `pytest-playwright` in `optional-dependencies.dev`; markers `realmodel`, `browser`, `e2e` registered; `uv.lock` contains both packages | tests/test_project_config.py |

## Invariant cases (expect_red: false)

TC-53, TC-54, TC-55, TC-57, TC-58, TC-61, TC-77, TC-78, TC-79, TC-80, TC-81, TC-82, TC-84, TC-85, TC-86, TC-87, TC-88, TC-89.

Reasons, in short:
- TC-53, TC-57, TC-58, TC-61: existing CLI behaviour (`web`, `clean`, app command list) that changing is a non-goal for.
- TC-54, TC-55: `reports/generator.py` already escapes.
- TC-77 to TC-82, TC-89: test infrastructure with no production dependency, or skipped by default.
- TC-84 to TC-88: characterization of existing modules that pass today and exist to lift coverage and guard CR-2, CR-3 and CR-4.

All other cases depend on the new seam, pruning, lifecycle fixes, reference filtering, escaping, httpx or CI and config changes, so they must fail before implementation.

## Not tested (and why)

- Total coverage at least 75% is not a test. Running `pytest --cov` inside the suite would recurse, so CI enforces it with `--cov-fail-under=75` and TC-90 checks that flag is present. AC-19 is covered by TC-84 to TC-89 and TC-90.
- `checkpoint.every_files=0` (modulo by zero): the spec does not say reject or tolerate, so no test pins it.
- A reference path that is a file rather than a folder, a symlink in `reference/`, an unreadable reference folder: unspecified.
- Pruning on an interrupted scan, symlinked or case-insensitive scan roots, and rows whose file is skipped by `ignore_paths`: unspecified.
- Thumbnail deletion raising `OSError` (permissions): unspecified.
- A missing `--config` file or corrupt database: not in the spec.
- Real InsightFace models in CI: out of scope, only the opt-in TC-80.
- Viewer redesign, delete button, face detection changes: non-goals (CR-2, CR-3, CR-4).
- Percent-encoding of `#`, `?`, `%` in thumbnail URLs: spec requires HTML escaping only.

## Regression scope

Existing tests that must stay green because they cover touched code:
- `tests/test_database.py` (identity round trip; `Database` gains a prune method and changes `replace_matches` and `search_matches`).
- `tests/test_config.py` (`AppConfig` construction, used by the `app_config` factory).
- `tests/test_classifier.py` (the 256-byte rule that TC-23 builds on).

Existing behaviour also pinned by new tests: stored identity is never refreshed (TC-43), `clean` (TC-57, TC-58), `benchmark` and old call forms of `run_scan` and `prepare_identity` (TC-08).

## Spec gaps

- **AC-1 / BR-001 / BR-002 API shapes.** The prune method name and signature are unspecified (TC-11 depends on T5). How `Database` learns `thumbnails_dir` for thumbnail cleanup is also unspecified: constructor argument or method parameter. The implementer chooses and the test writer adapts. `prepare_identity` already returns the int identity id, so TC-02 asserts that.
- **AC-1:** how many times `engine_factory` is called per `run_scan` (identity setup plus the main engine) is not stated. Tests assert only that results come from the factory.
- **AC-3:** the CLI wording of the counter is not stated. Tests assert the key `pruned` in `counters` and the text `pruned` with its value in output. `resume` also prints counters. Whether pruning runs when a scan is interrupted is unspecified; TC-20 assumes no prune when setup fails.
- **BR-001:** "lies under" is not defined for symlinked roots, relative paths or case-insensitive macOS volumes. TC-14 assumes directory-boundary matching. Rows for files skipped by `ignore_paths` are not addressed.
- **BR-002:** deletion errors (`OSError`) are unspecified. Whether the report's "failed media" section lists a row that failed after previously having matches is not stated. Whether `matched` is ever persisted as `scan_status` is not stated (conventions list it, scan.py does not use it).
- **BR-003:** how the "configured image extensions (including RAW)" reach `build_identity_embedding` is not stated, so the signature change is left to the implementer. TC-40 drives it through config and a recorded loader. `FakeFaceEngine` must reuse the real `build_identity_embedding` (see Shared infrastructure) or AC-8 and AC-9 tests would not exercise the filter.
- **AC-9:** the spec names `scan` and `reindex`; `resume` shares the code path, and TC-42 assumes the same message and exit 1 (its prefix is "Resume setup failed"). Rich may wrap long paths, so tests collapse whitespace before matching.
- **AC-10 / BR-004:** the example name contains `/` (in `</script>`), which cannot be in a real file name, so that literal is tested through DB-seeded paths and real files cover the other characters. The web UI lower-cases `data-path` for filtering; "round-trips" is compared case-insensitively.
- **AC-11:** `find` and `duplicates` output formats are not specified (tests check path presence and group membership). The duplicate pair is made from byte-identical copies, since hashes exist only for matched media.
- **AC-12:** no counter named for "reprocessed" exists; tests use `counters["processed"]` (reprocessed) and `counters["skipped"]` (unchanged plus too small) together with the fake engine's call log. Tests must avoid too-small files when asserting `skipped == N`.
- **AC-13:** "configured host and port" does not match the code. `web` takes `--host` and `--port` CLI options, defaults 127.0.0.1 and 8765, and config has no such fields. TC-53 tests the options. "One card" is tied to the current `.card` markup and `data-path`.
- **AC-15 / AC-16:** selectors (`#search`, `#type` in the report; `#q`, `#t` in the web UI; `.card`; `data-path`) depend on current markup that CR-2 will rebuild. Search is assumed to be a case-insensitive substring match and an empty query restores all cards.
- **AC-17:** how a missing Chromium is detected and the failure type are unspecified. TC-75 and TC-76 assert only the failure, the install hint and the absence of skips.
- **AC-18:** how network, model and repo-file access is blocked is unspecified. The plan assumes autouse fixtures in `tests/conftest.py` (socket guard, `FaceAnalysis` guard, cwd isolation).
- **AC-19 / config:** whether 75% is checked by a test or only by CI is unspecified (plan: CI only). `.factory/config.json` still has `coverage.min_total` 80 while the spec and CI use 75; the user should reconcile it.
- **AC-14:** the exit code 1 and `Aborted` message for non-DELETE input are existing behaviour, pinned by TC-58, not stated in the spec.
- **AC-21:** "any order" has no random-order plugin in the dev extra, so TC-83 uses explicit order reversal and repeat runs by subprocess.
