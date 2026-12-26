# SQLite schema

The schema lives in `photos_finder/database/schema.py`.

Important indexes:

- `idx_media_rescan`: incremental scan lookups
- `idx_media_status`: status and verification queries
- `idx_media_type`: media filtering
- `idx_media_hash`: duplicate checks
- `idx_matches_similarity`: result ranking
- `idx_matches_media`: report joins
- `idx_matches_thumbnail`: exact-path check before deleting an unreferenced thumbnail (CR-001, `matches(thumbnail_path)`)

## Tables added later

- `bookmarks(path TEXT PRIMARY KEY, created_at TEXT)` (CR-002): starred files of the web viewer, keyed by file path. There is no foreign key to `media`, so a bookmark survives rescans and the pruning of its media row, and shows again when the file reappears. The table is created on first open (`CREATE TABLE IF NOT EXISTS`), so no migration is needed. The primary key is the only index.
