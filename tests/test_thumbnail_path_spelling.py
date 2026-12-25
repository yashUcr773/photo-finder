from pathlib import Path

import pytest

from photos_finder.database.db import Database
from tests.helpers.db_seed import IDENTITY_EMBEDDING, seed_media
from tests.helpers.media import write_thumbnail


def test_replace_matches_keeps_thumbnail_stored_under_other_path_spelling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    rel_dir = Path("outputs/thumbnails")
    abs_dir = (tmp_path / rel_dir).resolve()
    abs_dir.mkdir(parents=True)
    media = tmp_path / "a.jpg"
    db_path = tmp_path / "db.sqlite"

    with Database(db_path, thumbnails_dir=rel_dir) as db:
        item = seed_media(
            db, media, create_file=True, thumbnails_dir=rel_dir, thumbnail_names=["k_0.jpg"]
        )

    with Database(db_path, thumbnails_dir=abs_dir) as db:
        identity_id = int(db.get_identity("primary")["id"])  # type: ignore[index]
        new_thumb = abs_dir / "k_0.jpg"
        write_thumbnail(new_thumb)
        db.replace_matches(
            item.media_id,
            [
                {
                    "identity_id": identity_id,
                    "face_index": 0,
                    "bbox": [0.0, 0.0, 10.0, 10.0],
                    "embedding": IDENTITY_EMBEDDING,
                    "similarity": 0.9,
                    "timestamp": None,
                    "frame_number": None,
                    "thumbnail_path": str(new_thumb),
                }
            ],
        )

    assert new_thumb.is_file()


def test_exact_thumbnail_match_uses_index_and_resolves_no_other_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    thumbs = tmp_path / "thumbs"
    with Database(tmp_path / "db.sqlite", thumbnails_dir=thumbs) as db:
        items = [
            seed_media(db, tmp_path / f"m{i}.jpg", create_file=True, thumbnails_dir=thumbs)
            for i in range(50)
        ]
        plan = db.conn.execute(
            "EXPLAIN QUERY PLAN SELECT 1 FROM matches WHERE thumbnail_path = ? LIMIT 1", ("x",)
        ).fetchall()
        assert any("idx_matches_thumbnail" in str(row[3]) for row in plan)

        identity_id = int(db.get_identity("primary")["id"])  # type: ignore[index]
        kept = items[0].thumbnails[0]
        match = {
            "identity_id": identity_id,
            "face_index": 0,
            "bbox": [0.0, 0.0, 10.0, 10.0],
            "embedding": IDENTITY_EMBEDDING,
            "similarity": 0.9,
            "timestamp": None,
            "frame_number": None,
            "thumbnail_path": str(kept),
        }
        resolved: list[Path] = []
        real_resolve = Path.resolve

        def counting_resolve(self: Path, *args: object, **kwargs: object) -> Path:
            resolved.append(self)
            return real_resolve(self, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(Path, "resolve", counting_resolve)
        db.replace_matches(items[0].media_id, [match])

    assert kept.is_file()
    # Only the candidate itself (and the thumbnails dir) are resolved, never the other rows.
    assert len(resolved) <= 2
