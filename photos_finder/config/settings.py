"""YAML-backed application settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from photos_finder.constants import (
    DEFAULT_DB_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_THRESHOLD,
    IMAGE_EXTENSIONS,
    RAW_EXTENSIONS,
    VIDEO_EXTENSIONS,
)


class VideoSamplingConfig(BaseModel):
    """Video frame sampling intervals in seconds."""

    under_1_minute: float = 1.0
    under_10_minutes: float = 2.0
    under_60_minutes: float = 5.0
    over_60_minutes: float = 10.0

    def interval_for_duration(self, duration_seconds: float) -> float:
        """Return the configured sampling interval for a duration."""
        if duration_seconds < 60:
            return self.under_1_minute
        if duration_seconds < 600:
            return self.under_10_minutes
        if duration_seconds < 3600:
            return self.under_60_minutes
        return self.over_60_minutes


class CheckpointConfig(BaseModel):
    """Checkpoint cadence."""

    every_files: int = 100
    every_seconds: int = 30


class FaceDetectionConfig(BaseModel):
    """Face detector settings.

    Larger reference detection sizes materially help small faces, at the cost of
    slower reference validation. Scan detection remains at `det_size` for speed.
    """

    det_size: int = 640
    reference_det_sizes: list[int] = Field(default_factory=lambda: [640, 960, 1280])
    enhance_reference_images: bool = True
    reference_tile_size: int = 1800
    reference_tile_overlap: float = 0.35


class ViewerConfig(BaseModel):
    """Web viewer settings."""

    copy_max_distance: int = Field(default=4, ge=0, le=16)


class AppConfig(BaseModel):
    """Application configuration loaded from YAML."""

    reference_path: Path = Path("reference")
    scan_paths: list[Path] = Field(default_factory=list)
    ignore_paths: list[Path] = Field(default_factory=list)
    output_dir: Path = Path(DEFAULT_OUTPUT_DIR)
    database_path: Path = Path(DEFAULT_DB_PATH)
    similarity_threshold: float = DEFAULT_THRESHOLD
    worker_count: int = 1
    batch_size: int = 8
    thumbnail_size: int = 320
    follow_symlinks: bool = True
    skip_network_mounts: bool = True
    image_extensions: set[str] = Field(default_factory=lambda: set(IMAGE_EXTENSIONS))
    raw_extensions: set[str] = Field(default_factory=lambda: set(RAW_EXTENSIONS))
    video_extensions: set[str] = Field(default_factory=lambda: set(VIDEO_EXTENSIONS))
    face_detection: FaceDetectionConfig = Field(default_factory=FaceDetectionConfig)
    video_sampling: VideoSamplingConfig = Field(default_factory=VideoSamplingConfig)
    checkpoint: CheckpointConfig = Field(default_factory=CheckpointConfig)
    viewer: ViewerConfig = Field(default_factory=ViewerConfig)

    @field_validator("image_extensions", "raw_extensions", "video_extensions")
    @classmethod
    def normalize_extensions(cls, value: set[str]) -> set[str]:
        """Normalize extensions to lowercase dotted form."""
        return {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in value}

    @property
    def all_extensions(self) -> set[str]:
        """Return all configured media extensions."""
        return self.image_extensions | self.raw_extensions | self.video_extensions

    def ensure_output_dirs(self) -> None:
        """Create output directories."""
        for path in [
            self.output_dir,
            self.database_path.parent,
            self.reference_store_path,
            self.reports_dir,
            self.thumbnails_dir,
            self.logs_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)

    @property
    def reference_store_path(self) -> Path:
        """Path where validated reference copies are stored."""
        return self.output_dir / "reference"

    @property
    def reports_dir(self) -> Path:
        """Report output directory."""
        return self.output_dir / "reports"

    @property
    def thumbnails_dir(self) -> Path:
        """Thumbnail output directory."""
        return self.output_dir / "thumbnails"

    @property
    def logs_dir(self) -> Path:
        """Logs output directory."""
        return self.output_dir / "logs"


def load_config(path: Path | None) -> AppConfig:
    """Load configuration from YAML, or return defaults."""
    if path is None:
        return AppConfig()
    data: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
    return AppConfig.model_validate(data)


def write_default_config(path: Path) -> None:
    """Write a default YAML configuration file."""
    config = AppConfig()
    payload = config.model_dump(mode="json")
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
