from pathlib import Path

import cv2
import numpy as np
import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.vision.face_engine import load_image_bgr
from tests.helpers.fake_engine import EMBEDDINGS, FakeFaceEngine
from tests.helpers.media import MIN_BYTES, PALETTE, write_image, write_video

FACE_COLOURS = list(EMBEDDINGS)


@pytest.mark.parametrize("colour", [*FACE_COLOURS, "none"])
@pytest.mark.parametrize("seed", [0, 5])
def test_tc89a_images_are_deterministic_and_big_enough(
    tmp_path: Path, colour: str, seed: int
) -> None:
    first = write_image(tmp_path / "one.jpg", colour, seed)
    second = write_image(tmp_path / "two.jpg", colour, seed)
    png = write_image(tmp_path / "three.png", colour, seed)

    assert first.read_bytes() == second.read_bytes()
    assert min(first.stat().st_size, png.stat().st_size) > MIN_BYTES


def test_tc89b_videos_open_and_have_frames(tmp_path: Path) -> None:
    first = write_video(tmp_path / "a.avi", "me", frames=5, seed=2)
    second = write_video(tmp_path / "b.avi", "me", frames=5, seed=2)
    one_frame = write_video(tmp_path / "c.avi", "other", frames=1)

    assert first.read_bytes() == second.read_bytes()
    for clip, frames in ((first, 5), (one_frame, 1)):
        capture = cv2.VideoCapture(str(clip))
        assert capture.isOpened()
        assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == frames
        capture.release()


def test_tc89c_embeddings_are_unit_length_and_straddle_the_threshold() -> None:
    threshold = AppConfig().similarity_threshold
    me = EMBEDDINGS["me"]

    for vector in EMBEDDINGS.values():
        assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-6)
    assert float(me @ EMBEDDINGS["me_inside"]) > threshold
    assert float(me @ EMBEDDINGS["me_outside"]) < threshold
    assert float(me @ EMBEDDINGS["other"]) < threshold
    assert float(me @ EMBEDDINGS["other2"]) < threshold


def test_tc89d_the_fake_engine_decodes_the_painted_faces(tmp_path: Path) -> None:
    engine = FakeFaceEngine()

    for colour in FACE_COLOURS:
        faces = engine.detect(load_image_bgr(write_image(tmp_path / f"{colour}.jpg", colour)))
        assert len(faces) == 1
        assert faces[0].embedding.tolist() == pytest.approx(EMBEDDINGS[colour].tolist(), abs=1e-6)
    assert engine.detect(load_image_bgr(write_image(tmp_path / "none.jpg", "none"))) == []
    trio = engine.detect(load_image_bgr(write_image(tmp_path / "trio.jpg", ["me", "other", "me"])))
    assert [f.embedding.argmax() for f in trio] == [0, 2, 0]
    assert [float(f.bbox[0]) for f in trio] == [0.0, 96.0, 192.0]
    with pytest.raises(RuntimeError, match="boom"):
        engine.detect(load_image_bgr(write_image(tmp_path / "boom.jpg", "boom")))
    assert set(PALETTE) >= set(EMBEDDINGS)
