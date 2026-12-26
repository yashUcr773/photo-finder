# ADR-007: Bookmarks are stored by file path, with no foreign key to media

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-002

## Context

Bookmarks must survive rescans, including `--full-scan`, and the pruning of a deleted file's media row (BR-001). They must show again if the file comes back at the same path. Media rows are deleted and re-created with new ids by pruning.

## Decision

A new table `bookmarks(path TEXT PRIMARY KEY, created_at TEXT)` with no foreign key. It is created with `CREATE TABLE IF NOT EXISTS` on open, so no migration is needed. The viewer lists a bookmark only when a listed media row has that path. `set_bookmark` is idempotent (`INSERT OR IGNORE` and `DELETE`). The API takes a media id, resolves it to a path through `Database.listed_media_path`, and refuses ids that are not currently listed.

## Alternatives considered

- **A `bookmarked` column on `media`:** lost whenever the row is pruned or re-created.
- **A `bookmarks` table keyed by `media_id` with a foreign key:** cascades away on prune, so bookmarks would not survive.

## Consequences

- Bookmarks of files that no longer exist stay in the table silently, and are neither listed nor counted.
- The future delete feature has to remove the bookmark with the file.
- The header count is computed in `web/app.py` from the listed, non-internal rows, because `Database.bookmark_count()` cannot exclude the app's own folders. The browser adjusts the count by +1 or -1 on a click, so it can drift when two tabs are open until reload (open minor finding).
