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
