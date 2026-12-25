"""Media hashing helpers."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from photos_finder.vision.face_engine import load_image_bgr


def perceptual_hashes(path: Path) -> dict[str, str | None]:
    """Compute perceptual hashes for image-like media.

    RAW images are decoded through the same loader as face processing and converted
    to a Pillow image before hashing.
    """
    try:
        import cv2
        import imagehash

        image_bgr = load_image_bgr(path)
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(image_rgb)
        return {
            "phash": str(imagehash.phash(image)),
            "ahash": str(imagehash.average_hash(image)),
            "dhash": str(imagehash.dhash(image)),
        }
    except Exception:
        return {"phash": None, "ahash": None, "dhash": None}
