import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.vision import face_engine
from tests.helpers.browser import chromium_page, live_server  # noqa: F401
from tests.helpers.cli import CliEnv, cli_state_guard
from tests.helpers.fake_engine import FakeFaceEngine
from tests.helpers.guards import install_model_guard, install_socket_guard
from tests.helpers.scan_env import ScanEnv, build_scan_env, make_config

REPO_ROOT = Path(__file__).resolve().parents[1]


def pytest_configure(config: pytest.Config) -> None:
    for line in (
        "realmodel: builds a real InsightFace model, runs only with PF_REAL_MODEL=1",
        "browser: drives Chromium through Playwright",
        "e2e: end-to-end test",
        "perf: viewer speed budgets (AC-29), tune the thresholds when the runner changes",
    ):
        config.addinivalue_line("markers", line)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "/tests/e2e/" in str(item.path).replace(os.sep, "/"):
            item.add_marker(pytest.mark.e2e)
        if "chromium_page" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.browser)
            item.add_marker(pytest.mark.e2e)


def real_model_enabled(request: pytest.FixtureRequest) -> bool:
    return (
        request.node.get_closest_marker("realmodel") is not None
        and os.environ.get("PF_REAL_MODEL") == "1"
    )


@pytest.fixture(autouse=True)
def _offline_isolation(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-18: cwd in tmp_path, localhost-only sockets, no real face model."""
    monkeypatch.chdir(tmp_path)
    if real_model_enabled(request):
        return
    install_socket_guard(monkeypatch)
    install_model_guard(monkeypatch)


@pytest.fixture
def make_config_for(tmp_path: Path) -> Callable[..., AppConfig]:
    """Factory: AppConfig with absolute tmp_path paths."""

    def factory(**overrides: Any) -> AppConfig:
        return make_config(tmp_path, **overrides)

    return factory


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return make_config(tmp_path)


@pytest.fixture
def make_scan_env(tmp_path: Path) -> Callable[..., ScanEnv]:
    """Factory for scan environments. Pass base=... for a second independent one."""

    def factory(base: Path | None = None, **kwargs: Any) -> ScanEnv:
        return build_scan_env(base or tmp_path, **kwargs)

    return factory


@pytest.fixture
def scanned_env(make_scan_env: Callable[..., ScanEnv]) -> ScanEnv:
    """Matched files a.jpg and b.jpg, scanned with FakeFaceEngine, every_files=1."""
    env = make_scan_env()
    env.scan()
    return env


class FakeDefault:
    """Handle of the patched default engine factory."""

    def __init__(self) -> None:
        self.engine = FakeFaceEngine()
        self.calls = 0


@pytest.fixture
def fake_engine_default(monkeypatch: pytest.MonkeyPatch) -> FakeDefault:
    """Swap scan.default_engine_factory once so the whole CLI uses the fake."""
    state = FakeDefault()

    def factory(config: AppConfig) -> FakeFaceEngine:
        state.calls += 1
        return state.engine

    monkeypatch.setattr("photos_finder.scanner.scan.default_engine_factory", factory)
    return state


class FakeFaceAnalysis:
    """Stands in for insightface FaceAnalysis: exposes prepare and get."""

    instances: list["FakeFaceAnalysis"] = []

    def __init__(self, name: str = "buffalo_l", providers: list[str] | None = None) -> None:
        self.name = name
        self.providers = providers
        self.prepare_calls: list[tuple[int, tuple[int, int]]] = []
        self.faces: list[Any] = []
        self.get_calls = 0
        type(self).instances.append(self)

    def prepare(self, ctx_id: int = -1, det_size: tuple[int, int] = (640, 640)) -> None:
        self.prepare_calls.append((ctx_id, det_size))

    def get(self, image: Any) -> list[Any]:
        self.get_calls += 1
        return list(self.faces)


@pytest.fixture
def fake_face_analysis(monkeypatch: pytest.MonkeyPatch) -> type[FakeFaceAnalysis]:
    FakeFaceAnalysis.instances = []
    monkeypatch.setattr(face_engine, "FaceAnalysis", FakeFaceAnalysis)
    return FakeFaceAnalysis


@pytest.fixture
def cli_env() -> Iterator[CliEnv]:
    """CliRunner whose calls restore logging handlers and cwd."""
    with cli_state_guard():
        yield CliEnv()
