"""Seed a Database through its public API."""

import sqlite3
from collections.abc import Iterable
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
    thumbnail_names: list[str | None] | None = None,
    thumbnail_files: bool = True,
    identity_id: int | None = None,
    sha256: str | None = None,
    size: int = 2048,
    error: str | None = None,
    timestamp: float | None = None,
    create_file: bool = False,
    phash: str | None = None,
    dhash: str | None = None,
    ahash: str | None = None,
    similarities: list[float] | None = None,
    timestamps: list[float | None] | None = None,
    modified_time: float = 1000.0,
) -> SeededMedia:
    """Create a media row with `faces` matches. Thumbnail files are real JPEGs when asked.

    `similarities` and `timestamps` give one value per face (index = face_index) and override
    `similarity` and `timestamp`. A None entry in `thumbnail_names` leaves that match without
    a thumbnail.
    """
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
        modified_time=modified_time,
        media_type=media_type,
        status=status,
        error=error,
        sha256=sha256,
        phash=phash,
        dhash=dhash,
        ahash=ahash,
    )
    seeded = SeededMedia(media_id=media_id, path=path)
    matches = []
    for index in range(faces):
        thumb: str | None = None
        if thumbnails_dir is not None:
            names = thumbnail_names or [f"seed_{media_id}_{index}.jpg"]
            if names[index] is not None:
                thumb_path = thumbnails_dir / str(names[index])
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
                "similarity": similarity if similarities is None else similarities[index],
                "timestamp": timestamp if timestamps is None else timestamps[index],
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


def bookmark_paths(config: AppConfig) -> list[str]:
    """Paths stored in the bookmarks table, sorted. An absent table reads as no bookmarks."""
    try:
        rows = query(config, "SELECT path FROM bookmarks ORDER BY path")
    except sqlite3.OperationalError:
        return []
    return [str(row["path"]) for row in rows]


def media_id_of(config: AppConfig, path: Path | str) -> int:
    """media.id of a stored path."""
    return int(query(config, "SELECT id FROM media WHERE path = ?", (str(path),))[0]["id"])


def flip_bits(hex_hash: str, count: int, start: int = 0) -> str:
    """Flip `count` bits of a hex hash, beginning at bit `start` (bit 0 is the lowest bit).

    The result has the same width, so the Hamming distance to the input is exactly `count`.
    """
    width = len(hex_hash) * 4
    assert start >= 0 and start + count <= width
    mask = ((1 << count) - 1) << start
    return format(int(hex_hash, 16) ^ mask, f"0{len(hex_hash)}x")


@dataclass
class BulkRow:
    """One media file for bulk_seed_media."""

    path: str
    media_type: str = "image"
    sha256: str | None = None
    phash: str | None = None
    dhash: str | None = None
    similarities: tuple[float, ...] = (0.9,)
    timestamps: tuple[float | None, ...] = (None,)
    status: str = "processed"
    modified_time: float = 1000.0


def bulk_seed_media(config: AppConfig, rows: Iterable[BulkRow]) -> None:
    """Insert many media rows and their matches in a single transaction."""
    with open_db(config) as db:
        identity_id = seed_identity(db)
        next_id = int(db.conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM media").fetchone()[0])
        media_params: list[tuple[object, ...]] = []
        match_params: list[tuple[object, ...]] = []
        for offset, row in enumerate(rows):
            media_id = next_id + offset
            media_params.append(
                (
                    media_id,
                    row.path,
                    1,
                    1,
                    2048,
                    row.modified_time,
                    row.sha256,
                    row.phash,
                    row.dhash,
                    row.media_type,
                    row.status,
                )
            )
            for index, similarity in enumerate(row.similarities):
                match_params.append(
                    (
                        media_id,
                        identity_id,
                        index,
                        "[0.0, 0.0, 10.0, 10.0]",
                        IDENTITY_EMBEDDING.tobytes(),
                        similarity,
                        row.timestamps[index] if index < len(row.timestamps) else None,
                    )
                )
        db.conn.executemany(
            "INSERT INTO media (id, path, inode, device, size, modified_time, hash, phash, dhash,"
            " media_type, scan_status, scanned_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
            " CURRENT_TIMESTAMP)",
            media_params,
        )
        db.conn.executemany(
            "INSERT INTO matches (media_id, identity_id, face_index, bbox, embedding, similarity,"
            " timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
            match_params,
        )
        db.conn.commit()
