import hashlib
import os
from pathlib import Path

import pytest

from photos_finder.utils.files import human_size, iter_media_files, sha256_file, stat_path
from photos_finder.vision.hashing import perceptual_hashes
from tests.helpers.media import write_image, write_junk

EXTENSIONS = {".jpg", ".png", ".avi"}


def walk(roots: list[Path], ignore: list[Path] | None = None) -> set[Path]:
    return set(
        iter_media_files(
            roots, EXTENSIONS, ignore or [], follow_symlinks=True, skip_network_mounts=False
        )
    )


def test_tc85_identical_images_have_equal_perceptual_hashes(tmp_path: Path) -> None:
    first = write_image(tmp_path / "a.png", "me", seed=1)
    second = write_image(tmp_path / "b.png", "me", seed=1)

    hashes = perceptual_hashes(first)

    assert hashes == perceptual_hashes(second)
    assert all(isinstance(value, str) and value for value in hashes.values())
    assert set(hashes) == {"phash", "ahash", "dhash"}


@pytest.mark.parametrize("kind", ["junk", "empty", "missing"])
def test_tc85_non_images_give_none_hashes_without_raising(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "x.jpg"
    if kind == "junk":
        write_junk(path)
    elif kind == "empty":
        path.write_bytes(b"")

    assert perceptual_hashes(path) == {"phash": None, "ahash": None, "dhash": None}


def test_tc85_sha256_matches_hashlib_and_the_empty_digest(tmp_path: Path) -> None:
    empty = tmp_path / "empty.bin"
    empty.write_bytes(b"")
    data = tmp_path / "data.bin"
    data.write_bytes(b"abc" * 1000)

    assert sha256_file(empty) == hashlib.sha256(b"").hexdigest()
    assert sha256_file(empty) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert sha256_file(data, chunk_size=7) == hashlib.sha256(b"abc" * 1000).hexdigest()


def test_tc85_stat_path_reports_size_and_mtime(tmp_path: Path) -> None:
    path = tmp_path / "f.bin"
    path.write_bytes(b"12345")
    os.utime(path, (1_000_000, 1_000_000))

    identity = stat_path(path)

    assert identity.size == 5
    assert identity.modified_time == 1_000_000
    assert identity.path == path
    assert identity.inode == path.stat().st_ino


@pytest.mark.parametrize(
    ("size", "text"),
    [(0, "0.0 B"), (1023, "1023.0 B"), (1024, "1.0 KB"), (1048576, "1.0 MB"), (1536, "1.5 KB")],
)
def test_tc85_human_size(size: int, text: str) -> None:
    assert human_size(size) == text


def test_tc85_iter_media_files_filters_by_extension_and_ignore_paths(tmp_path: Path) -> None:
    root = tmp_path / "root"
    keep = write_image(root / "a.jpg")
    nested = write_image(root / "deep" / "er" / "b.png", seed=2)
    write_junk(root / "notes.txt")
    skipped = write_image(root / "ignored" / "c.jpg", seed=3)

    assert walk([root]) == {keep, nested, skipped}
    assert walk([root], ignore=[root / "ignored"]) == {keep, nested}


def test_tc85_missing_and_empty_roots_yield_no_media(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    missing = tmp_path / "missing"

    assert walk([empty]) == set()
    # A missing root may be handed back as the (unreadable) path itself, never as media.
    assert walk([missing]) <= {missing}


def test_tc85_a_broken_symlink_does_not_crash_the_walk(tmp_path: Path) -> None:
    root = tmp_path / "root"
    good = write_image(root / "good.jpg")
    (root / "dangling.jpg").symlink_to(tmp_path / "nowhere.jpg")

    found = walk([root])

    assert good in found
    assert found <= {good, root / "dangling.jpg"}
