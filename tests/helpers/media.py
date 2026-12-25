"""Deterministic synthetic media. Faces are solid colour patches, see fake_engine."""

import os
import shutil
from collections.abc import Sequence
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PATCH = 96
MIN_BYTES = 256

# RGB colours of the patches. The fake engine maps each face colour to an embedding.
PALETTE: dict[str, tuple[int, int, int]] = {
    "me": (220, 40, 40),
    "me_inside": (40, 200, 40),
    "me_outside": (40, 40, 220),
    "other": (220, 220, 40),
    "other2": (40, 220, 220),
    "none": (128, 128, 128),
    "boom": (255, 0, 255),
}


def make_array(colours: str | Sequence[str], seed: int = 0) -> np.ndarray:
    """Return an RGB array with one noisy colour patch per colour, side by side."""
    names = [colours] if isinstance(colours, str) else list(colours)
    rng = np.random.default_rng(seed)
    patches = []
    for name in names:
        base = np.array(PALETTE[name], dtype=np.int16)
        noise = rng.integers(-6, 7, size=(PATCH, PATCH, 3))
        patches.append(np.clip(base + noise, 0, 255).astype(np.uint8))
    return np.concatenate(patches, axis=1)


def write_image(path: Path, colours: str | Sequence[str] = "me", seed: int = 0) -> Path:
    """Write a deterministic image (format from the suffix) and assert it is big enough."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(make_array(colours, seed)).save(path, quality=95)
    assert path.stat().st_size > MIN_BYTES, f"fixture {path} is not above {MIN_BYTES} bytes"
    return path


def write_video(
    path: Path, colour: str = "me", frames: int = 20, fps: float = 10.0, seed: int = 0
) -> Path:
    """Write a short MJPG .avi that cv2.VideoCapture can open and read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")  # type: ignore[attr-defined]
    writer = cv2.VideoWriter(str(path), fourcc, fps, (PATCH, PATCH))
    assert writer.isOpened(), "cv2.VideoWriter could not open an MJPG writer"
    for index in range(frames):
        rgb = make_array(colour, seed + index)
        writer.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    writer.release()
    capture = cv2.VideoCapture(str(path))
    assert capture.isOpened(), f"cv2.VideoCapture cannot open {path}"
    readable, _ = capture.read()
    capture.release()
    assert readable, f"{path} has no readable frame"
    assert path.stat().st_size > MIN_BYTES
    return path


def write_junk(path: Path, size: int = 1024) -> Path:
    """Write deterministic bytes that are not an image or a video."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes((index * 7) % 251 for index in range(size)))
    return path


def write_tiny(path: Path, size: int = 100) -> Path:
    """Write a file below the 256 byte media floor."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def write_thumbnail(path: Path) -> Path:
    """Write a small real JPEG that a browser can decode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    pixels = rng.integers(0, 255, size=(40, 40, 3), dtype=np.uint8)
    assert cv2.imwrite(str(path), pixels)
    assert path.stat().st_size > MIN_BYTES
    return path


def bump_mtime(path: Path, seconds: float = 1000.0) -> None:
    """Move the modification time forward so the incremental scan sees a change."""
    stat = path.stat()
    os.utime(path, (stat.st_atime, stat.st_mtime + seconds))


def copy_file(source: Path, target: Path) -> Path:
    """Byte-identical copy."""
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target
