from pathlib import Path
from types import SimpleNamespace
from typing import Any

import cv2
import numpy as np
import pytest

from photos_finder.vision import face_engine
from photos_finder.vision.face_engine import (
    FaceEngine,
    create_thumbnail,
    load_image_bgr,
    reference_image_tiles,
    reference_image_variants,
    tile_starts,
)
from tests.helpers.media import make_array, write_image


def face(vector: list[float]) -> Any:
    return SimpleNamespace(
        embedding=np.array(vector, dtype=np.float32), bbox=np.array([0, 0, 1, 1], dtype=np.float32)
    )


def test_tc84_engine_init_prepares_the_detector_with_the_configured_size(
    fake_face_analysis: Any,
) -> None:
    engine = FaceEngine(det_size=320)

    analysis = fake_face_analysis.instances[0]
    assert analysis.name == "buffalo_l"
    assert analysis.providers
    assert analysis.prepare_calls == [(-1, (320, 320))]
    assert engine.det_size == 320


def test_tc84_providers_prefer_coreml_then_cuda_then_cpu(monkeypatch: pytest.MonkeyPatch) -> None:
    import onnxruntime

    monkeypatch.setattr(
        onnxruntime,
        "get_available_providers",
        lambda: ["CPUExecutionProvider", "CUDAExecutionProvider", "CoreMLExecutionProvider"],
    )
    assert FaceEngine._providers() == [
        "CoreMLExecutionProvider",
        "CUDAExecutionProvider",
        "CPUExecutionProvider",
    ]
    monkeypatch.setattr(onnxruntime, "get_available_providers", lambda: ["SomethingElse"])
    assert FaceEngine._providers() == ["CPUExecutionProvider"]

    def broken() -> list[str]:
        raise RuntimeError("no runtime")

    monkeypatch.setattr(onnxruntime, "get_available_providers", broken)
    assert FaceEngine._providers() == ["CPUExecutionProvider"]


def test_tc84_prepare_detector_only_reprepares_on_a_size_change(fake_face_analysis: Any) -> None:
    engine = FaceEngine(det_size=640)
    analysis = fake_face_analysis.instances[0]

    engine.prepare_detector(640)
    assert len(analysis.prepare_calls) == 1
    engine.prepare_detector(960)

    assert analysis.prepare_calls[-1] == (-1, (960, 960))
    assert engine.det_size == 960


def test_tc84_normalize_and_cosine_similarity() -> None:
    unit = FaceEngine.normalize(np.array([3.0, 4.0]))
    assert np.linalg.norm(unit) == pytest.approx(1.0)
    assert FaceEngine.normalize(np.zeros(4)).tolist() == [0, 0, 0, 0]
    vector = FaceEngine.normalize(np.array([1.0, 2.0, 3.0]))
    assert FaceEngine.cosine_similarity(vector, vector) == pytest.approx(1.0)
    assert FaceEngine.cosine_similarity(vector, -vector) == pytest.approx(-1.0)
    assert FaceEngine.cosine_similarity(np.zeros(3), vector) == 0.0


def test_tc84_detect_returns_the_faces_of_the_analysis_app(fake_face_analysis: Any) -> None:
    engine = FaceEngine()
    fake_face_analysis.instances[0].faces = [face([1, 0]), face([0, 1])]

    faces = engine.detect(np.zeros((8, 8, 3), dtype=np.uint8))

    assert len(faces) == 2
    assert isinstance(faces, list)


def reference_dir(tmp_path: Path, count: int) -> Path:
    directory = tmp_path / "ref"
    for index in range(count):
        write_image(directory / f"r{index}.jpg", "me", seed=index)
    return directory


KWARGS: dict[str, Any] = {
    "reference_det_sizes": [640],
    "enhance_reference_images": False,
    "reference_tile_size": 1800,
    "reference_tile_overlap": 0.35,
}


def test_tc84_build_identity_embedding_averages_and_stores_references(
    fake_face_analysis: Any, tmp_path: Path
) -> None:
    engine = FaceEngine()
    fake_face_analysis.instances[0].faces = [face([3.0, 4.0])]
    store = tmp_path / "store"

    embedding = engine.build_identity_embedding(reference_dir(tmp_path, 2), store, **KWARGS)

    assert np.linalg.norm(embedding) == pytest.approx(1.0)
    assert embedding.tolist() == pytest.approx([0.6, 0.8])
    assert sorted(p.name for p in store.iterdir()) == ["r0.jpg", "r1.jpg"]


def test_tc84_build_identity_embedding_requires_exactly_one_face(
    fake_face_analysis: Any, tmp_path: Path
) -> None:
    engine = FaceEngine()
    fake_face_analysis.instances[0].faces = [face([1, 0]), face([0, 1])]

    with pytest.raises(ValueError, match="exactly one detectable face"):
        engine.build_identity_embedding(reference_dir(tmp_path, 1), tmp_path / "store", **KWARGS)


def test_tc84_detect_reference_faces_falls_back_to_variants_and_tiles(
    fake_face_analysis: Any,
) -> None:
    engine = FaceEngine()
    app = fake_face_analysis.instances[0]
    big = np.zeros((300, 300, 3), dtype=np.uint8)
    answers = iter([[], [], [], [], [face([1, 0])]])
    app.get = lambda image: next(answers, [])

    faces = engine.detect_reference_faces(
        big, det_sizes=[640], enhance=True, tile_size=200, tile_overlap=0.2
    )

    assert len(faces) == 1


def test_tc84_load_image_bgr_reads_standard_formats(tmp_path: Path) -> None:
    path = write_image(tmp_path / "a.png", "me", seed=3)

    image = load_image_bgr(path)

    assert image.shape == (96, 96, 3)
    assert image[:, :, 2].mean() > image[:, :, 0].mean()  # red patch, BGR order


def test_tc84_load_image_bgr_decodes_raw_through_rawpy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class FakeRaw:
        def __enter__(self) -> "FakeRaw":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def postprocess(self) -> np.ndarray:
            return make_array("me")

    monkeypatch.setattr(face_engine, "rawpy", SimpleNamespace(imread=lambda path: FakeRaw()))
    raw = tmp_path / "shot.CR2"
    raw.write_bytes(b"raw" * 100)

    image = load_image_bgr(raw)

    assert image.shape == (96, 96, 3)
    assert image[:, :, 2].mean() > image[:, :, 0].mean()


def test_tc84_create_thumbnail_writes_a_scaled_decodable_file(tmp_path: Path) -> None:
    source = np.full((400, 200, 3), 120, dtype=np.uint8)

    target = create_thumbnail(source, tmp_path / "deep" / "t.jpg", 100)

    decoded = cv2.imread(str(target))
    assert decoded is not None
    assert max(decoded.shape[:2]) == 100
    assert decoded.shape[:2] == (100, 50)
    small = create_thumbnail(np.full((10, 20, 3), 5, dtype=np.uint8), tmp_path / "s.jpg", 100)
    assert cv2.imread(str(small)).shape[:2] == (10, 20)


def test_tc84_reference_variants_add_upscaling_only_for_small_images() -> None:
    small = reference_image_variants(np.full((100, 100, 3), 90, dtype=np.uint8))
    large = reference_image_variants(np.full((1900, 1900, 3), 90, dtype=np.uint8))

    assert [name for name, _ in small] == ["clahe", "gamma", "upscaled"]
    assert [name for name, _ in large] == ["clahe", "gamma"]
    assert small[2][1].shape[:2] == (150, 150)


@pytest.mark.parametrize(
    ("length", "tile", "step", "expected"),
    [
        (100, 200, 50, [0]),
        (200, 200, 50, [0]),
        (201, 200, 50, [0, 1]),
        (500, 200, 100, [0, 100, 200, 300]),
        (450, 200, 100, [0, 100, 200, 250]),
    ],
)
def test_tc84_tile_starts_cover_the_edge_without_duplicates(
    length: int, tile: int, step: int, expected: list[int]
) -> None:
    starts = tile_starts(length, tile, step)

    assert starts == expected
    assert len(starts) == len(set(starts))


def test_tc84_reference_image_tiles_cover_large_images_only() -> None:
    assert (
        reference_image_tiles(np.zeros((100, 100, 3), np.uint8), tile_size=200, overlap=0.3) == []
    )
    assert reference_image_tiles(np.zeros((400, 400, 3), np.uint8), tile_size=0, overlap=0.3) == []
    tiles = reference_image_tiles(np.zeros((450, 450, 3), np.uint8), tile_size=200, overlap=0.5)
    assert tiles
    assert all(max(tile.shape[:2]) <= 200 for _, tile in tiles)
    assert len({name for name, _ in tiles}) == len(tiles)
    assert "tile_x250_y250" in {name for name, _ in tiles}
