from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.scanner.processor import MediaProcessor
from tests.helpers.fake_engine import EMBEDDINGS, FakeFaceEngine
from tests.helpers.media import make_array, write_image, write_junk, write_video
from tests.helpers.scan_env import make_config


def processor(config: AppConfig) -> MediaProcessor:
    return MediaProcessor(config, FakeFaceEngine(), 1, EMBEDDINGS["me"])


def test_tc87_image_with_my_face_matches_and_writes_a_thumbnail(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    path = write_image(tmp_path / "me.jpg", "me")

    result = processor(config).process(path)

    assert result.status == "matched"
    assert result.media_type == "image"
    assert (result.width, result.height) == (96, 96)
    assert len(result.matches) == 1
    match = result.matches[0]
    assert match.similarity == pytest.approx(1.0, abs=1e-5)
    assert match.thumbnail_path is not None and match.thumbnail_path.exists()
    assert match.timestamp is None and match.frame_number is None


def test_tc87_image_with_another_face_or_none_has_no_match(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    for colour in ("other", "none"):
        result = processor(config).process(write_image(tmp_path / f"{colour}.jpg", colour))
        assert result.status == "processed"
        assert result.matches == []


def test_tc87_video_matches_record_timestamp_and_frame_number(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    path = write_video(tmp_path / "clip.avi", "me", frames=20, fps=10.0)

    result = processor(config).process(path)

    assert result.media_type == "video"
    assert result.status == "matched"
    assert result.duration == pytest.approx(2.0)
    assert [m.frame_number for m in result.matches] == [0, 10]
    assert [m.timestamp for m in result.matches] == pytest.approx([0.0, 1.0])
    assert all(m.thumbnail_path is not None and m.thumbnail_path.exists() for m in result.matches)


def test_tc87_a_single_frame_clip_is_processed(tmp_path: Path) -> None:
    config = make_config(tmp_path)

    result = processor(config).process(write_video(tmp_path / "one.avi", "me", frames=1))

    assert result.status == "matched"
    assert [m.frame_number for m in result.matches] == [0]


def test_tc87_unknown_frame_rate_falls_back_to_a_thirty_frame_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class ZeroFpsCapture:
        def __init__(self, path: str) -> None:
            self.position = 0

        def isOpened(self) -> bool:  # noqa: N802 - cv2 API
            return True

        def get(self, prop: int) -> float:
            return {
                cv2.CAP_PROP_FRAME_COUNT: 100.0,
                cv2.CAP_PROP_FRAME_WIDTH: 96.0,
                cv2.CAP_PROP_FRAME_HEIGHT: 96.0,
            }.get(prop, 0.0)

        def set(self, prop: int, value: float) -> bool:
            self.position = int(value)
            return True

        def read(self) -> tuple[bool, Any]:
            if self.position >= 100:
                return False, None
            return True, make_array("me", self.position)[:, :, ::-1].copy()

        def release(self) -> None:
            return None

    monkeypatch.setattr(cv2, "VideoCapture", ZeroFpsCapture)
    config = make_config(tmp_path)

    result = processor(config).process(tmp_path / "weird.avi")

    assert [m.frame_number for m in result.matches] == [0, 30, 60, 90]
    assert all(m.timestamp is None for m in result.matches)
    assert result.duration == 0.0


def test_tc87_a_file_that_is_not_a_video_fails_with_cannot_open(tmp_path: Path) -> None:
    config = make_config(tmp_path)

    result = processor(config).process(write_junk(tmp_path / "fake.avi"))

    assert result.status == "failed"
    assert result.error == "cannot open"
    assert result.matches == []


def test_tc87_an_undecodable_image_fails_without_raising(tmp_path: Path) -> None:
    config = make_config(tmp_path)

    result = processor(config).process(write_junk(tmp_path / "broken.jpg"))

    assert result.status == "failed"
    assert result.error
    assert np.isscalar(result.error) or isinstance(result.error, str)
