from pathlib import Path

from photos_finder.config.settings import AppConfig


def test_extensions_are_normalized() -> None:
    config = AppConfig(image_extensions={"jpg", ".PNG"})
    assert ".jpg" in config.image_extensions
    assert ".png" in config.image_extensions


def test_output_paths_default_under_outputs() -> None:
    config = AppConfig(output_dir=Path("outputs"))
    assert config.reports_dir == Path("outputs/reports")
    assert config.thumbnails_dir == Path("outputs/thumbnails")
