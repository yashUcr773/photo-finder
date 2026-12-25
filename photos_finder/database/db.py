"""SQLite repository layer."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from photos_finder.database.schema import SCHEMA

LOGGER = logging.getLogger(__name__)


def _exists(path: Path) -> bool:
    """Return False only when the path is definitely gone.

    A dangling symlink still exists on disk, so it counts as present (os.path.lexists).
    Any other OSError (for example PermissionError) means present, so nothing is pruned.
    Uses os.stat directly because Path.exists() differs between Python versions.
    """
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return os.path.lexists(path)
    except OSError:
        return True
    return True


def embedding_to_blob(embedding: np.ndarray) -> bytes:
    """Serialize a float32 embedding."""
    return np.asarray(embedding, dtype=np.float32).tobytes()


def embedding_from_blob(blob: bytes) -> np.ndarray:
    """Deserialize a float32 embedding."""
    return np.frombuffer(blob, dtype=np.float32)


class Database:
    """Small SQLite repository with explicit write operations."""

    def __init__(self, path: Path, *, thumbnails_dir: Path | None = None) -> None:
        self.path = path
        self.thumbnails_dir = thumbnails_dir
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        """Close the connection."""
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def upsert_identity(self, name: str, reference_path: Path, embedding: np.ndarray) -> int:
        """Create or replace a single identity."""
        self.conn.execute(
            """
            INSERT INTO identities (name, reference_path, embedding)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
              reference_path=excluded.reference_path,
              embedding=excluded.embedding
            """,
            (name, str(reference_path), embedding_to_blob(embedding)),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT id FROM identities WHERE name = ?", (name,)).fetchone()
        return int(row["id"])

    def get_identity(self, name: str = "primary") -> sqlite3.Row | None:
        """Fetch identity by name."""
        return self.conn.execute("SELECT * FROM identities WHERE name = ?", (name,)).fetchone()

    def get_media_by_path(self, path: Path) -> sqlite3.Row | None:
        """Fetch media row by path."""
        return self.conn.execute("SELECT * FROM media WHERE path = ?", (str(path),)).fetchone()

    def needs_processing(self, path: Path, inode: int, size: int, modified_time: float) -> bool:
        """Return True if file is new, changed, failed, or incomplete."""
        row = self.get_media_by_path(path)
        if row is None:
            return True
        unchanged = (
            row["inode"] == inode
            and row["size"] == size
            and abs(float(row["modified_time"] or 0) - modified_time) < 0.0001
        )
        return not unchanged or row["scan_status"] in {"failed", "pending"}

    def upsert_media(
        self,
        *,
        path: Path,
        inode: int | None,
        device: int | None,
        size: int | None,
        modified_time: float | None,
        media_type: str,
        status: str,
        error: str | None = None,
        duration: float | None = None,
        width: int | None = None,
        height: int | None = None,
        sha256: str | None = None,
        phash: str | None = None,
        ahash: str | None = None,
        dhash: str | None = None,
    ) -> int:
        """Insert or update media metadata."""
        self.conn.execute(
            """
            INSERT INTO media (
              path, inode, device, size, modified_time, hash, phash, ahash, dhash,
              media_type, duration, width, height, scan_status, error, scanned_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(path) DO UPDATE SET
              inode=excluded.inode,
              device=excluded.device,
              size=excluded.size,
              modified_time=excluded.modified_time,
              hash=COALESCE(excluded.hash, media.hash),
              phash=COALESCE(excluded.phash, media.phash),
              ahash=COALESCE(excluded.ahash, media.ahash),
              dhash=COALESCE(excluded.dhash, media.dhash),
              media_type=excluded.media_type,
              duration=excluded.duration,
              width=excluded.width,
              height=excluded.height,
              scan_status=excluded.scan_status,
              error=excluded.error,
              scanned_at=CURRENT_TIMESTAMP
            """,
            (
                str(path),
                inode,
                device,
                size,
                modified_time,
                sha256,
                phash,
                ahash,
                dhash,
                media_type,
                duration,
                width,
                height,
                status,
                error,
            ),
        )
        self.conn.commit()
        row = self.get_media_by_path(path)
        if row is None:
            raise RuntimeError(f"Media row for {path} missing after upsert")
        return int(row["id"])

    def replace_matches(self, media_id: int, matches: list[dict[str, Any]]) -> None:
        """Replace matches for a media row and drop thumbnails no longer referenced."""
        old_thumbnails = [
            row["thumbnail_path"]
            for row in self.conn.execute(
                "SELECT thumbnail_path FROM matches WHERE media_id = ?", (media_id,)
            ).fetchall()
        ]
        self.conn.execute("DELETE FROM matches WHERE media_id = ?", (media_id,))
        self.conn.executemany(
            """
            INSERT INTO matches (
              media_id, identity_id, face_index, bbox, embedding, similarity,
              timestamp, frame_number, thumbnail_path
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    media_id,
                    item["identity_id"],
                    item["face_index"],
                    json.dumps(item["bbox"]),
                    embedding_to_blob(item["embedding"]),
                    item["similarity"],
                    item.get("timestamp"),
                    item.get("frame_number"),
                    item.get("thumbnail_path"),
                )
                for item in matches
            ],
        )
        self.conn.commit()
        self._delete_unreferenced_thumbnails(old_thumbnails)

    def prune_missing(self, roots: Iterable[Path]) -> tuple[int, list[str]]:
        """Delete media rows under roots whose files are gone.

        Returns the number of deleted rows and the thumbnail paths their matches used.
        Matches go with the row (foreign key cascade); unreferenced thumbnails are deleted.
        """
        root_list = list(roots)
        if not root_list:
            return 0, []
        doomed: list[int] = []
        for row in self.conn.execute("SELECT id, path FROM media").fetchall():
            path = Path(row["path"])
            if any(path.is_relative_to(root) for root in root_list) and not _exists(path):
                doomed.append(int(row["id"]))
        thumbnails: list[str] = []
        for media_id in doomed:
            thumbnails.extend(
                row["thumbnail_path"]
                for row in self.conn.execute(
                    "SELECT thumbnail_path FROM matches"
                    " WHERE media_id = ? AND thumbnail_path IS NOT NULL",
                    (media_id,),
                ).fetchall()
            )
            self.conn.execute("DELETE FROM media WHERE id = ?", (media_id,))
        self.conn.commit()
        self._delete_unreferenced_thumbnails(thumbnails)
        return len(doomed), thumbnails

    def prune_missing_media(self, roots: Iterable[Path]) -> list[str]:
        """Delete rows for vanished files under roots; return their thumbnail paths."""
        return self.prune_missing(roots)[1]

    def _delete_unreferenced_thumbnails(self, candidates: Iterable[str | None]) -> None:
        """Delete candidate thumbnail files no match references, only inside thumbnails_dir."""
        if self.thumbnails_dir is None:
            return
        base = self.thumbnails_dir.resolve()
        wanted = {item for item in candidates if item}
        if not wanted:
            return
        # Compare by resolved location: the same file can be stored under different spellings
        # (relative vs absolute output_dir, symlinked prefixes). Thumbnail names are unique, so
        # only rows ending in the candidate's file name can be the same file; resolve just those.
        for candidate in wanted:
            try:
                target = Path(candidate).resolve()
                if not (target.is_relative_to(base) and target.is_file()):
                    continue
                if self._thumbnail_referenced(candidate, target):
                    continue
                target.unlink()
            except OSError:
                LOGGER.warning("Could not delete thumbnail %s", candidate)

    def _thumbnail_referenced(self, candidate: str, target: Path) -> bool:
        """Return True if any match references target, under any path spelling."""
        name = os.path.basename(candidate)
        escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self.conn.execute(
            "SELECT DISTINCT thumbnail_path FROM matches"
            " WHERE thumbnail_path = ? OR thumbnail_path LIKE ? ESCAPE '\\'",
            (candidate, "%" + escaped),
        ).fetchall()
        for row in rows:
            stored = row["thumbnail_path"]
            if stored == candidate:
                return True
            try:
                if Path(stored).resolve() == target:
                    return True
            except OSError:
                continue
        return False

    def add_error(self, path: Path, stage: str, message: str) -> None:
        """Record an error."""
        self.conn.execute(
            "INSERT INTO errors (path, stage, message) VALUES (?, ?, ?)",
            (str(path), stage, message[:4000]),
        )
        self.conn.commit()

    def checkpoint(self, worker_id: str, directory: Path | None, filename: str | None) -> None:
        """Write a checkpoint row."""
        self.conn.execute(
            "INSERT INTO checkpoints (worker_id, directory, filename) VALUES (?, ?, ?)",
            (worker_id, str(directory) if directory else None, filename),
        )
        self.conn.commit()

    def stats(self) -> dict[str, Any]:
        """Return aggregate database statistics."""
        media_total = self.conn.execute("SELECT COUNT(*) AS c FROM media").fetchone()["c"]
        matches_total = self.conn.execute("SELECT COUNT(*) AS c FROM matches").fetchone()["c"]
        errors_total = self.conn.execute("SELECT COUNT(*) AS c FROM errors").fetchone()["c"]
        by_status = self.conn.execute(
            "SELECT scan_status, COUNT(*) AS c FROM media GROUP BY scan_status"
        ).fetchall()
        by_type = self.conn.execute(
            "SELECT media_type, COUNT(*) AS c FROM media GROUP BY media_type"
        ).fetchall()
        return {
            "media_total": media_total,
            "matches_total": matches_total,
            "errors_total": errors_total,
            "by_status": {row["scan_status"]: row["c"] for row in by_status},
            "by_type": {row["media_type"]: row["c"] for row in by_type},
        }

    def search_matches(
        self,
        *,
        min_similarity: float | None = None,
        media_type: str | None = None,
        path_contains: str | None = None,
        limit: int = 200,
    ) -> list[sqlite3.Row]:
        """Search match rows."""
        clauses = ["media.scan_status IN ('processed', 'matched')"]
        params: list[Any] = []
        if min_similarity is not None:
            clauses.append("m.similarity >= ?")
            params.append(min_similarity)
        if media_type:
            clauses.append("media.media_type = ?")
            params.append(media_type)
        if path_contains:
            clauses.append("media.path LIKE ?")
            params.append(f"%{path_contains}%")
        params.append(limit)
        return self.conn.execute(
            f"""
            SELECT m.*, media.path, media.media_type, media.modified_time, media.size,
                media.duration
            FROM matches m
            JOIN media ON media.id = m.media_id
            WHERE {' AND '.join(clauses)}
            ORDER BY m.similarity DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

    def duplicate_groups(self) -> list[sqlite3.Row]:
        """Return duplicate groups by SHA256 hash."""
        return self.conn.execute(
            """
            SELECT hash, COUNT(*) AS count, GROUP_CONCAT(path, char(10)) AS paths
            FROM media
            WHERE hash IS NOT NULL
            GROUP BY hash
            HAVING COUNT(*) > 1
            ORDER BY count DESC
            """
        ).fetchall()

    def verify_integrity(self) -> tuple[bool, str]:
        """Run SQLite integrity check."""
        row = self.conn.execute("PRAGMA integrity_check").fetchone()
        message = str(row[0])
        return message == "ok", message
