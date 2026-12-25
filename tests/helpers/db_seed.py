"""Seed a Database through its public API."""

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database
from tests.helpers.media import write_thumbnail

IDENTITY_EMBEDDING = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)


@dataclass
class SeededMedia:
    """What seed_media created."""

    media_id: int
    path: Path
    thumbnails: list[Path] = field(default_factory=list)


def open_db(
    config: AppConfig | Path, *, thumbnails: bool = False, thumbnails_dir: Path | None = None
) -> Database:
    """Open the Database. With thumbnails=True it also owns cleanup of config.thumbnails_dir."""
    if isinstance(config, AppConfig):
        path = config.database_path
        thumbs = config.thumbnails_dir if thumbnails else thumbnails_dir
    else:
        path, thumbs = config, thumbnails_dir
    if thumbs is None:
        return Database(path)
    return Database(path, thumbnails_dir=thumbs)  # type: ignore[call-arg]


def prune(db: Database, roots: list[Path]) -> list[str]:
    """Call the prune method (BR-001) and return the thumbnail paths it reports."""
    removed = db.prune_missing_media(roots)  # type: ignore[attr-defined]
    return [str(item) for item in removed]


def seed_identity(db: Database, name: str = "primary") -> int:
    """Store an identity so matches can reference it."""
    return db.upsert_identity(name, Path("reference"), IDENTITY_EMBEDDING)


def seed_media(
    db: Database,
    path: Path,
    *,
    status: str = "processed",
    media_type: str = "image",
    similarity: float = 0.9,
    faces: int = 1,
    thumbnails_dir: Path | None = None,
    thumbnail_names: list[str] | None = None,
    thumbnail_files: bool = True,
    identity_id: int | None = None,
    sha256: str | None = None,
    size: int = 2048,
    error: str | None = None,
    timestamp: float | None = None,
    create_file: bool = False,
) -> SeededMedia:
    """Create a media row with `faces` matches. Thumbnail files are real JPEGs when asked."""
    if create_file:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff" * size)
    if identity_id is None:
        identity = db.get_identity("primary")
        identity_id = int(identity["id"]) if identity is not None else seed_identity(db)
    media_id = db.upsert_media(
        path=path,
        inode=1,
        device=1,
        size=size,
        modified_time=1000.0,
        media_type=media_type,
        status=status,
        error=error,
        sha256=sha256,
    )
    seeded = SeededMedia(media_id=media_id, path=path)
    matches = []
    for index in range(faces):
        thumb: str | None = None
        if thumbnails_dir is not None:
            names = thumbnail_names or [f"seed_{media_id}_{index}.jpg"]
            thumb_path = thumbnails_dir / names[index]
            if thumbnail_files:
                write_thumbnail(thumb_path)
            seeded.thumbnails.append(thumb_path)
            thumb = str(thumb_path)
        matches.append(
            {
                "identity_id": identity_id,
                "face_index": index,
                "bbox": [0.0, 0.0, 10.0, 10.0],
                "embedding": IDENTITY_EMBEDDING,
                "similarity": similarity,
                "timestamp": timestamp,
                "frame_number": None,
                "thumbnail_path": thumb,
            }
        )
    db.replace_matches(media_id, matches)
    return seeded


def query(config: AppConfig, sql: str, params: tuple[object, ...] = ()) -> list[sqlite3.Row]:
    """Run a read query against the config database."""
    with Database(config.database_path) as db:
        return db.conn.execute(sql, params).fetchall()


def count(config: AppConfig, table: str) -> int:
    """Row count of a table."""
    return int(query(config, f"SELECT COUNT(*) AS c FROM {table}")[0]["c"])


def media_status(config: AppConfig, path: Path) -> str | None:
    """scan_status of the media row, or None if there is no row."""
    rows = query(config, "SELECT scan_status FROM media WHERE path = ?", (str(path),))
    return str(rows[0]["scan_status"]) if rows else None


def match_rows(config: AppConfig, path: Path) -> list[sqlite3.Row]:
    """All match rows of a media path."""
    return query(
        config,
        "SELECT m.* FROM matches m JOIN media ON media.id = m.media_id WHERE media.path = ?",
        (str(path),),
    )


def thumbs_of(config: AppConfig, path: Path) -> set[Path]:
    """Thumbnail files referenced by the matches of a path."""
    return {Path(r["thumbnail_path"]) for r in match_rows(config, path) if r["thumbnail_path"]}


def matched_paths(config: AppConfig) -> set[str]:
    """Distinct media paths that have at least one match."""
    rows = query(
        config, "SELECT DISTINCT media.path AS p FROM matches m JOIN media ON media.id = m.media_id"
    )
    return {str(r["p"]) for r in rows}


OK_STATUSES = {"processed", "matched"}
