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
