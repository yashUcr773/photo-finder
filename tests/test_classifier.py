from pathlib import Path

from photos_finder.scanner.classifier import (
    classify_path,
    is_expected_noise_error,
    is_false_positive_ts_video,
)


def test_typescript_declaration_is_not_video() -> None:
    assert is_false_positive_ts_video(Path("/repo/node_modules/pkg/index.d.ts"))


def test_typescript_module_declaration_is_not_mts_video() -> None:
    assert is_false_positive_ts_video(Path("/repo/node_modules/pkg/index.d.mts"))


def test_plain_ts_can_still_be_video() -> None:
    assert not is_false_positive_ts_video(Path("/photos/camera-export/clip.ts"))


def test_typescript_inside_node_modules_is_not_video() -> None:
    assert is_false_positive_ts_video(Path("/repo/node_modules/pkg/component.ts"))


def test_classifier_rejects_typescript_suffix() -> None:
    result = classify_path(Path("/repo/src/user.service.ts"), {".jpg"}, {".ts"})
    assert not result.should_process
    assert result.reason == "typescript_file"


def test_existing_database_noise_detection() -> None:
    assert is_expected_noise_error("/repo/node_modules/pkg/index.d.ts", "cannot open")
