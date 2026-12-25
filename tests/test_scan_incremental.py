from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from photos_finder.config.settings import CheckpointConfig
from tests.helpers.cli import CliEnv
from tests.helpers.db_seed import count, matched_paths, query
from tests.helpers.fake_engine import file_key
from tests.helpers.html_tools import counter_value
from tests.helpers.media import bump_mtime, write_junk, write_tiny
from tests.helpers.scan_env import ScanEnv

NAMES = {f"img{i}.jpg": "me" for i in range(5)}


def rows_by_path(env: ScanEnv) -> dict[str, tuple[Any, ...]]:
    rows = query(
        env.config,
        "SELECT path, inode, size, modified_time, hash, scan_status, scanned_at FROM media",
    )
    return {r["path"]: tuple(r) for r in rows}


def cli_counters(cli_env: CliEnv, command: str, config_path: Path) -> dict[str, int]:
    result = cli_env.run(command, config_path)
    assert result.exit_code == 0, result.output
    return {
        key: counter_value(result.output, key)
        for key in ("processed", "skipped", "skipped_too_small")
    }


@pytest.mark.parametrize("command", ["resume", "scan"])
def test_tc66_unchanged_files_are_not_reprocessed(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv, command: str
) -> None:
    env = make_scan_env(images=NAMES)
    config_path = env.write_config()
    assert cli_env.run("scan", config_path).exit_code == 0
    calls_before = fake_engine_default.engine.detect_calls

    counters = cli_counters(cli_env, command, config_path)

    assert counters["processed"] == 0
    assert counters["skipped"] == len(NAMES)
    assert fake_engine_default.engine.detect_calls == calls_before


@pytest.mark.parametrize("command", ["resume", "scan"])
def test_tc67_only_the_touched_file_is_reprocessed(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv, command: str
) -> None:
    env = make_scan_env(images=NAMES)
    config_path = env.write_config()
    assert cli_env.run("scan", config_path).exit_code == 0
    touched = env.path("img2.jpg")
    expected_key = file_key(touched)
    before = rows_by_path(env)
    fake_engine_default.engine.seen_keys.clear()
    bump_mtime(touched)

    first = cli_counters(cli_env, command, config_path)
    second = cli_counters(cli_env, "resume", config_path)

    assert first["processed"] == 1
    assert first["skipped"] == len(NAMES) - 1
    assert fake_engine_default.engine.seen_keys == [expected_key]
    assert second["processed"] == 0
    after = rows_by_path(env)
    for path, row in before.items():
        if path != str(touched):
            assert after[path] == row


def test_tc68_full_scan_reprocesses_every_valid_file_each_time(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> None:
    env = make_scan_env(images={"a.jpg": "me", "b.jpg": "me", "c.jpg": "me", "d.jpg": "other"})
    write_junk(env.root / "corrupt.jpg", 2048)
    write_tiny(env.root / "tiny.jpg")
    config_path = env.write_config()
    assert cli_env.run("scan", config_path).exit_code == 0
    valid_keys = {file_key(env.path(name)) for name in ("a.jpg", "b.jpg", "c.jpg", "d.jpg")}
    matches_after_first = matched_paths(env.config)
    fake_engine_default.engine.seen_keys.clear()

    outcomes = []
    for _ in range(2):
        result = cli_env.run("scan", config_path, "--full-scan")
        assert result.exit_code == 0, result.output
        outcomes.append(
            (
                counter_value(result.output, "processed"),
                counter_value(result.output, "skipped_too_small"),
                matched_paths(env.config),
            )
        )

    assert outcomes[0] == outcomes[1]
    assert outcomes[0][0] == 5
    assert outcomes[0][1] == 1
    assert outcomes[0][2] == matches_after_first
    seen = fake_engine_default.engine.seen_keys
    assert set(seen) == valid_keys
    assert len(seen) == 2 * len(valid_keys)


@pytest.mark.parametrize(
    ("every_files", "expected"), [(1, 3), (3, 1)], ids=["every-file", "every-third-file"]
)
def test_tc69a_checkpoint_rows_follow_the_configured_cadence(
    make_scan_env: Callable[..., ScanEnv], every_files: int, expected: int
) -> None:
    env = make_scan_env(
        images={"a.jpg": "me", "b.jpg": "other", "c.jpg": "none"},
        checkpoint=CheckpointConfig(every_files=every_files, every_seconds=10**9),
    )

    env.scan()

    assert count(env.config, "checkpoints") == expected


def test_tc69b_an_unchanged_resume_writes_no_checkpoint(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"a.jpg": "me", "b.jpg": "other"})
    env.scan()
    before = count(env.config, "checkpoints")

    env.scan()

    assert before == 2
    assert count(env.config, "checkpoints") == before
