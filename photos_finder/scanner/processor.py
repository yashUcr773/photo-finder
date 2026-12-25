"""Media processors."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import cv2
import numpy as np

from photos_finder.config.settings import AppConfig
from photos_finder.models.media import FaceMatch, ProcessResult
from photos_finder.vision.face_engine import (
    FaceEngine,
    FaceEngineLike,
    create_thumbnail,
    load_image_bgr,
)

LOGGER = logging.getLogger(__name__)


class MediaProcessor:
    """Process images and videos against one identity embedding."""

    def __init__(
        self,
        config: AppConfig,
        engine: FaceEngineLike,
        identity_id: int,
        identity_embedding: np.ndarray,
    ) -> None:
        self.config = config
        self.engine = engine
        self.identity_id = identity_id
        self.identity_embedding = FaceEngine.normalize(identity_embedding)

    def process(self, path: Path) -> ProcessResult:
        """Process a media path."""
        suffix = path.suffix.lower()
        if suffix in self.config.video_extensions:
            return self._process_video(path)
        return self._process_image(path)

    def _match_faces(
        self,
        image_bgr: np.ndarray,
        *,
        timestamp: float | None = None,
        frame_number: int | None = None,
        thumbnail_key: str,
    ) -> list[FaceMatch]:
        faces = self.engine.detect(image_bgr)
        matches: list[FaceMatch] = []
        for index, face in enumerate(faces):
            embedding = FaceEngine.normalize(face.embedding)
            similarity = FaceEngine.cosine_similarity(embedding, self.identity_embedding)
            if similarity >= self.config.similarity_threshold:
                bbox = [float(v) for v in face.bbox.tolist()]
                thumb = self.config.thumbnails_dir / f"{thumbnail_key}_{index}.jpg"
                create_thumbnail(image_bgr, thumb, self.config.thumbnail_size)
                matches.append(
                    FaceMatch(
                        face_index=index,
                        bbox=bbox,
                        embedding=embedding,
                        similarity=similarity,
                        timestamp=timestamp,
                        frame_number=frame_number,
                        thumbnail_path=thumb,
                    )
                )
        return matches

    def _process_image(self, path: Path) -> ProcessResult:
        try:
            image = load_image_bgr(path)
            height, width = image.shape[:2]
            key = safe_thumbnail_key(path)
            matches = self._match_faces(image, thumbnail_key=key)
            return ProcessResult(
                path=path,
                media_type="image",
                status="matched" if matches else "processed",
                matches=matches,
                width=width,
                height=height,
            )
        except Exception as exc:
            LOGGER.exception("Failed to process image %s", path)
            return ProcessResult(
                path=path, media_type="image", status="failed", matches=[], error=str(exc)
            )

    def _process_video(self, path: Path) -> ProcessResult:
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            return ProcessResult(
                path=path, media_type="video", status="failed", matches=[], error="cannot open"
            )

        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 0
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            duration = float(frame_count / fps) if fps > 0 else 0.0
            interval = self.config.video_sampling.interval_for_duration(duration)
            step = max(int(round(interval * fps)), 1) if fps > 0 else 30
            matches: list[FaceMatch] = []
            frame_number = 0
            key = safe_thumbnail_key(path)

            while frame_number < max(frame_count, 1):
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
                ok, frame = cap.read()
                if not ok:
                    break
                timestamp = float(frame_number / fps) if fps > 0 else None
                matches.extend(
                    self._match_faces(
                        frame,
                        timestamp=timestamp,
                        frame_number=frame_number,
                        thumbnail_key=f"{key}_{frame_number}",
                    )
                )
                frame_number += step

            return ProcessResult(
                path=path,
                media_type="video",
                status="matched" if matches else "processed",
                matches=matches,
                duration=duration,
                width=width,
                height=height,
            )
        except Exception as exc:
            LOGGER.exception("Failed to process video %s", path)
            return ProcessResult(
                path=path, media_type="video", status="failed", matches=[], error=str(exc)
            )
        finally:
            cap.release()


def safe_thumbnail_key(path: Path) -> str:
    """Create a filesystem-safe thumbnail key."""
    return hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()
