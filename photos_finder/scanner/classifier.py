"""Media candidate classification.

The scanner is allowed to traverse broad roots such as `/Volumes`, so extension
checks must be stricter than `Path.suffix`. In particular, `.ts` is both an
MPEG transport-stream extension and the TypeScript extension. This module keeps
obvious non-media files out of the expensive OpenCV/InsightFace path.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TYPESCRIPT_SUFFIXES = {
    ".d.ts",
    ".d.mts",
    ".d.cts",
    ".component.ts",
    ".service.ts",
    ".module.ts",
    ".test.ts",
    ".spec.ts",
    ".config.ts",
    ".interface.ts",
    ".dto.ts",
    ".controller.ts",
    ".resolver.ts",
    ".routes.ts",
    ".route.ts",
    ".guard.ts",
    ".pipe.ts",
    ".hook.ts",
    ".browser.ts",
    ".server.ts",
    ".worker.ts",
    ".store.ts",
    ".slice.ts",
    ".actions.ts",
    ".reducer.ts",
    ".effect.ts",
    ".effects.ts",
    ".model.ts",
    ".schema.ts",
    ".entity.ts",
    ".entities.ts",
}

TYPESCRIPT_DIR_MARKERS = {
    "node_modules",
    ".codex",
    ".angular",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "src",
    "lib",
    "app",
    "apps",
    "pages",
    "components",
    "plugins",
    "skills",
    "references",
    "templates",
    "dist",
    "build",
    "coverage",
}

MIN_REASONABLE_MEDIA_BYTES = 256


@dataclass(frozen=True)
class Classification:
    """Classification result for a filesystem path."""

    should_process: bool
    media_type: str
    reason: str | None = None


def classify_path(
    path: Path, image_extensions: set[str], video_extensions: set[str]
) -> Classification:
    """Classify a candidate by path shape before expensive decoding."""
    suffix = path.suffix.lower()
    if suffix in video_extensions:
        if is_false_positive_ts_video(path):
            return Classification(False, "non_media", "typescript_file")
        return Classification(True, "video")
    if suffix in image_extensions:
        return Classification(True, "image")
    return Classification(False, "non_media", "unsupported_extension")


def is_false_positive_ts_video(path: Path) -> bool:
    """Return True for TypeScript files that otherwise look like video.

    This intentionally does not reject plain `clip.ts`, because that can be a
    legitimate MPEG transport stream. It rejects common TypeScript declaration
    names and TypeScript files inside code/build dependency folders. `.d.mts`
    is also rejected because `.mts` is a supported camcorder video extension.
    """
    if path.suffix.lower() not in {".ts", ".mts"}:
        return False

    lower_name = path.name.lower()
    if any(lower_name.endswith(suffix) for suffix in TYPESCRIPT_SUFFIXES):
        return True

    parts = {part.lower() for part in path.parts}
    return bool(parts & TYPESCRIPT_DIR_MARKERS)


def is_too_small_for_media(size: int | None) -> bool:
    """Return True for files too small to be plausible photos/videos."""
    return size is not None and size < MIN_REASONABLE_MEDIA_BYTES


def is_expected_noise_error(path: str, error: str | None) -> bool:
    """Classify known broad-scan noise already present in the database."""
    lower_path = path.lower()
    lower_error = (error or "").lower()

    if lower_path.endswith((".d.ts", ".d.mts", ".d.cts")):
        return True
    if "/node_modules/" in lower_path and lower_path.endswith(".ts"):
        return True
    if lower_path.endswith(".ts") and "cannot open" in lower_error:
        return True
    if "/node_modules/" in lower_path:
        return True
    if "/.venv/" in lower_path or "/venv/" in lower_path:
        return True
    if "/site-packages/" in lower_path:
        return True
    if "/.temporaryitems" in lower_path or "/.documentrevisions-v100" in lower_path:
        return True
    if any(lower_path.endswith(suffix) for suffix in TYPESCRIPT_SUFFIXES):
        return True
    if "/crossover/bottles/" in lower_path and (
        "no such file or directory" in lower_error
        or "operation not permitted" in lower_error
        or "permission denied" in lower_error
    ):
        return True
    if "/coresimulator/" in lower_path and "memory allocation error" in lower_error:
        return True
    return (
        "whatsapp backup excluded stickers" in lower_path
        and "cannot identify image file" in lower_error
    )
