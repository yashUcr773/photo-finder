from collections.abc import Callable

from photos_finder.config.settings import AppConfig
from photos_finder.vision.face_engine import FaceEngine, FaceEngineLike
from tests.helpers.fake_engine import FakeFaceEngine


def fake_factory(config: AppConfig) -> FakeFaceEngine:
    return FakeFaceEngine()


def real_factory(config: AppConfig) -> FaceEngine:
    return FaceEngine()


def test_fake_and_real_engines_satisfy_the_protocol() -> None:
    fake: FaceEngineLike = FakeFaceEngine()
    factories: list[Callable[[AppConfig], FaceEngineLike]] = [fake_factory, real_factory]

    assert callable(fake.detect)
    assert callable(fake.build_identity_embedding)
    assert len(factories) == 2
