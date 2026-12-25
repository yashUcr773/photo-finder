import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.helpers.cli import CliEnv
from tests.helpers.db_seed import (
    count,
    match_rows,
    matched_paths,
    media_status,
    open_db,
    query,
    seed_identity,
    seed_media,
    thumbs_of,
)
from tests.helpers.html_tools import has_counter
from tests.helpers.media import bump_mtime, write_image, write_junk, write_tiny
from tests.helpers.scan_env import ScanEnv

# resume is an incremental run_scan, so it shares kwargs with the plain scan.
SCAN_KINDS = [
    pytest.param({}, id="scan"),
    pytest.param({"full_scan": True}, id="full-scan"),
    pytest.param({}, id="resume"),
]


def snapshot(env: ScanEnv, name: str) -> tuple[Any, ...]:
    path = env.path(name)
    rows = match_rows(env.config, path)
    return (
        media_status(env.config, path),
        sorted((r["face_index"], round(r["similarity"], 6), r["thumbnail_path"]) for r in rows),
    )


@pytest.mark.parametrize("kwargs", SCAN_KINDS)
def test_tc09_deleted_file_is_pruned_and_survivor_is_intact(
    scanned_env: ScanEnv, kwargs: dict[str, Any]
) -> None:
    before = snapshot(scanned_env, "a.jpg")
    scanned_env.path("b.jpg").unlink()

    counters = scanned_env.scan(**kwargs)

    assert media_status(scanned_env.config, scanned_env.path("b.jpg")) is None
    assert match_rows(scanned_env.config, scanned_env.path("b.jpg")) == []
    assert snapshot(scanned_env, "a.jpg") == before
    assert count(scanned_env.config, "matches") == len(before[1])
    assert counters["pruned"] == 1


@pytest.mark.parametrize("command", [["scan"], ["scan", "--full-scan"], ["resume"]])
def test_tc10_cli_scan_resume_report_pruned(
    scanned_env: ScanEnv, fake_engine_default: Any, cli_env: CliEnv, command: list[str]
) -> None:
    before = snapshot(scanned_env, "a.jpg")
    scanned_env.path("b.jpg").unlink()
    config_path = scanned_env.write_config()

    result = cli_env.invoke([command[0], "--config", str(config_path), *command[1:]])

    assert result.exit_code == 0, result.output
    assert has_counter(result.output, "pruned", 1), result.output
    assert media_status(scanned_env.config, scanned_env.path("b.jpg")) is None
    assert snapshot(scanned_env, "a.jpg")[0] == before[0]
    assert matched_paths(scanned_env.config) == {str(scanned_env.path("a.jpg"))}


@pytest.mark.parametrize("kwargs", SCAN_KINDS)
def test_tc12_rows_outside_every_scan_root_are_kept(
    make_scan_env: Callable[..., ScanEnv], tmp_path: Path, kwargs: dict[str, Any]
) -> None:
    env = make_scan_env(images={})
    elsewhere = tmp_path / "elsewhere"
    x_path = write_image(elsewhere / "x.jpg", "me")
    y_path = elsewhere / "y.jpg"
    z_path = env.root / "z.jpg"
    with open_db(env.config) as db:
        seed_identity(db)
        for path in (x_path, y_path, z_path):
            seed_media(db, path, thumbnails_dir=env.config.thumbnails_dir)

    counters = env.scan(**kwargs)

    with open_db(env.config) as db:
        found = {row["path"] for row in db.search_matches()}
    assert found == {str(x_path), str(y_path)}
    assert media_status(env.config, z_path) is None
    assert counters["pruned"] == 1


def test_tc13_rows_under_a_dropped_scan_path_are_kept(
    make_scan_env: Callable[..., ScanEnv], tmp_path: Path
) -> None:
    folder_a = tmp_path / "photos_a"
    folder_b = tmp_path / "photos_b"
    env = make_scan_env(images={}, scan_paths=[folder_a, folder_b])
    a_file = write_image(folder_a / "a.jpg", "me", seed=1)
    b_files = [write_image(folder_b / f"b{i}.jpg", "me", seed=10 + i) for i in range(2)]
    env.scan()
    b_thumbs = {thumb for path in b_files for thumb in thumbs_of(env.config, path)}
    a_before = thumbs_of(env.config, a_file)
    assert b_thumbs

    env.config = env.config.model_copy(update={"scan_paths": [folder_a]})
    b_files[0].unlink()
    counters = env.scan()

    assert counters["pruned"] == 0
    for path in b_files:
        assert media_status(env.config, path) is not None
        assert match_rows(env.config, path)
    assert all(thumb.exists() for thumb in b_thumbs)
    assert thumbs_of(env.config, a_file) == a_before


def test_tc14_containment_respects_the_path_separator(
    make_scan_env: Callable[..., ScanEnv], tmp_path: Path
) -> None:
    env = make_scan_env(images={})
    paths = [
        env.root / "x.jpg",
        tmp_path / "photos2" / "x.jpg",
        tmp_path / "photos_old" / "y.jpg",
    ]
    with open_db(env.config) as db:
        seed_identity(db)
        for path in paths:
            seed_media(db, path)

    counters = env.scan()

    assert media_status(env.config, paths[0]) is None
    assert media_status(env.config, paths[1]) is not None
    assert media_status(env.config, paths[2]) is not None
    assert counters["pruned"] == 1


def test_tc15_missing_scan_root_prunes_every_row_under_it(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"good.jpg": "me"})
    write_tiny(env.root / "tiny.jpg")
    write_junk(env.root / "corrupt.jpg")
    env.scan()
    statuses = {
        media_status(env.config, env.root / name)
        for name in ("good.jpg", "tiny.jpg", "corrupt.jpg")
    }
    assert statuses & {"processed", "matched"} and "skipped" in statuses and "failed" in statuses
    rows_before = count(env.config, "media")
    shutil.rmtree(env.root)

    counters = env.scan()

    assert counters["pruned"] == rows_before
    assert count(env.config, "media") == 0
    assert count(env.config, "matches") == 0
    assert list(env.config.thumbnails_dir.glob("*")) == []


def test_tc16_overlapping_roots_prune_a_path_once(
    make_scan_env: Callable[..., ScanEnv], tmp_path: Path
) -> None:
    root = tmp_path / "photos"
    env = make_scan_env(images={}, scan_paths=[root, root / "sub"])
    a_file = write_image(root / "a.jpg", "me", seed=1)
    b_file = write_image(root / "sub" / "b.jpg", "me", seed=2)
    env.scan()
    b_file.unlink()

    counters = env.scan()

    assert counters["pruned"] == 1
    assert media_status(env.config, b_file) is None
    assert media_status(env.config, a_file) is not None
    assert match_rows(env.config, a_file)


def test_tc17a_nothing_left_to_prune_reports_zero(scanned_env: ScanEnv) -> None:
    scanned_env.path("b.jpg").unlink()
    scanned_env.scan()
    before = snapshot(scanned_env, "a.jpg")

    for _ in range(2):
        counters = scanned_env.scan()
        assert "pruned" in counters
        assert counters["pruned"] == 0

    assert snapshot(scanned_env, "a.jpg") == before


def test_tc17b_cli_output_shows_pruned_zero(
    scanned_env: ScanEnv, fake_engine_default: Any, cli_env: CliEnv
) -> None:
    result = cli_env.run("scan", scanned_env.write_config())

    assert result.exit_code == 0, result.output
    assert has_counter(result.output, "pruned", 0), result.output


def test_tc18_unusual_names_prune_exactly_the_deleted_files(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={})
    odd = env.add_image("café résumé 日本 & <b>.jpg", "me", seed=1)
    spaced = env.add_image("a b.jpg", "me", seed=2)
    survivor = env.add_image("a_b%c.jpg", "me", seed=3)
    env.scan()
    odd.unlink()
    spaced.unlink()

    counters = env.scan()

    assert counters["pruned"] == 2
    assert media_status(env.config, odd) is None
    assert media_status(env.config, spaced) is None
    assert media_status(env.config, survivor) is not None
    assert match_rows(env.config, survivor)


def test_tc19_missing_thumbnail_does_not_break_pruning(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={})
    gone = env.root / "gone.jpg"
    with open_db(env.config) as db:
        seed_identity(db)
        seed_media(db, gone, thumbnails_dir=env.config.thumbnails_dir, thumbnail_files=False)

    counters = env.scan()

    assert counters["pruned"] == 1
    assert media_status(env.config, gone) is None


def test_tc21_one_rescan_keeps_rows_matches_and_thumbnails_consistent(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"b.jpg": "me", "c.jpg": "me", "d.jpg": ["me", "me"], "e.jpg": "me"})
    env.scan()
    assert len(match_rows(env.config, env.path("d.jpg"))) == 2

    env.path("b.jpg").unlink()
    write_tiny(env.path("c.jpg"), 100)
    bump_mtime(env.path("c.jpg"))
    write_image(env.path("d.jpg"), "me", seed=77)
    bump_mtime(env.path("d.jpg"))
    e_before = [
        (r["face_index"], r["thumbnail_path"]) for r in match_rows(env.config, env.path("e.jpg"))
    ]

    counters = env.scan()

    assert counters["pruned"] == 1
    assert media_status(env.config, env.path("b.jpg")) is None
    assert media_status(env.config, env.path("c.jpg")) == "skipped"
    assert match_rows(env.config, env.path("c.jpg")) == []
    assert {r["face_index"] for r in match_rows(env.config, env.path("d.jpg"))} == {0}
    assert [
        (r["face_index"], r["thumbnail_path"]) for r in match_rows(env.config, env.path("e.jpg"))
    ] == e_before
    referenced = [
        r["thumbnail_path"] for r in query(env.config, "SELECT thumbnail_path FROM matches")
    ]
    on_disk = sorted(str(p) for p in env.config.thumbnails_dir.glob("*"))
    assert sorted(referenced) == on_disk
    assert len(referenced) == len(set(referenced))
