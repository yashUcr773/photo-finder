from pathlib import Path
from typing import Any

import pytest
import yaml

from photos_finder.config.settings import AppConfig, load_config

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_extensions_are_normalized() -> None:
    config = AppConfig(image_extensions={"jpg", ".PNG"})
    assert ".jpg" in config.image_extensions
    assert ".png" in config.image_extensions


def test_output_paths_default_under_outputs() -> None:
    config = AppConfig(output_dir=Path("outputs"))
    assert config.reports_dir == Path("outputs/reports")
    assert config.thumbnails_dir == Path("outputs/thumbnails")


def write_yaml(tmp_path: Path, content: dict[str, Any]) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(content))
    return path


def test_cr2_tc26_copy_max_distance_defaults_to_four_and_accepts_zero_to_sixteen(
    tmp_path: Path,
) -> None:
    assert AppConfig().viewer.copy_max_distance == 4
    for value in (0, 16):
        loaded = load_config(write_yaml(tmp_path, {"viewer": {"copy_max_distance": value}}))
        assert loaded.viewer.copy_max_distance == value
        assert AppConfig(viewer={"copy_max_distance": value}).viewer.copy_max_distance == value  # type: ignore[arg-type]
    assert load_config(write_yaml(tmp_path, {"viewer": {}})).viewer.copy_max_distance == 4
    assert (
        load_config(write_yaml(tmp_path, {"similarity_threshold": 0.5})).viewer.copy_max_distance
        == 4
    )


def test_cr2_tc26_the_example_config_documents_the_key_and_loads_as_four() -> None:
    example = REPO_ROOT / "config.example.yaml"

    assert "copy_max_distance" in example.read_text()
    assert load_config(example).viewer.copy_max_distance == 4


@pytest.mark.parametrize("value", [-1, 17, 100, 4.5, "abc"])
def test_cr2_tc27_copy_max_distance_outside_zero_to_sixteen_is_rejected(
    tmp_path: Path, value: object
) -> None:
    with pytest.raises(ValueError, match="copy_max_distance"):
        load_config(write_yaml(tmp_path, {"viewer": {"copy_max_distance": value}}))
    with pytest.raises(ValueError, match="copy_max_distance"):
        AppConfig(viewer={"copy_max_distance": value})  # type: ignore[arg-type]
