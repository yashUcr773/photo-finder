import os
from pathlib import Path
from typing import Any

import pytest

from photos_finder.database.db import Database
from tests.helpers.db_seed import SeededMedia, open_db, prune, seed_identity, seed_media


def patch_stat(monkeypatch: pytest.MonkeyPatch, target: Path, error: OSError) -> None:
    """Make os.stat raise `error` for `target` only; every other path behaves normally."""
    real_stat = os.stat

    def fake_stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        if os.fspath(path) == str(target):
            raise error
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", fake_stat)


def seeded(tmp_path: Path) -> tuple[Database, Path, SeededMedia]:
    root = tmp_path / "photos"
    thumbs = tmp_path / "thumbs"
    db = open_db(tmp_path / "db.sqlite", thumbnails_dir=thumbs)
    seed_identity(db)
    item = seed_media(db, root / "x.jpg", thumbnails_dir=thumbs, create_file=True)
    return db, root, item


def rows(db: Database) -> tuple[int, int]:
    media = db.conn.execute("SELECT COUNT(*) AS c FROM media").fetchone()["c"]
    matches = db.conn.execute("SELECT COUNT(*) AS c FROM matches").fetchone()["c"]
    return int(media), int(matches)


def test_permission_error_from_os_stat_keeps_row_matches_and_thumbnails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db, root, item = seeded(tmp_path)
    with db:
        patch_stat(monkeypatch, item.path, PermissionError(13, "Permission denied"))
        removed = prune(db, [root])
        assert rows(db) == (1, 1)

    assert removed == []
    assert item.thumbnails
    assert all(thumb.is_file() for thumb in item.thumbnails)


@pytest.mark.parametrize("error", [FileNotFoundError(2, "gone"), NotADirectoryError(20, "no dir")])
def test_vanished_error_from_os_stat_prunes_row_matches_and_thumbnails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError
) -> None:
    db, root, item = seeded(tmp_path)
    item.path.unlink()  # gone from disk, not just from os.stat
    with db:
        patch_stat(monkeypatch, item.path, error)
        removed = prune(db, [root])
        assert rows(db) == (0, 0)

    assert removed == [str(thumb) for thumb in item.thumbnails]
    assert not any(thumb.exists() for thumb in item.thumbnails)


def test_dangling_symlink_counts_as_gone_and_is_pruned(tmp_path: Path) -> None:
    db, root, item = seeded(tmp_path)
    item.path.unlink()
    os.symlink(root / "missing-target.jpg", item.path)
    with db:
        removed = prune(db, [root])
        assert rows(db) == (0, 0)

    assert removed == [str(thumb) for thumb in item.thumbnails]
    assert not any(thumb.exists() for thumb in item.thumbnails)
