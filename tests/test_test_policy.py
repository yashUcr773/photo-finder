import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from photos_finder.config.settings import AppConfig, load_config
from photos_finder.vision import face_engine
from photos_finder.vision.face_engine import FaceEngine
from tests.helpers.fake_engine import FakeFaceEngine
from tests.helpers.guards import BlockedFaceAnalysis, BlockedNetworkError, RealModelBlockedError
from tests.helpers.media import make_array

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_tc77a_loopback_connections_are_allowed() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        for host in ("127.0.0.1", "localhost"):
            with socket.create_connection((host, port), timeout=5):
                pass
        with socket.socket(socket.AF_INET6) as v6:
            try:
                v6.connect(("::1", port))
            except BlockedNetworkError:
                pytest.fail("the guard blocked ::1")
            except OSError:
                pass  # no IPv6 listener here, but the guard let the attempt through


@pytest.mark.parametrize(
    ("target", "named"),
    [("192.0.2.1", "192.0.2.1"), ("example.com", "example.com")],
)
def test_tc77b_everything_else_is_blocked_immediately(target: str, named: str) -> None:
    with pytest.raises(BlockedNetworkError, match=re.escape(named)):
        socket.create_connection((target, 80), timeout=5)


def test_tc78_building_the_real_engine_hits_the_guard_but_the_fake_does_not() -> None:
    with pytest.raises(RealModelBlockedError):
        FaceEngine(det_size=640)
    with pytest.raises(RealModelBlockedError):
        face_engine.FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
    hits = BlockedFaceAnalysis.constructed

    faces = FakeFaceEngine().detect(make_array("me")[:, :, ::-1].copy())

    assert hits == 2
    assert len(faces) == 1
    assert BlockedFaceAnalysis.constructed == hits


def test_tc79_nothing_resolves_into_the_repository() -> None:
    root = REPO_ROOT.resolve()
    tmp = Path.cwd().resolve()
    assert root not in tmp.parents and tmp != root
    for relative in (Path("config.yaml"), Path("outputs"), Path("reference")):
        assert tmp in relative.resolve().parents
        assert not relative.exists()
    for config in (AppConfig(), load_config(None)):
        for path in (config.output_dir, config.database_path, config.reference_path):
            assert tmp in path.resolve().parents


@pytest.mark.parametrize("value", [None, "0", "", "yes", "true"], ids=repr)
def test_tc81_only_the_exact_value_one_enables_the_real_model_test(value: str | None) -> None:
    env = {k: v for k, v in os.environ.items() if k != "PF_REAL_MODEL"}
    if value is not None:
        env["PF_REAL_MODEL"] = value

    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            "-rs",
            "tests/test_realmodel_smoke.py",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert re.search(r"\b1 skipped\b", output), output
    assert "passed" not in output and "failed" not in output
