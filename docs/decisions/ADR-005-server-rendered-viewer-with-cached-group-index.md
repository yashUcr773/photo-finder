# ADR-005: Server-rendered viewer with a cached copy-group index

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-002

## Context

The web viewer loaded every match with `search_matches(limit=100000)` and drew one card per face match, with search and type filtering in browser JavaScript. The user wanted one card per file, copies shown together, pagination and bookmarks. The viewer has to stay a single-user local server with no JavaScript build step, and it needs to stay fast at around 10,000 matched photos.

## Decision

Option A from the spec: the server renders each page.

- `Database.viewer_items()` returns one row per listed media file with its representative match (BR-006).
- Pure modules do the logic: `web/grouping.py` (copy groups, BR-005), `web/paging.py` (query parsing, ordering, group-aware pagination) and `web/render.py` (all escaped HTML and a small inline script).
- `web/app.py` keeps the routes. Filters, sort and page size are plain GET parameters, so the URL carries all state.
- Copy groups are cached in memory in `_GroupCache`.

As built, the cache is keyed on each listed row's (id, path, type, sha256, phash, dhash), not on the `PRAGMA data_version` token the spec suggested. Every request still runs `viewer_items()`, but grouping is rebuilt only when a grouping input changes.

## Alternatives considered

- **B, JSON API plus client-side rendering:** cleaner for later UI work, but a lot of hand-written JavaScript with no build step, escaping moved into JavaScript, and most criteria testable only in a browser.
- **C, precompute `copy_group_id` at scan time:** fastest pages, but it ties the scanner to viewer policy. Changing `copy_max_distance` would need a regroup command, and existing databases would need a backfill.

## Consequences

- Most behaviour is testable with TestClient and unit tests; escaping stays in Python where BR-004 is enforced.
- The first request after a grouping input changes pays the grouping cost. While a scan is running, that can be every request.
- Every request reads all listed rows from SQLite, then filters, orders and pages in Python. This is fine at the target size and is the place to optimise first if libraries grow.
- The cache is per process.
