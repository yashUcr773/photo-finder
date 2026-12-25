import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from photos_finder.vision.face_engine import FaceEngine

pytestmark = pytest.mark.realmodel


@pytest.mark.skipif(
    os.environ.get("PF_REAL_MODEL") != "1", reason="set PF_REAL_MODEL=1 to run the real model"
)
def test_tc80_real_engine_finds_no_face_in_a_blank_image(tmp_path: Path) -> None:
    blank = tmp_path / "blank.png"
    Image.fromarray(np.full((640, 640, 3), 200, dtype=np.uint8)).save(blank)
    image_bgr = np.array(Image.open(blank).convert("RGB"))[:, :, ::-1].copy()

    engine = FaceEngine(det_size=640)

    assert engine.detect(image_bgr) == []
