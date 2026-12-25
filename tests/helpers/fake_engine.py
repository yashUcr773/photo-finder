"""A deterministic stand-in for FaceEngine. It decodes faces from solid colour patches."""

import hashlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from photos_finder.vision.face_engine import FaceEngine, load_image_bgr
from tests.helpers.media import PALETTE, PATCH

# Unit embeddings. Cosine with "me" is 1.0, 0.5 (inside the 0.45 threshold),
# 0.4 (outside it) and 0.0 for the two other faces.
EMBEDDINGS: dict[str, np.ndarray] = {
    "me": np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32),
    "me_inside": np.array([0.5, np.sqrt(0.75), 0.0, 0.0], dtype=np.float32),
    "me_outside": np.array([0.4, np.sqrt(0.84), 0.0, 0.0], dtype=np.float32),
    "other": np.array([0.0, 0.0, 1.0, 0.0], dtype=np.float32),
    "other2": np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float32),
}
COLOUR_TOLERANCE = 45.0


def image_key(image_bgr: np.ndarray) -> str:
    """Fingerprint of the decoded pixels, used to tell which file the engine saw."""
    return hashlib.sha1(np.ascontiguousarray(image_bgr).tobytes()).hexdigest()


def file_key(path: Path) -> str:
    """The key the engine records when it is asked to detect faces in this file."""
    return image_key(load_image_bgr(path))


class _FakeApp:
    """Stands in for insightface FaceAnalysis inside the fake engine."""

    def __init__(self) -> None:
        self.prepare_calls: list[tuple[int, tuple[int, int]]] = []

    def prepare(self, ctx_id: int = -1, det_size: tuple[int, int] = (640, 640)) -> None:
        self.prepare_calls.append((ctx_id, det_size))


class FakeFaceEngine(FaceEngine):
    """Subclass that only replaces __init__ and detect, so BR-003 filtering still runs."""

    def __init__(self, det_size: int = 640) -> None:
        self.model_name = "fake"
        self.det_size = det_size
        self.app = _FakeApp()
        self.detect_calls = 0
        self.seen_keys: list[str] = []
        self.build_calls = 0

    def detect(self, image_bgr: np.ndarray) -> list[Any]:
        """Return one face per recognisable colour patch, left to right."""
        self.detect_calls += 1
        self.seen_keys.append(image_key(image_bgr))
        height, width = image_bgr.shape[:2]
        rgb = image_bgr[:, :, ::-1].astype(np.float32)
        faces = []
        for index in range(max(width // PATCH, 1)):
            patch = rgb[:, index * PATCH : (index + 1) * PATCH]
            mean = patch.reshape(-1, 3).mean(axis=0)
            if np.linalg.norm(mean - np.array(PALETTE["boom"])) <= COLOUR_TOLERANCE:
                raise RuntimeError("boom: injected detector failure")
            name = nearest_face(mean)
            if name is None:
                continue
            x0 = index * PATCH
            faces.append(
                SimpleNamespace(
                    embedding=EMBEDDINGS[name].copy(),
                    bbox=np.array([x0, 0, x0 + PATCH, height], dtype=np.float32),
                )
            )
        return faces

    def build_identity_embedding(self, *args: Any, **kwargs: Any) -> np.ndarray:
        """Count calls, then use the real implementation."""
        self.build_calls += 1
        return super().build_identity_embedding(*args, **kwargs)


def nearest_face(mean_rgb: np.ndarray) -> str | None:
    """Return the face colour name closest to the mean colour, or None."""
    best: str | None = None
    best_distance = COLOUR_TOLERANCE
    for name in EMBEDDINGS:
        distance = float(np.linalg.norm(mean_rgb - np.array(PALETTE[name])))
        if distance <= best_distance:
            best, best_distance = name, distance
    return best
