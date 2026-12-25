import numpy as np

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
