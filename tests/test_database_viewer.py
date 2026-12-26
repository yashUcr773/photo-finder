"""Database support for the paged viewer and for bookmarks (CR-002)."""

from pathlib import Path

from tests.helpers.db_seed import bookmark_paths, open_db, query, seed_identity, seed_media
from tests.helpers.scan_env import make_config


def test_cr2_tc2_viewer_items_returns_one_row_per_listed_file_with_its_best_match(
    tmp_path: Path,
) -> None:
    config = make_config(tmp_path)
    three = Path("/seeded/three.jpg")
    one = Path("/seeded/one.jpg")
    with open_db(config) as db:
        seed_identity(db)
        seed_media(
            db,
            three,
            faces=3,
            similarities=[0.71, 0.82, 0.64],
            thumbnails_dir=config.thumbnails_dir,
            thumbnail_names=["t71.jpg", "t82.jpg", "t64.jpg"],
        )
        seed_media(db, one, similarity=0.5)
        seed_media(db, Path("/seeded/failed.jpg"), status="failed", similarity=0.99)
        seed_media(db, Path("/seeded/skipped.jpg"), status="skipped", similarity=0.98)

        items, total = db.viewer_items()

    assert [row["path"] for row in items] == [str(three), str(one)]
    assert total == 2
    assert items[0]["similarity"] == 0.82
    assert Path(items[0]["thumbnail_path"]).name == "t82.jpg"


def test_cr2_tc53_set_bookmark_is_idempotent_and_counts_listed_bookmarks(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    first, second = Path("/seeded/first.jpg"), Path("/seeded/second.jpg")
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, first)
        seed_media(db, second)
        counts = [db.bookmark_count()]

        db.set_bookmark(str(first), True)
        counts.append(db.bookmark_count())
        db.set_bookmark(str(first), True)
        counts.append(db.bookmark_count())
        stored = query(config, "SELECT path, created_at FROM bookmarks")
        db.set_bookmark(str(first), False)
        counts.append(db.bookmark_count())

    assert counts == [0, 1, 1, 0]
    assert [row["path"] for row in stored] == [str(first)]
    assert stored[0]["created_at"] is not None
    assert bookmark_paths(config) == []
