from pathlib import Path

from photos_finder.database.db import Database
from tests.helpers.db_seed import seed_media


def test_prune_scans_matches_table_at_most_once(tmp_path: Path) -> None:
    thumbs = tmp_path / "thumbs"
    with Database(tmp_path / "db.sqlite", thumbnails_dir=thumbs) as db:
        doomed = [
            seed_media(db, tmp_path / "gone" / f"g{i}.jpg", thumbnails_dir=thumbs)
            for i in range(20)
        ]
        kept = [
            seed_media(db, tmp_path / "keep" / f"k{i}.jpg", create_file=True, thumbnails_dir=thumbs)
            for i in range(20)
        ]
        statements: list[str] = []
        db.conn.set_trace_callback(statements.append)
        count, _ = db.prune_missing([tmp_path / "gone"])
        db.conn.set_trace_callback(None)

    assert count == len(doomed)
    assert all(thumb.is_file() for item in kept for thumb in item.thumbnails)
    assert not any(thumb.exists() for item in doomed for thumb in item.thumbnails)
    scans = [s for s in statements if "DISTINCT thumbnail_path" in s or "LIKE" in s]
    assert len(scans) <= 1
