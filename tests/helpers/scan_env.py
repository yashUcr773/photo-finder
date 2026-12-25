"""A tmp_path scan environment: config, reference, media and a fake engine."""

import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig, CheckpointConfig
from photos_finder.scanner.scan import run_scan
from tests.helpers.cli import write_config_file
from tests.helpers.fake_engine import FakeFaceEngine
from tests.helpers.media import write_image, write_video

ImageSpec = str | Sequence[str]


def make_config(base: Path, **overrides: Any) -> AppConfig:
    """AppConfig with absolute tmp paths. Scan roots never contain outputs or reference."""
    base = Path(base)
    output = base / "outputs"
    values: dict[str, Any] = {
        "reference_path": base / "reference",
        "scan_paths": [base / "photos"],
        "output_dir": output,
        "database_path": output / "database" / "photos_finder.sqlite",
        "skip_network_mounts": False,
        "checkpoint": CheckpointConfig(every_files=1, every_seconds=10**9),
    }
    values.update(overrides)
    return AppConfig(**values)


def seed_for(name: str) -> int:
    """Stable per-name seed so different files get different pixels."""
    return zlib.crc32(name.encode("utf-8"))


def write_reference(directory: Path, count: int = 2) -> list[Path]:
    """Reference images that show 'my face'."""
    return [
        write_image(directory / f"ref{index}.jpg", "me", seed=900 + index)
        for index in range(1, count + 1)
    ]


@dataclass
class ScanEnv:
    """Everything a pipeline test needs."""

    base: Path
    config: AppConfig
    root: Path
    engine: FakeFaceEngine = field(default_factory=FakeFaceEngine)
    files: dict[str, Path] = field(default_factory=dict)

    @property
    def config_path(self) -> Path:
        return self.base / "config.yaml"

    def factory(self, config: AppConfig) -> FakeFaceEngine:
        return self.engine

    def scan(self, **kwargs: Any) -> dict[str, int]:
        """run_scan through the engine_factory seam."""
        return run_scan(self.config, engine_factory=self.factory, **kwargs)  # type: ignore[call-arg]

    def write_config(self) -> Path:
        return write_config_file(self.config, self.config_path)

    def add_image(self, name: str, colours: ImageSpec = "me", seed: int | None = None) -> Path:
        path = write_image(self.root / name, colours, seed_for(name) if seed is None else seed)
        self.files[name] = path
        return path

    def add_video(self, name: str, colour: str = "me", frames: int = 20) -> Path:
        path = write_video(self.root / name, colour, frames=frames, seed=seed_for(name))
        self.files[name] = path
        return path

    def path(self, name: str) -> Path:
        return self.files.get(name, self.root / name)


def build_scan_env(
    base: Path,
    images: Mapping[str, ImageSpec] | None = None,
    videos: Mapping[str, str] | None = None,
    **config_overrides: Any,
) -> ScanEnv:
    """Create reference, scan root and media. Does not scan."""
    base.mkdir(parents=True, exist_ok=True)
    config = make_config(base, **config_overrides)
    write_reference(config.reference_path)
    root = config.scan_paths[0] if config.scan_paths else base / "photos"
    root.mkdir(parents=True, exist_ok=True)
    env = ScanEnv(base=base, config=config, root=root)
    chosen = {"a.jpg": "me", "b.jpg": "me"} if images is None else images
    for name, colours in chosen.items():
        env.add_image(name, colours)
    for name, colour in (videos or {}).items():
        env.add_video(name, colour)
    return env
