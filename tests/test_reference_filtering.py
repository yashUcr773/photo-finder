import logging
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import embedding_from_blob
from photos_finder.scanner.scan import prepare_identity
from photos_finder.vision import face_engine
from tests.helpers.cli import CliEnv, write_config_file
from tests.helpers.db_seed import count, media_status, open_db
from tests.helpers.fake_engine import FakeFaceEngine
from tests.helpers.html_tools import squash
from tests.helpers.media import make_array, write_image
from tests.helpers.scan_env import ScanEnv

JUNK_NAMES = [".DS_Store", "Thumbs.db", "notes.txt", "README"]


def write_junk_reference(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in JUNK_NAMES:
        (directory / name).write_bytes(b"not an image" * 40)
    write_image(directory / ".hidden.jpg", "other", seed=5)
    (directory / "empty_folder").mkdir()


def write_reference_state(directory: Path, state: str) -> None:
    if state == "junk-only":
        write_junk_reference(directory)
    elif state == "empty":
        directory.mkdir(parents=True, exist_ok=True)
    else:
        assert state == "missing"
        assert not directory.exists()


def record_loads(monkeypatch: pytest.MonkeyPatch, replacement: Any = None) -> list[Path]:
    loaded: list[Path] = []
    original = face_engine.load_image_bgr

    def spy(path: Path) -> np.ndarray:
        loaded.append(path)
        return replacement() if replacement is not None else original(path)

    monkeypatch.setattr(face_engine, "load_image_bgr", spy)
    return loaded


def test_tc39_only_valid_reference_images_are_used(
    make_config_for: Callable[..., AppConfig], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_config_for()
    ref = config.reference_path
    valid = [write_image(ref / "me1.JPG", "me", seed=1), write_image(ref / "me2.jpg", "me", seed=2)]
    write_junk_reference(ref)
    write_image(ref / "sub" / "valid.jpg", "other2", seed=3)
    (ref / "album.jpg").mkdir()
    engine = FakeFaceEngine()
    loaded = record_loads(monkeypatch)

    with open_db(config) as db:
        identity_id = prepare_identity(config, db, engine_factory=lambda cfg: engine)  # type: ignore[call-arg]
        row = db.get_identity("primary")

    assert set(loaded) == set(valid)
    assert row is not None
    assert row["id"] == identity_id
    assert embedding_from_blob(row["embedding"]).tolist() == pytest.approx([1.0, 0, 0, 0])
    assert {p.name for p in config.reference_store_path.iterdir()} == {"me1.JPG", "me2.jpg"}


def test_tc40_extensions_are_lower_cased_and_include_raw(
    make_config_for: Callable[..., AppConfig], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_config_for()
    ref = config.reference_path
    ref.mkdir(parents=True)
    wanted = ["me.JPG", "me2.HEIC", "me3.CR2"]
    for name in [*wanted, "notes.txt"]:
        (ref / name).write_bytes(b"placeholder" * 40)
    loaded = record_loads(monkeypatch, replacement=lambda: make_array("me")[:, :, ::-1].copy())
    engine = FakeFaceEngine()

    with open_db(config) as db:
        prepare_identity(config, db, engine_factory=lambda cfg: engine)  # type: ignore[call-arg]

    assert {path.name for path in loaded} == set(wanted)


@pytest.mark.parametrize("state", ["junk-only", "empty", "missing"])
def test_tc41_no_usable_reference_raises_the_br003_error(
    make_config_for: Callable[..., AppConfig], state: str
) -> None:
    config = make_config_for()
    write_reference_state(config.reference_path, state)
    engine = FakeFaceEngine()

    with open_db(config) as db, pytest.raises(ValueError) as caught:
        prepare_identity(config, db, engine_factory=lambda cfg: engine)  # type: ignore[call-arg]

    assert str(caught.value) == f"No reference images found in {config.reference_path}"
    stored = (
        list(config.reference_store_path.rglob("*")) if config.reference_store_path.exists() else []
    )
    assert [p for p in stored if p.is_file()] == []
    assert count(config, "identities") == 0


@pytest.mark.parametrize("command", ["scan", "reindex", "resume"])
@pytest.mark.parametrize("state", ["junk-only", "empty", "missing"])
def test_tc42_cli_reports_missing_reference_images_and_exits_1(
    make_config_for: Callable[..., AppConfig],
    fake_engine_default: Any,
    cli_env: CliEnv,
    command: str,
    state: str,
) -> None:
    config = make_config_for()
    write_reference_state(config.reference_path, state)
    config_path = write_config_file(config, config.output_dir.parent / "config.yaml")
    handlers_before = list(logging.getLogger().handlers)

    result = cli_env.run(command, config_path)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), repr(result.exception)
    assert squash(f"No reference images found in {config.reference_path}") in squash(result.output)
    assert count(config, "media") == 0
    assert count(config, "identities") == 0
    assert logging.getLogger().handlers == handlers_before


def test_tc43_stored_identity_is_not_rebuilt_when_junk_is_added(
    scanned_env: ScanEnv, fake_engine_default: Any, cli_env: CliEnv
) -> None:
    ref = scanned_env.config.reference_path
    (ref / ".DS_Store").write_bytes(b"junk" * 80)
    (ref / "notes.txt").write_text("hello")

    result = cli_env.run("scan", scanned_env.write_config())

    assert result.exit_code == 0, result.output
    assert fake_engine_default.engine.build_calls == 0


def test_tc20_failed_reference_setup_leaves_the_database_untouched(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> None:
    env = make_scan_env(images={})
    shutil.rmtree(env.config.reference_path)
    env.config.reference_path.mkdir()
    (env.config.reference_path / ".DS_Store").write_bytes(b"junk" * 80)
    gone = env.root / "gone.jpg"
    with open_db(env.config) as db:
        db.upsert_media(
            path=gone,
            inode=1,
            device=1,
            size=2048,
            modified_time=1.0,
            media_type="image",
            status="processed",
        )

    result = cli_env.run("scan", env.write_config())

    assert result.exit_code == 1
    assert squash(f"No reference images found in {env.config.reference_path}") in squash(
        result.output
    )
    assert media_status(env.config, gone) == "processed"
    assert count(env.config, "identities") == 0
