import inspect
from typing import Any

import pytest

from photos_finder.vision.face_engine import FaceEngine, FaceEngineLike
from tests.helpers.fake_engine import FakeFaceEngine

METHODS = ["detect", "build_identity_embedding"]


def shape(func: Any) -> list[tuple[str, Any]]:
    """Parameter names and kinds, without `self`."""
    params = list(inspect.signature(func).parameters.values())
    return [(p.name, p.kind) for p in params if p.name != "self"]


def explicit_signature(engine: type, method: str) -> list[tuple[str, Any]]:
    """Signature of `method`, skipping `*args, **kwargs` pass-through wrappers.

    FakeFaceEngine.build_identity_embedding only counts calls and delegates to
    its parent, so the explicit signature it is held to is the one it delegates to.
    """
    for klass in engine.__mro__:
        func = klass.__dict__.get(method)
        if func is None:
            continue
        kinds = {p.kind for p in inspect.signature(func).parameters.values()}
        if not kinds & {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}:
            return shape(func)
    raise AssertionError(f"{engine.__name__}.{method} has no explicit signature")


def test_fake_engine_is_an_instance_of_the_protocol() -> None:
    assert isinstance(FakeFaceEngine(), FaceEngineLike)


def test_real_engine_class_provides_the_protocol_methods() -> None:
    # FaceEngine.__init__ loads models, so check the class instead of building one.
    assert issubclass(FaceEngine, FaceEngineLike)


@pytest.mark.parametrize("engine", [FakeFaceEngine, FaceEngine], ids=["fake", "real"])
@pytest.mark.parametrize("method", METHODS)
def test_signatures_match_the_protocol(engine: type, method: str) -> None:
    assert explicit_signature(engine, method) == shape(getattr(FaceEngineLike, method))
