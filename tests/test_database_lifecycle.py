import os
import sqlite3
from pathlib import Path

import pytest

from photos_finder.database.db import Database
from tests.helpers.db_seed import open_db, prune, seed_identity, seed_media
from tests.helpers.media import write_thumbnail


def match_count(db: Database) -> int:
    return int(db.conn.execute("SELECT COUNT(*) AS c FROM matches").fetchone()["c"])


def media_paths(db: Database) -> set[str]:
    return {row["path"] for row in db.conn.execute("SELECT path FROM media").fetchall()}


def match_payload(db: Database, thumbs: list[Path | None]) -> list[dict]:
    identity = db.get_identity("primary")
    assert identity is not None
    return [
        {
            "identity_id": int(identity["id"]),
            "face_index": index,
            "bbox": [0.0, 0.0, 1.0, 1.0],
            "embedding": [1.0, 0.0, 0.0, 0.0],
            "similarity": 0.9,
            "thumbnail_path": str(thumb) if thumb is not None else None,
        }
        for index, thumb in enumerate(thumbs)
    ]


def four_rows(tmp_path: Path) -> tuple[Database, Path, dict[str, Path]]:
    root = tmp_path / "photos"
    elsewhere = tmp_path / "elsewhere"
    thumbs = tmp_path / "thumbs"
    db = open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs)
    seed_identity(db)
    paths = {
        "present_in": root / "present.jpg",
        "missing_in": root / "missing.jpg",
        "missing_out": elsewhere / "missing.jpg",
        "present_out": elsewhere / "present.jpg",
    }
    for name, path in paths.items():
        seed_media(
            db,
            path,
            thumbnails_dir=thumbs,
            thumbnail_names=[f"{name}.jpg"],
            create_file=name.startswith("present"),
        )
    return db, root, paths


def test_tc11a_prune_removes_only_missing_rows_under_the_roots(tmp_path: Path) -> None:
    db, root, paths = four_rows(tmp_path)
    with db:
        removed = prune(db, [root])
        remaining = media_paths(db)
        matches_left = match_count(db)

    assert set(removed) == {str(tmp_path / "thumbs" / "missing_in.jpg")}
    assert remaining == {str(paths[k]) for k in ("present_in", "missing_out", "present_out")}
    assert matches_left == 3


def test_tc11b_prune_with_no_roots_deletes_nothing(tmp_path: Path) -> None:
    db, _root, paths = four_rows(tmp_path)
    with db:
        removed = prune(db, [])
        remaining = media_paths(db)

    assert removed == []
    assert remaining == {str(path) for path in paths.values()}


def test_tc30_search_matches_returns_only_processed_media(tmp_path: Path) -> None:
    with open_db(tmp_path / "db.sqlite") as db:
        seed_identity(db)
        seed_media(db, tmp_path / "processed.jpg", status="processed", similarity=0.90)
        seed_media(
            db, tmp_path / "clip.mp4", status="processed", media_type="video", similarity=0.97
        )
        for status in ("skipped", "failed", "pending"):
            seed_media(db, tmp_path / f"{status}.jpg", status=status, similarity=0.99)
        everything = {str(tmp_path / "processed.jpg"), str(tmp_path / "clip.mp4")}

        def found(**kwargs: object) -> set[str]:
            return {row["path"] for row in db.search_matches(**kwargs)}  # type: ignore[arg-type]

        assert found() == everything
        assert found(media_type="image") == {str(tmp_path / "processed.jpg")}
        assert found(media_type="video") == {str(tmp_path / "clip.mp4")}
        assert found(path_contains="processed") == {str(tmp_path / "processed.jpg")}
        assert found(path_contains="failed") == set()
        assert found(min_similarity=0.95) == {str(tmp_path / "clip.mp4")}
        assert found(min_similarity=0.995) == set()
        assert len(db.search_matches(limit=1)) == 1
        assert db.search_matches(limit=0) == []
        assert db.stats()["media_total"] == 5


def test_tc34_replace_matches_deletes_only_unreferenced_thumbnails(tmp_path: Path) -> None:
    thumbs = tmp_path / "thumbs"
    decoy = write_thumbnail(tmp_path / "elsewhere" / "decoy.jpg")
    with open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs) as db:
        seed_identity(db)
        t0 = write_thumbnail(thumbs / "t0.jpg")
        t1 = write_thumbnail(thumbs / "t1.jpg")
        row = seed_media(db, tmp_path / "x.jpg")
        db.replace_matches(row.media_id, match_payload(db, [t0, t1, decoy]))

        db.replace_matches(row.media_id, match_payload(db, [t0]))

    assert t0.exists()
    assert not t1.exists()
    assert decoy.exists()


def build_unsafe_row(tmp_path: Path):
    thumbs = tmp_path / "thumbs"
    thumbs.mkdir()
    outside = write_thumbnail(tmp_path / "outside.jpg")
    precious = write_thumbnail(tmp_path / "precious.jpg")
    evil = write_thumbnail(tmp_path / "thumbs_evil" / "evil.jpg")
    target = write_thumbnail(tmp_path / "linked_target.jpg")
    link = thumbs / "link.jpg"
    os.symlink(target, link)
    genuine = write_thumbnail(thumbs / "genuine.jpg")
    db = open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs)
    seed_identity(db)
    row = seed_media(db, tmp_path / "photos" / "gone.jpg")
    traversal = thumbs / ".." / "precious.jpg"
    db.replace_matches(row.media_id, match_payload(db, [outside, traversal, evil, link, genuine]))
    return (
        db,
        row,
        {"outside": outside, "precious": precious, "evil": evil, "target": target},
        genuine,
    )


@pytest.mark.parametrize("action", ["replace", "prune"])
def test_tc35_files_outside_thumbnails_dir_are_never_deleted(tmp_path: Path, action: str) -> None:
    db, row, outside, genuine = build_unsafe_row(tmp_path)
    with db:
        if action == "replace":
            db.replace_matches(row.media_id, [])
        else:
            prune(db, [tmp_path / "photos"])

    for name, path in outside.items():
        assert path.exists(), f"{name} was deleted but lies outside thumbnails_dir"
    assert not genuine.exists()


@pytest.mark.parametrize("first_removal", ["replace", "prune"])
def test_tc36_shared_thumbnail_survives_until_its_last_match_is_gone(
    tmp_path: Path, first_removal: str
) -> None:
    thumbs = tmp_path / "thumbs"
    shared = write_thumbnail(thumbs / "shared.jpg")
    with open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs) as db:
        seed_identity(db)
        first = seed_media(db, tmp_path / "photos" / "first.jpg")
        second = seed_media(db, tmp_path / "other" / "second.jpg")
        db.replace_matches(first.media_id, match_payload(db, [shared]))
        db.replace_matches(second.media_id, match_payload(db, [shared]))

        if first_removal == "replace":
            db.replace_matches(first.media_id, [])
        else:
            prune(db, [tmp_path / "photos"])
        survived = shared.exists()

        db.replace_matches(second.media_id, [])

    assert survived
    assert not shared.exists()


def test_tc37_missing_and_null_thumbnails_do_not_break_removal(tmp_path: Path) -> None:
    thumbs = tmp_path / "thumbs"
    with open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs) as db:
        seed_identity(db)
        row = seed_media(db, tmp_path / "x.jpg")
        db.replace_matches(row.media_id, match_payload(db, [thumbs / "never_written.jpg", None]))

        db.replace_matches(row.media_id, [])

        assert match_count(db) == 0
        assert db.verify_integrity() == (True, "ok")


LEGACY_SCHEMA = """
CREATE TABLE identities (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, reference_path TEXT NOT NULL,
    embedding BLOB NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE media (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, inode INTEGER, device INTEGER,
    size INTEGER, modified_time REAL, hash TEXT, phash TEXT, ahash TEXT, dhash TEXT,
    media_type TEXT NOT NULL, duration REAL, width INTEGER, height INTEGER,
    scan_status TEXT NOT NULL, error TEXT, scanned_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE matches (
    id INTEGER PRIMARY KEY, media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    identity_id INTEGER NOT NULL REFERENCES identities(id) ON DELETE CASCADE,
    face_index INTEGER NOT NULL, bbox TEXT NOT NULL, embedding BLOB NOT NULL,
    similarity REAL NOT NULL, timestamp REAL, frame_number INTEGER, thumbnail_path TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def tables(path: Path) -> set[str]:
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {row[0] for row in rows}


def test_cr2_tc54_bookmarks_survive_upserts_and_pruning_on_a_pre_cr2_database(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "old.sqlite"
    root = tmp_path / "photos"
    photo = root / "gone.jpg"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(LEGACY_SCHEMA)
        conn.execute(
            "INSERT INTO identities (id, name, reference_path, embedding)"
            " VALUES (1, 'primary', 'r', x'00')"
        )
        conn.execute(
            "INSERT INTO media (id, path, media_type, scan_status)"
            " VALUES (1, ?, 'image', 'processed')",
            (str(photo),),
        )
        conn.execute(
            "INSERT INTO matches (media_id, identity_id, face_index, bbox, embedding, similarity)"
            " VALUES (1, 1, 0, '[]', x'00', 0.9)"
        )
    assert "bookmarks" not in tables(db_path)

    with Database(db_path) as db:
        assert "bookmarks" in tables(db_path)
        assert db.conn.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 1
        assert db.conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 1
        db.set_bookmark(str(photo), True)
        db.set_bookmark(str(photo), True)
        db.set_bookmark(str(root / "absent.jpg"), False)
        rows = db.conn.execute("SELECT path FROM bookmarks").fetchall()
        assert [row["path"] for row in rows] == [str(photo)]
        assert db.bookmark_count() == 1
        key = [r for r in db.conn.execute("PRAGMA table_info(bookmarks)") if r["pk"] == 1]
        assert [r["name"] for r in key] == ["path"]

        db.upsert_media(
            path=photo,
            inode=1,
            device=1,
            size=10,
            modified_time=2.0,
            media_type="image",
            status="processed",
        )
        assert db.conn.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0] == 1
        prune(db, [root])
        assert db.conn.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 0
        assert db.conn.execute("SELECT path FROM bookmarks").fetchall()[0]["path"] == str(photo)
        assert db.bookmark_count() == 0
