"""Media dataclasses."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class FaceMatch:
    """A matched face in media."""

    face_index: int
    bbox: list[float]
    embedding: np.ndarray
    similarity: float
    timestamp: float | None = None
    frame_number: int | None = None
    thumbnail_path: Path | None = None


@dataclass(frozen=True)
class ProcessResult:
    """Result of processing a media file."""

    path: Path
    media_type: str
    status: str
    matches: list[FaceMatch]
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    error: str | None = None
