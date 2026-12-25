import logging
import os
from pathlib import Path

import pytest

from photos_finder.scanner import scan
from tests.helpers.db_seed import count, media_status, query
from tests.helpers.scan_env import build_scan_env


def vanish_during_scan(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    """The walk lists `target`, but it is gone by the time the scanner stats it."""
    real_stat = scan.stat_path

    def stat_path(path: Path, **kwargs: bool) -> object:
        if Path(path) == target:
            raise FileNotFoundError(2, "No such file or directory")
        return real_stat(path, **kwargs)

    monkeypatch.setattr(scan, "stat_path", stat_path)


def test_vanished_counter_reconciles_with_seen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = build_scan_env(tmp_path, {"a.jpg": "me", "b.jpg": "me", "c.jpg": "me"})
    (env.root / "tiny.jpg").write_bytes(b"x")
    vanish_during_scan(monkeypatch, env.path("b.jpg"))

    counters = env.scan()

    assert counters["vanished"] == 1
    assert counters["skipped"] == 1
    assert counters["processed"] == 2
    assert counters["seen"] == 4
    assert counters["seen"] == (
        counters["processed"] + counters["skipped"] + counters["failed"] + counters["vanished"]
    )
    assert media_status(env.config, env.path("b.jpg")) is None
    assert count(env.config, "errors") == 0


def test_vanished_scan_root_is_counted_not_failed(tmp_path: Path) -> None:
    env = build_scan_env(tmp_path, {})
    env.root.rmdir()

    counters = env.scan()

    assert counters["vanished"] == 1
    assert counters["failed"] == 0
    assert counters["seen"] == 1
    assert count(env.config, "media") == 0


def test_vanished_path_logs_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    env = build_scan_env(tmp_path, {"a.jpg": "me", "b.jpg": "me"})
    vanish_during_scan(monkeypatch, env.path("b.jpg"))

    with caplog.at_level(logging.WARNING, logger=scan.LOGGER.name):
        env.scan()

    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert f"Skipping vanished path {env.path('b.jpg')}" in messages


def test_dangling_symlink_is_vanished_with_no_rows(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    env = build_scan_env(tmp_path, {"a.jpg": "me"})
    link = env.root / "dangling.jpg"
    os.symlink(env.root / "missing-target.jpg", link)

    with caplog.at_level(logging.WARNING, logger=scan.LOGGER.name):
        counters = env.scan()

    assert counters["vanished"] == 1
    assert counters["failed"] == 0
    assert counters["seen"] == 2
    assert counters["pruned"] == 0
    assert media_status(env.config, link) is None
    assert query(env.config, "SELECT stage FROM errors WHERE path = ?", (str(link),)) == []
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert f"Skipping broken symlink {link}" in messages

    again = env.scan()
    assert again["pruned"] == 0
    assert again["vanished"] == 1
    assert count(env.config, "errors") == 0


def test_matched_file_replaced_by_dangling_symlink_is_pruned(tmp_path: Path) -> None:
    env = build_scan_env(tmp_path, {"a.jpg": "me", "b.jpg": "me"})
    assert env.scan()["processed"] == 2
    assert media_status(env.config, env.path("b.jpg")) == "matched"

    env.path("b.jpg").unlink()
    os.symlink(env.root / "missing-target.jpg", env.path("b.jpg"))
    counters = env.scan()

    assert counters["vanished"] == 1
    assert counters["failed"] == 0
    assert counters["pruned"] == 1
    assert media_status(env.config, env.path("b.jpg")) is None
    assert media_status(env.config, env.path("a.jpg")) == "matched"
    assert env.scan()["pruned"] == 0


def test_dangling_directory_symlink_whose_target_returns_leaves_no_stale_row(
    tmp_path: Path,
) -> None:
    env = build_scan_env(tmp_path, {"a.jpg": "me"})
    target = tmp_path / "external"
    link = env.root / "External"
    os.symlink(target, link)

    first = env.scan()
    assert first["vanished"] == 1
    assert media_status(env.config, link) is None

    target.mkdir()
    second = env.scan()

    assert second["failed"] == 0
    assert media_status(env.config, link) is None
    assert query(env.config, "SELECT path FROM media WHERE scan_status = 'failed'") == []
    assert count(env.config, "errors") == 0
    assert count(env.config, "media") == 1
