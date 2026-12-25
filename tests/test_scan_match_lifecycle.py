import os
from collections.abc import Callable
from pathlib import Path

import pytest

from photos_finder.scanner import scan
from tests.helpers.db_seed import (
    OK_STATUSES,
    count,
    match_rows,
    media_status,
    open_db,
    query,
    thumbs_of,
)
from tests.helpers.html_tools import parse_page
from tests.helpers.media import (
    bump_mtime,
    write_image,
    write_junk,
    write_tiny,
)
from tests.helpers.scan_env import ScanEnv
from tests.helpers.web import listed_in_report, web_page


def search_paths(env: ScanEnv) -> set[str]:
    with open_db(env.config) as db:
        return {row["path"] for row in db.search_matches(limit=100000)}


def shrink(path: Path, size: int = 100) -> None:
    write_tiny(path, size)
    bump_mtime(path)


def test_tc22_truncated_file_loses_matches_and_thumbnails(scanned_env: ScanEnv) -> None:
    target = scanned_env.path("a.jpg")
    old_thumbs = thumbs_of(scanned_env.config, target)
    assert old_thumbs and all(t.exists() for t in old_thumbs)
    media_total = count(scanned_env.config, "media")
    shrink(target)

    scanned_env.scan()

    assert media_status(scanned_env.config, target) == "skipped"
    assert match_rows(scanned_env.config, target) == []
    assert not any(t.exists() for t in old_thumbs)
    assert str(target) not in search_paths(scanned_env)
    assert listed_in_report(scanned_env.config, target) == {"md": False, "html": False}
    assert count(scanned_env.config, "media") == media_total


def test_tc23_the_256_byte_floor_is_exact(make_scan_env: Callable[..., ScanEnv]) -> None:
    env = make_scan_env(images={"z0.jpg": "me", "z255.jpg": "me", "z256.jpg": "me"})
    env.scan()
    old = {name: thumbs_of(env.config, env.path(name)) for name in ("z0.jpg", "z255.jpg")}
    assert all(old.values())
    for name, size in (("z0.jpg", 0), ("z255.jpg", 255), ("z256.jpg", 256)):
        shrink(env.path(name), size)
        assert env.path(name).stat().st_size == size

    counters = env.scan()

    assert counters["skipped_too_small"] == 2
    for name in ("z0.jpg", "z255.jpg"):
        assert media_status(env.config, env.path(name)) == "skipped"
        assert match_rows(env.config, env.path(name)) == []
        assert not any(t.exists() for t in old[name])
    assert media_status(env.config, env.path("z256.jpg")) in {"failed", "processed"}


def test_tc24_truncated_video_keeps_its_type_and_loses_matches(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={}, videos={"clip.avi": "me"})
    env.scan()
    clip = env.path("clip.avi")
    old_thumbs = thumbs_of(env.config, clip)
    assert old_thumbs
    shrink(clip)

    env.scan()

    row = query(
        env.config, "SELECT media_type, scan_status FROM media WHERE path = ?", (str(clip),)
    )[0]
    assert (row["media_type"], row["scan_status"]) == ("video", "skipped")
    assert match_rows(env.config, clip) == []
    assert not any(t.exists() for t in old_thumbs)


def test_tc25_thumbnail_already_deleted_by_hand_is_tolerated(scanned_env: ScanEnv) -> None:
    target = scanned_env.path("a.jpg")
    for thumb in thumbs_of(scanned_env.config, target):
        thumb.unlink()
    shrink(target)

    scanned_env.scan()

    assert media_status(scanned_env.config, target) == "skipped"
    assert match_rows(scanned_env.config, target) == []


def test_tc26a_corrupt_content_turns_a_matched_file_into_a_failure(
    scanned_env: ScanEnv,
) -> None:
    target = scanned_env.path("a.jpg")
    old_thumbs = thumbs_of(scanned_env.config, target)
    write_junk(target, 2048)
    bump_mtime(target)

    counters = scanned_env.scan()

    assert media_status(scanned_env.config, target) == "failed"
    assert match_rows(scanned_env.config, target) == []
    assert not any(t.exists() for t in old_thumbs)
    errors = query(scanned_env.config, "SELECT stage FROM errors WHERE path = ?", (str(target),))
    assert [row["stage"] for row in errors] == ["process"]
    assert str(target) not in search_paths(scanned_env)
    assert listed_in_report(scanned_env.config, target) == {"md": False, "html": False}
    assert counters["failed"] == 1


def test_tc26b_failed_file_is_absent_from_the_web_page(scanned_env: ScanEnv) -> None:
    target = scanned_env.path("a.jpg")
    write_junk(target, 2048)
    bump_mtime(target)
    scanned_env.scan()

    paths = parse_page(web_page(scanned_env.config)).card_paths()

    assert str(target).lower() not in paths
    assert str(scanned_env.path("b.jpg")).lower() in paths


def test_tc27_stat_failure_removes_matches_and_records_a_stat_error(
    scanned_env: ScanEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = scanned_env.path("a.jpg")
    other_before = len(match_rows(scanned_env.config, scanned_env.path("b.jpg")))
    old_thumbs = thumbs_of(scanned_env.config, target)
    real_stat = scan.stat_path

    def flaky(path: Path, **kwargs: bool) -> object:
        if Path(path) == target:
            raise OSError("simulated stat failure")
        return real_stat(path, **kwargs)

    monkeypatch.setattr("photos_finder.scanner.scan.stat_path", flaky)

    counters = scanned_env.scan()

    row = query(
        scanned_env.config, "SELECT scan_status, error FROM media WHERE path = ?", (str(target),)
    )[0]
    assert row["scan_status"] == "failed"
    assert row["error"]
    errors = query(scanned_env.config, "SELECT stage FROM errors WHERE path = ?", (str(target),))
    assert [e["stage"] for e in errors] == ["stat"]
    assert match_rows(scanned_env.config, target) == []
    assert not any(t.exists() for t in old_thumbs)
    assert len(match_rows(scanned_env.config, scanned_env.path("b.jpg"))) == other_before
    assert counters["seen"] == 2


def test_tc28_a_file_that_stays_corrupt_is_retried_every_scan(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"a.jpg": "me"})
    bad = write_junk(env.root / "bad.jpg", 2048)
    env.scan()

    for round_number in (2, 3):
        counters = env.scan()
        assert counters["processed"] == 1
        assert counters["failed"] == 1
        errors = query(env.config, "SELECT id FROM errors WHERE path = ?", (str(bad),))
        assert len(errors) == round_number
        assert match_rows(env.config, bad) == []
        assert media_status(env.config, bad) == "failed"


def test_tc29_a_repaired_file_gets_matches_and_thumbnails_again(scanned_env: ScanEnv) -> None:
    target = scanned_env.path("a.jpg")
    write_junk(target, 2048)
    bump_mtime(target)
    scanned_env.scan()
    assert media_status(scanned_env.config, target) == "failed"
    write_image(target, "me", seed=4242)
    bump_mtime(target, 2000)

    scanned_env.scan()

    assert media_status(scanned_env.config, target) in OK_STATUSES
    rows = match_rows(scanned_env.config, target)
    assert rows
    assert all(Path(r["thumbnail_path"]).exists() for r in rows)


@pytest.mark.parametrize("full_scan", [False, True], ids=["incremental", "full-scan"])
def test_tc32_rewritten_thumbnails_survive_the_replacement(
    scanned_env: ScanEnv, full_scan: bool
) -> None:
    target = scanned_env.path("a.jpg")
    old_thumbs = thumbs_of(scanned_env.config, target)
    for thumb in old_thumbs:
        os.utime(thumb, (1_000_000_000, 1_000_000_000))
    bump_mtime(target)

    scanned_env.scan(full_scan=full_scan)

    new_thumbs = thumbs_of(scanned_env.config, target)
    assert new_thumbs == old_thumbs
    for thumb in new_thumbs:
        assert thumb.exists()
        assert thumb.stat().st_mtime > 1_000_000_100


def test_tc33_faces_that_disappeared_lose_only_their_thumbnails(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"two.jpg": ["me", "me"], "other.jpg": "me"})
    env.scan()
    two = env.path("two.jpg")
    first, second = sorted(thumbs_of(env.config, two), key=lambda p: p.name)
    other_thumbs = thumbs_of(env.config, env.path("other.jpg"))
    assert first.name.endswith("_0.jpg") and second.name.endswith("_1.jpg")
    write_image(two, "me", seed=99)
    bump_mtime(two)

    env.scan()

    assert first.exists()
    assert not second.exists()
    assert thumbs_of(env.config, two) == {first}
    assert all(t.exists() for t in other_thumbs)


def test_tc38_only_the_truncated_file_loses_its_matches(
    make_scan_env: Callable[..., ScanEnv],
) -> None:
    env = make_scan_env(images={"a.jpg": "me", "b.jpg": "me", "c.jpg": "me"})
    env.scan()
    kept = {name: thumbs_of(env.config, env.path(name)) for name in ("a.jpg", "b.jpg")}
    gone = thumbs_of(env.config, env.path("c.jpg"))
    shrink(env.path("c.jpg"))

    env.scan()

    for name, thumbs in kept.items():
        assert thumbs_of(env.config, env.path(name)) == thumbs
        assert all(t.exists() for t in thumbs)
    assert match_rows(env.config, env.path("c.jpg")) == []
    assert not any(t.exists() for t in gone)
    assert search_paths(env) == {str(env.path("a.jpg")), str(env.path("b.jpg"))}
