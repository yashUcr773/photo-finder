"""InsightFace wrapper."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import cv2
import numpy as np
from PIL import Image, ImageOps

from photos_finder.constants import IMAGE_EXTENSIONS, RAW_EXTENSIONS

try:
    from pillow_heif import register_heif_opener
except Exception:  # pragma: no cover - optional dependency import guard
    register_heif_opener = None

try:
    import rawpy
except Exception:  # pragma: no cover - optional dependency import guard
    rawpy = None  # type: ignore[assignment]

try:
    from insightface.app import FaceAnalysis
except Exception:  # pragma: no cover - optional dependency import guard
    FaceAnalysis = None

LOGGER = logging.getLogger(__name__)


@runtime_checkable
class FaceEngineLike(Protocol):
    """The part of a face engine the scanner uses; lets tests inject a fake."""

    def detect(self, image_bgr: np.ndarray) -> list[Any]:
        """Detect faces in a BGR image."""
        ...

    def build_identity_embedding(
        self,
        reference_dir: Path,
        store_dir: Path,
        *,
        reference_det_sizes: list[int],
        enhance_reference_images: bool,
        reference_tile_size: int,
        reference_tile_overlap: float,
        reference_extensions: set[str] | None = None,
    ) -> np.ndarray:
        """Validate references and average one face embedding per image."""
        ...


class FaceEngine:
    """Face detection and recognition using InsightFace."""

    def __init__(self, model_name: str = "buffalo_l", det_size: int = 640) -> None:
        if FaceAnalysis is None:
            raise RuntimeError("insightface is not installed. Install project dependencies first.")
        self.model_name = model_name
        self.det_size = det_size
        providers = self._providers()
        LOGGER.info("Initializing InsightFace model=%s providers=%s", model_name, providers)
        self.app = FaceAnalysis(name=model_name, providers=providers)
        ctx_id = 0 if any("CUDA" in provider for provider in providers) else -1
        self.app.prepare(ctx_id=ctx_id, det_size=(det_size, det_size))

    @staticmethod
    def _providers() -> list[str]:
        """Return preferred ONNX Runtime providers for macOS."""
        providers = ["CPUExecutionProvider"]
        try:
            import onnxruntime as ort

            available = ort.get_available_providers()
            ordered = [
                "CoreMLExecutionProvider",
                "CUDAExecutionProvider",
                "CPUExecutionProvider",
            ]
            providers = [provider for provider in ordered if provider in available]
            if not providers:
                providers = ["CPUExecutionProvider"]
        except Exception:
            providers = ["CPUExecutionProvider"]
        return providers

    @staticmethod
    def normalize(embedding: np.ndarray) -> np.ndarray:
        """Return a unit-normalized embedding."""
        emb = np.asarray(embedding, dtype=np.float32)
        norm = np.linalg.norm(emb)
        if norm == 0:
            return emb
        return emb / norm

    @staticmethod
    def cosine_similarity(left: np.ndarray, right: np.ndarray) -> float:
        """Return cosine similarity for normalized embeddings."""
        return float(np.dot(left, right))

    def detect(self, image_bgr: np.ndarray) -> list[Any]:
        """Detect faces in a BGR image."""
        return list(self.app.get(image_bgr))

    def prepare_detector(self, det_size: int) -> None:
        """Update detector input size."""
        if det_size == self.det_size:
            return
        LOGGER.info("Updating InsightFace det_size to (%s, %s)", det_size, det_size)
        self.det_size = det_size
        self.app.prepare(ctx_id=-1, det_size=(det_size, det_size))

    def detect_reference_faces(
        self,
        image_bgr: np.ndarray,
        *,
        det_sizes: list[int],
        enhance: bool,
        tile_size: int,
        tile_overlap: float,
    ) -> list[Any]:
        """Detect reference faces using progressively stronger passes."""
        candidates = [("original", image_bgr)]
        if enhance:
            candidates.extend(reference_image_variants(image_bgr))

        best_faces: list[Any] = []
        for det_size in det_sizes:
            self.prepare_detector(det_size)
            for variant_name, candidate in candidates:
                faces = self.detect(candidate)
                LOGGER.debug(
                    "Reference detection pass det_size=%s variant=%s faces=%s",
                    det_size,
                    variant_name,
                    len(faces),
                )
                if len(faces) == 1:
                    return faces
                if len(faces) > len(best_faces):
                    best_faces = faces

        for tile_name, tile in reference_image_tiles(
            image_bgr,
            tile_size=tile_size,
            overlap=tile_overlap,
        ):
            tile_candidates = [(tile_name, tile)]
            if enhance:
                tile_candidates.extend(
                    (f"{tile_name}_{variant_name}", variant)
                    for variant_name, variant in reference_image_variants(tile)
                )
            for det_size in det_sizes:
                self.prepare_detector(det_size)
                for variant_name, candidate in tile_candidates:
                    faces = self.detect(candidate)
                    LOGGER.debug(
                        "Reference tiled detection pass det_size=%s variant=%s faces=%s",
                        det_size,
                        variant_name,
                        len(faces),
                    )
                    if len(faces) == 1:
                        LOGGER.info(
                            "Reference face detected with tiled pass det_size=%s variant=%s",
                            det_size,
                            variant_name,
                        )
                        return faces
                    if len(faces) > len(best_faces):
                        best_faces = faces
        return best_faces

    def build_identity_embedding(
        self,
        reference_dir: Path,
        store_dir: Path,
        *,
        reference_det_sizes: list[int],
        enhance_reference_images: bool,
        reference_tile_size: int,
        reference_tile_overlap: float,
        reference_extensions: set[str] | None = None,
    ) -> np.ndarray:
        """Validate references and average one face embedding per image."""
        extensions = reference_extensions or (IMAGE_EXTENSIONS | RAW_EXTENSIONS)
        image_paths = (
            sorted(
                p
                for p in reference_dir.iterdir()
                if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in extensions
            )
            if reference_dir.is_dir()
            else []
        )
        if not image_paths:
            raise ValueError(f"No reference images found in {reference_dir}")
        store_dir.mkdir(parents=True, exist_ok=True)
        embeddings: list[np.ndarray] = []

        for path in image_paths:
            image = load_image_bgr(path)
            faces = self.detect_reference_faces(
                image,
                det_sizes=reference_det_sizes,
                enhance=enhance_reference_images,
                tile_size=reference_tile_size,
                tile_overlap=reference_tile_overlap,
            )
            if len(faces) != 1:
                raise ValueError(
                    f"Reference image {path} must contain exactly one detectable face; "
                    f"found {len(faces)} after det_size passes {reference_det_sizes}. "
                    "The app also tried enhanced and tiled reference detection. "
                    "Use a brighter/larger crop of the same photo, remove this reference, "
                    "or raise face_detection.reference_det_sizes/reference_tile_size "
                    "in config.yaml."
                )
            embeddings.append(self.normalize(faces[0].embedding))
            target = store_dir / path.name
            if path.resolve() != target.resolve():
                shutil.copy2(path, target)

        mean = np.mean(np.vstack(embeddings), axis=0)
        return self.normalize(mean)


def load_image_bgr(path: Path) -> np.ndarray:
    """Load standard, HEIC/HEIF, TIFF, GIF, WEBP, or RAW image as BGR."""
    suffix = path.suffix.lower()
    if register_heif_opener is not None:
        register_heif_opener()
    if suffix in {".cr2", ".cr3", ".nef", ".arw", ".orf", ".raf", ".rw2", ".dng"}:
        if rawpy is None:
            raise RuntimeError("rawpy is required for RAW files")
        with rawpy.imread(str(path)) as raw:
            rgb = raw.postprocess()
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    with Image.open(path) as image:
        rgb = np.array(ImageOps.exif_transpose(image).convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def create_thumbnail(image_bgr: np.ndarray, target: Path, size: int) -> Path:
    """Write a thumbnail image and return its path."""
    target.parent.mkdir(parents=True, exist_ok=True)
    height, width = image_bgr.shape[:2]
    scale = min(size / max(width, 1), size / max(height, 1), 1.0)
    resized = cv2.resize(image_bgr, (int(width * scale), int(height * scale)))
    cv2.imwrite(str(target), resized)
    return target


def reference_image_variants(image_bgr: np.ndarray) -> list[tuple[str, np.ndarray]]:
    """Return enhanced variants for difficult reference photos."""
    variants: list[tuple[str, np.ndarray]] = []

    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    channel_l, channel_a, channel_b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_l = clahe.apply(channel_l)
    enhanced_lab = cv2.merge((enhanced_l, channel_a, channel_b))
    variants.append(("clahe", cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)))

    gamma = 0.65
    table = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).astype("uint8")
    variants.append(("gamma", cv2.LUT(image_bgr, table)))

    height, width = image_bgr.shape[:2]
    if max(height, width) < 1800:
        variants.append(
            (
                "upscaled",
                cv2.resize(image_bgr, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC),
            )
        )

    return variants


def reference_image_tiles(
    image_bgr: np.ndarray,
    *,
    tile_size: int,
    overlap: float,
) -> list[tuple[str, np.ndarray]]:
    """Create overlapping tiles for high-resolution difficult reference images."""
    height, width = image_bgr.shape[:2]
    if tile_size <= 0 or max(height, width) <= tile_size:
        return []

    overlap = min(max(overlap, 0.0), 0.8)
    step = max(int(tile_size * (1.0 - overlap)), 1)
    xs = tile_starts(width, tile_size, step)
    ys = tile_starts(height, tile_size, step)

    tiles: list[tuple[str, np.ndarray]] = []
    for y in ys:
        for x in xs:
            tile = image_bgr[y : min(y + tile_size, height), x : min(x + tile_size, width)]
            if tile.size:
                tiles.append((f"tile_x{x}_y{y}", tile))
    return tiles


def tile_starts(length: int, tile_size: int, step: int) -> list[int]:
    """Return tile start positions including the final edge-aligned tile."""
    if length <= tile_size:
        return [0]
    starts = list(range(0, max(length - tile_size + 1, 1), step))
    final = length - tile_size
    if starts[-1] != final:
        starts.append(final)
    return starts
