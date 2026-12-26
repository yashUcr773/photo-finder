from pathlib import Path

import numpy as np
import pytest

from photos_finder.database.db import Database, embedding_from_blob


def test_identity_round_trip(tmp_path) -> None:
    db_path = tmp_path / "db.sqlite"
    embedding = np.ones(512, dtype=np.float32)
    with Database(db_path) as db:
        identity_id = db.upsert_identity("primary", tmp_path / "refs", embedding)
        row = db.get_identity("primary")
    assert identity_id == 1
    assert row is not None
    assert embedding_from_blob(row["embedding"]).shape == (512,)


def test_tc86_needs_processing_follows_inode_size_mtime_and_status(tmp_path) -> None:
    path = tmp_path / "a.jpg"
    with Database(tmp_path / "db.sqlite") as db:
        assert db.needs_processing(path, 1, 100, 10.0)
        db.upsert_media(
            path=path,
            inode=1,
            device=1,
            size=100,
            modified_time=10.0,
            media_type="image",
            status="processed",
        )
        assert not db.needs_processing(path, 1, 100, 10.0)
        assert db.needs_processing(path, 2, 100, 10.0)
        assert db.needs_processing(path, 1, 101, 10.0)
        assert db.needs_processing(path, 1, 100, 11.0)
        db.upsert_media(
            path=path,
            inode=1,
            device=1,
            size=100,
            modified_time=10.0,
            media_type="image",
            status="failed",
            error="bad",
        )
        assert db.needs_processing(path, 1, 100, 10.0)


def test_tc86_upsert_media_updates_in_place_and_keeps_hashes(tmp_path) -> None:
    path = tmp_path / "a.jpg"
    with Database(tmp_path / "db.sqlite") as db:
        first = db.upsert_media(
            path=path,
            inode=1,
            device=1,
            size=100,
            modified_time=1.0,
            media_type="image",
            status="processed",
            sha256="abc",
        )
        second = db.upsert_media(
            path=path,
            inode=1,
            device=1,
            size=200,
            modified_time=2.0,
            media_type="image",
            status="processed",
        )
        row = db.get_media_by_path(path)
        total = db.conn.execute("SELECT COUNT(*) AS c FROM media").fetchone()["c"]

    assert first == second
    assert total == 1
    assert row is not None
    assert (row["size"], row["hash"]) == (200, "abc")


def test_tc86_duplicate_groups_stats_errors_checkpoints_and_integrity(tmp_path) -> None:
    with Database(tmp_path / "db.sqlite") as db:
        for name, digest in (("a", "h1"), ("b", "h1"), ("c", "h2")):
            db.upsert_media(
                path=tmp_path / f"{name}.jpg",
                inode=1,
                device=1,
                size=100,
                modified_time=1.0,
                media_type="image",
                status="processed",
                sha256=digest,
            )
        db.add_error(tmp_path / "a.jpg", "process", "x" * 5000)
        db.checkpoint("main", tmp_path, "a.jpg")
        groups = db.duplicate_groups()
        stats = db.stats()
        error = db.conn.execute("SELECT message FROM errors").fetchone()
        checkpoints = db.conn.execute("SELECT COUNT(*) AS c FROM checkpoints").fetchone()["c"]
        integrity = db.verify_integrity()

    assert len(groups) == 1
    assert groups[0]["count"] == 2
    assert set(groups[0]["paths"].split("\n")) == {str(tmp_path / "a.jpg"), str(tmp_path / "b.jpg")}
    assert stats["media_total"] == 3
    assert stats["errors_total"] == 1
    assert stats["by_status"] == {"processed": 3}
    assert len(error["message"]) == 4000
    assert checkpoints == 1
    assert integrity == (True, "ok")


def add_row(db: Database, path: Path, sha: str | None, status: str) -> None:
    db.upsert_media(
        path=path,
        inode=1,
        device=1,
        size=100,
        modified_time=1.0,
        media_type="image",
        status=status,
        sha256=sha,
    )


def test_cr2_tc75_duplicates_count_only_processed_or_matched_partners(tmp_path: Path) -> None:
    with Database(tmp_path / "db.sqlite") as db:
        add_row(db, tmp_path / "a1.jpg", "h1", "processed")
        add_row(db, tmp_path / "a2.jpg", "h1", "matched")
        add_row(db, tmp_path / "b1.jpg", "h2", "processed")
        add_row(db, tmp_path / "b2.jpg", "h2", "failed")
        add_row(db, tmp_path / "c1.jpg", "h3", "processed")
        add_row(db, tmp_path / "c2.jpg", "h3", "skipped")
        add_row(db, tmp_path / "d1.jpg", "h4", "processed")
        add_row(db, tmp_path / "d2.jpg", "h4", "pending")

        groups = db.duplicate_groups()

    assert [(row["hash"], row["count"]) for row in groups] == [("h1", 2)]


def test_cr2_tc76_failed_and_skipped_rows_never_join_a_duplicate_group(tmp_path: Path) -> None:
    with Database(tmp_path / "db.sqlite") as db:
        add_row(db, tmp_path / "h1_processed.jpg", "H1", "processed")
        add_row(db, tmp_path / "h1_matched.jpg", "H1", "matched")
        add_row(db, tmp_path / "h1_failed.jpg", "H1", "failed")
        add_row(db, tmp_path / "h2_one.jpg", "H2", "failed")
        add_row(db, tmp_path / "h2_two.jpg", "H2", "failed")
        add_row(db, tmp_path / "h3_processed.jpg", "H3", "processed")
        add_row(db, tmp_path / "h3_matched.jpg", "H3", "matched")
        add_row(db, tmp_path / "h3_skipped.jpg", "H3", "skipped")
        add_row(db, tmp_path / "h4_later_failed.jpg", "H4", "processed")
        add_row(db, tmp_path / "h4_later_failed.jpg", None, "failed")
        add_row(db, tmp_path / "h4_processed.jpg", "H4", "processed")
        add_row(db, tmp_path / "h5_one.jpg", None, "processed")
        add_row(db, tmp_path / "h5_two.jpg", None, "processed")

        groups = {row["hash"]: row for row in db.duplicate_groups()}

    assert set(groups) == {"H1", "H3"}
    for digest in ("H1", "H3"):
        assert groups[digest]["count"] == 2
        paths = set(groups[digest]["paths"].split("\n"))
        assert len(paths) == 2
        assert {Path(p).name for p in paths} == {
            f"{digest.lower()}_processed.jpg",
            f"{digest.lower()}_matched.jpg",
        }


@pytest.mark.parametrize("case_id", ["TC-77"])
def test_cr2_tc77_a_processed_and_matched_pair_is_still_reported(
    case_id: str, tmp_path: Path
) -> None:
    with Database(tmp_path / "db.sqlite") as db:
        add_row(db, tmp_path / "one.jpg", "h1", "processed")
        add_row(db, tmp_path / "two.jpg", "h1", "matched")

        groups = db.duplicate_groups()

    assert len(groups) == 1
    assert groups[0]["count"] == 2
    assert set(groups[0]["paths"].split("\n")) == {
        str(tmp_path / "one.jpg"),
        str(tmp_path / "two.jpg"),
    }
