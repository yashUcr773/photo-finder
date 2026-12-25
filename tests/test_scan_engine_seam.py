import inspect
from collections.abc import Callable
from typing import Any

import pytest

from photos_finder.config.settings import AppConfig, FaceDetectionConfig
from photos_finder.database.db import embedding_from_blob
from photos_finder.scanner import scan
from photos_finder.scanner.scan import prepare_identity, run_scan
from photos_finder.vision import face_engine
from tests.helpers.cli import CliEnv
from tests.helpers.db_seed import count, media_status, open_db, query
from tests.helpers.fake_engine import FakeFaceEngine
from tests.helpers.html_tools import squash
from tests.helpers.media import write_junk
from tests.helpers.scan_env import ScanEnv


def forbid_real_engine(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Make the real FaceEngine and FaceAnalysis explode; return a list of hits."""
    hits: list[str] = []

    def boom(*args: Any, **kwargs: Any) -> None:
        hits.append("constructed")
        raise AssertionError("real engine must not be built when engine_factory is given")

    monkeypatch.setattr(scan, "FaceEngine", boom)
    monkeypatch.setattr(face_engine, "FaceAnalysis", boom)
    return hits


def test_tc01_run_scan_takes_its_engine_from_the_factory(
    make_scan_env: Callable[..., ScanEnv], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_scan_env(images={"one.jpg": "me"})
    hits = forbid_real_engine(monkeypatch)
    configs: list[AppConfig] = []

    def factory(config: AppConfig) -> FakeFaceEngine:
        configs.append(config)
        return env.engine

    counters = run_scan(env.config, engine_factory=factory)  # type: ignore[call-arg]

    assert configs
    assert all(received is env.config for received in configs)
    assert counters["processed"] == 1
    assert hits == []


def test_tc02_prepare_identity_uses_the_factory_engine(
    make_scan_env: Callable[..., ScanEnv], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_scan_env(images={})
    hits = forbid_real_engine(monkeypatch)

    with open_db(env.config) as db:
        identity_id = prepare_identity(env.config, db, engine_factory=env.factory)  # type: ignore[call-arg]
        row = db.get_identity("primary")

    assert isinstance(identity_id, int)
    assert row is not None
    assert row["id"] == identity_id
    assert embedding_from_blob(row["embedding"]).tolist() == pytest.approx([1.0, 0, 0, 0])
    assert env.engine.detect_calls >= 1
    assert hits == []


def test_tc03_factory_failure_propagates_and_writes_nothing(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env()

    def factory(config: AppConfig) -> FakeFaceEngine:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        run_scan(env.config, engine_factory=factory)  # type: ignore[call-arg]

    assert count(env.config, "media") == 0
    assert count(env.config, "matches") == 0
    assert count(env.config, "identities") == 0


def test_tc04_detector_failure_on_one_file_is_recorded_not_fatal(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"good1.jpg": "me", "bad.jpg": "boom", "good2.jpg": "me"})

    counters = env.scan()

    assert media_status(env.config, env.path("bad.jpg")) == "failed"
    errors = query(
        env.config, "SELECT stage FROM errors WHERE path = ?", (str(env.path("bad.jpg")),)
    )
    assert [row["stage"] for row in errors] == ["process"]
    for name in ("good1.jpg", "good2.jpg"):
        assert media_status(env.config, env.path(name)) in {"processed", "matched"}
    assert counters["failed"] == 1
    assert counters["processed"] == 3


def test_tc05_default_factory_builds_face_engine_with_configured_det_size(
    make_config_for: Callable[..., AppConfig], monkeypatch: pytest.MonkeyPatch
) -> None:
    class Recording:
        instances: list["Recording"] = []

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.args = args
            self.kwargs = kwargs
            Recording.instances.append(self)

    monkeypatch.setattr(scan, "FaceEngine", Recording)
    config = make_config_for(face_detection=FaceDetectionConfig(det_size=1024))

    engine = scan.default_engine_factory(config)  # type: ignore[attr-defined]

    assert len(Recording.instances) == 1
    assert engine is Recording.instances[0]
    assert engine.kwargs == {"det_size": 1024}
    assert engine.args == ()


def test_tc06a_default_factory_is_resolved_at_call_time(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any
) -> None:
    env = make_scan_env(images={"one.jpg": "me"})

    counters = run_scan(env.config)
    with open_db(env.config) as db:
        identity_id = prepare_identity(env.config, db)

    assert counters["processed"] == 1
    assert isinstance(identity_id, int)
    assert fake_engine_default.calls >= 2
    assert fake_engine_default.engine.detect_calls >= 1


def test_tc06b_unpatched_default_factory_hits_the_model_guard(
    make_config_for: Callable[..., AppConfig],
) -> None:
    with pytest.raises(RuntimeError, match="real face model blocked"):
        scan.default_engine_factory(make_config_for())  # type: ignore[attr-defined]


def test_tc07_cli_scan_resume_reindex_all_use_the_default_factory(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> None:
    env = make_scan_env(images={"one.jpg": "me"})
    config_path = env.write_config()

    seen = 0
    for command in ("scan", "resume", "reindex"):
        result = cli_env.run(command, config_path)
        assert result.exit_code == 0, result.output
        assert fake_engine_default.calls > seen, command
        seen = fake_engine_default.calls


def test_tc08a_existing_call_forms_and_signatures_stay_compatible(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any
) -> None:
    env = make_scan_env(images={"one.jpg": "me"})

    for function in (run_scan, prepare_identity):
        parameter = inspect.signature(function).parameters["engine_factory"]
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is None

    run_scan(env.config)
    run_scan(env.config, full_scan=True, identity_name="x")
    with open_db(env.config) as db:
        prepare_identity(env.config, db, "name")
        assert db.get_identity("x") is not None
        assert db.get_identity("name") is not None


def test_tc08b_benchmark_still_hashes_files(
    make_scan_env: Callable[..., ScanEnv], cli_env: CliEnv
) -> None:
    env = make_scan_env(images={"one.jpg": "me", "two.jpg": "other"})
    write_junk(env.root / "skipme.txt")

    result = cli_env.run("benchmark", env.write_config())

    assert result.exit_code == 0, result.output
    assert "Hashed2files" in squash(result.output)
