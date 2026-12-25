"""Scan orchestration."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database, embedding_from_blob
from photos_finder.scanner.classifier import is_too_small_for_media
from photos_finder.scanner.processor import MediaProcessor
from photos_finder.utils.files import iter_media_files, sha256_file, stat_path
from photos_finder.vision.face_engine import FaceEngine
from photos_finder.vision.hashing import perceptual_hashes

LOGGER = logging.getLogger(__name__)


def prepare_identity(config: AppConfig, db: Database, name: str = "primary") -> int:
    """Validate reference images, store copies, and save averaged embedding."""
    engine = FaceEngine(det_size=config.face_detection.det_size)
    embedding = engine.build_identity_embedding(
        config.reference_path,
        config.reference_store_path,
        reference_det_sizes=config.face_detection.reference_det_sizes,
        enhance_reference_images=config.face_detection.enhance_reference_images,
        reference_tile_size=config.face_detection.reference_tile_size,
        reference_tile_overlap=config.face_detection.reference_tile_overlap,
    )
    return db.upsert_identity(name, config.reference_store_path, embedding)


def run_scan(
    config: AppConfig, *, full_scan: bool = False, identity_name: str = "primary"
) -> dict[str, int]:
    """Run a streaming scan."""
    config.ensure_output_dirs()
    counters = {
        "seen": 0,
        "processed": 0,
        "skipped": 0,
        "skipped_too_small": 0,
        "matched": 0,
        "failed": 0,
    }

    with Database(config.database_path) as db:
        identity = db.get_identity(identity_name)
        if identity is None:
            identity_id = prepare_identity(config, db, identity_name)
            identity = db.get_identity(identity_name)
        else:
            identity_id = int(identity["id"])

        if identity is None:
            raise RuntimeError("Identity could not be loaded")

        engine = FaceEngine(det_size=config.face_detection.det_size)
        processor = MediaProcessor(
            config, engine, identity_id, embedding_from_blob(identity["embedding"])
        )
        last_checkpoint = time.monotonic()

        for path in iter_media_files(
            config.scan_paths,
            config.all_extensions,
            internal_ignore_paths(config),
            follow_symlinks=config.follow_symlinks,
            skip_network_mounts=config.skip_network_mounts,
        ):
            counters["seen"] += 1
            try:
                meta = stat_path(path, follow_symlinks=True)
            except OSError as exc:
                db.upsert_media(
                    path=path,
                    inode=None,
                    device=None,
                    size=None,
                    modified_time=None,
                    media_type="unknown",
                    status="failed",
                    error=str(exc),
                )
                db.add_error(path, "stat", str(exc))
                counters["failed"] += 1
                continue

            if is_too_small_for_media(meta.size):
                media_type = "video" if path.suffix.lower() in config.video_extensions else "image"
                db.upsert_media(
                    path=path,
                    inode=meta.inode,
                    device=meta.device,
                    size=meta.size,
                    modified_time=meta.modified_time,
                    media_type=media_type,
                    status="skipped",
                    error="too small to be a valid media file",
                )
                counters["skipped"] += 1
                counters["skipped_too_small"] += 1
                continue

            if not full_scan and not db.needs_processing(
                path, meta.inode, meta.size, meta.modified_time
            ):
                counters["skipped"] += 1
                continue

            result = processor.process(path)
            sha256 = sha256_file(path) if result.matches else None
            phashes = (
                perceptual_hashes(path)
                if result.matches and result.media_type == "image"
                else {"phash": None, "ahash": None, "dhash": None}
            )
            media_id = db.upsert_media(
                path=path,
                inode=meta.inode,
                device=meta.device,
                size=meta.size,
                modified_time=meta.modified_time,
                media_type=result.media_type,
                status=result.status,
                error=result.error,
                duration=result.duration,
                width=result.width,
                height=result.height,
                sha256=sha256,
                phash=phashes["phash"],
                ahash=phashes["ahash"],
                dhash=phashes["dhash"],
            )
            db.replace_matches(
                media_id,
                [
                    {
                        "identity_id": identity_id,
                        "face_index": match.face_index,
                        "bbox": match.bbox,
                        "embedding": match.embedding,
                        "similarity": match.similarity,
                        "timestamp": match.timestamp,
                        "frame_number": match.frame_number,
                        "thumbnail_path": (
                            str(match.thumbnail_path) if match.thumbnail_path else None
                        ),
                    }
                    for match in result.matches
                ],
            )
            counters["processed"] += 1
            if result.matches:
                counters["matched"] += 1
            if result.status == "failed":
                db.add_error(path, "process", result.error or "unknown error")
                counters["failed"] += 1

            if (
                counters["processed"] % config.checkpoint.every_files == 0
                or time.monotonic() - last_checkpoint >= config.checkpoint.every_seconds
            ):
                db.checkpoint("main", path.parent, path.name)
                last_checkpoint = time.monotonic()

    return counters


def internal_ignore_paths(config: AppConfig) -> list[Path]:
    """Return user ignore paths plus app-owned paths that should never be scanned."""
    return [
        *config.ignore_paths,
        config.output_dir,
        config.reference_path,
        config.reference_store_path,
    ]
