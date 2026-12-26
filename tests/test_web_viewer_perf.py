"""Viewer speed on a large library (CR-002, AC-29). Marked `perf` so budgets can be tuned."""

import random
import time
from pathlib import Path
from typing import Any

import pytest

from photos_finder.web import app as web_app
from photos_finder.web import grouping
from photos_finder.web.grouping import Fingerprint, build_groups
from tests.helpers.db_seed import BulkRow, bulk_seed_media, flip_bits, open_db, seed_media
from tests.helpers.scan_env import make_config
from tests.helpers.viewer import fetch
from tests.helpers.web import test_client

BUDGET_SECONDS = 1.5
pytestmark = pytest.mark.perf


def random_hash(rng: random.Random) -> str:
    return format(rng.getrandbits(64), "016x")


def big_library(tmp_path: Path) -> Any:
    """10,000 photos (about 20 percent in copy groups of 2 to 5) and 500 videos."""
    rng = random.Random(20240601)
    rows: list[BulkRow] = []
    index = 0
    while index < 10000:
        in_group = rng.random() < 0.2
        size = rng.randint(2, 5) if in_group else 1
        size = min(size, 10000 - index)
        base_p, base_d = random_hash(rng), random_hash(rng)
        for member in range(size):
            rows.append(
                BulkRow(
                    path=f"/library/photos/p{index:05d}.jpg",
                    sha256=f"sha{index:05d}",
                    phash=flip_bits(base_p, member % 3) if size > 1 else base_p,
                    dhash=flip_bits(base_d, member % 3) if size > 1 else base_d,
                    similarities=(0.3 + rng.random() * 0.7,),
                    modified_time=1000.0 + rng.randint(0, 100000),
                )
            )
            index += 1
    for number in range(500):
        count = rng.randint(1, 6)
        rows.append(
            BulkRow(
                path=f"/library/videos/v{number:03d}.mp4",
                media_type="video",
                sha256=f"vsha{number:03d}",
                similarities=tuple(0.3 + rng.random() * 0.7 for _ in range(count)),
                timestamps=tuple(float(step) for step in range(count)),
            )
        )
    config = make_config(tmp_path)
    bulk_seed_media(config, rows)
    return config


def counted_builder(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Wrap build_groups wherever the viewer may have bound it and count the calls."""
    calls: list[int] = []
    original = grouping.build_groups

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(grouping, "build_groups", wrapper)
    monkeypatch.setattr(web_app, "build_groups", wrapper, raising=False)
    return calls


def test_cr2_tc81_a_big_library_pages_fast_and_groups_only_when_the_data_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = big_library(tmp_path)
    calls = counted_builder(monkeypatch)
    client = test_client(config)
    queries: list[str | None] = [
        None,
        "per_page=50&page=2",
        "per_page=50&page=100",
        "per_page=50&page=999",
        "per_page=200&page=1",
        "per_page=200&page=26",
        "sort=newest",
        "sort=path&page=3",
        "q=p00&per_page=100",
        "type=video",
        "type=image&per_page=200&page=10",
    ]

    timings: list[float] = []
    statuses: list[int] = []
    for raw in queries:
        started = time.perf_counter()
        page = fetch(client, raw)
        timings.append(time.perf_counter() - started)
        statuses.append(page.status)

    assert statuses == [200] * len(queries)
    assert len(calls) == 1, "grouping must be built once while the database is unchanged"
    assert max(timings) < BUDGET_SECONDS, timings

    with open_db(config) as db:
        seed_media(db, Path("/library/photos/brand_new.jpg"), similarity=0.99)
    started = time.perf_counter()
    changed = fetch(client, "q=brand_new")
    elapsed = time.perf_counter() - started

    assert changed.paths == ["/library/photos/brand_new.jpg"]
    assert len(calls) == 2
    assert elapsed < BUDGET_SECONDS


def test_cr2_tc82_identical_hashes_form_one_big_group_without_quadratic_work(
    tmp_path: Path,
) -> None:
    rows = [
        BulkRow(
            path=f"/library/p{index:04d}.jpg",
            sha256=f"sha{index:04d}",
            phash="ffff0000ffff0000",
            dhash="0f0f0f0f0f0f0f0f",
        )
        for index in range(3000)
    ]
    config = make_config(tmp_path)
    bulk_seed_media(config, rows)
    items = [
        Fingerprint(index, "image", f"sha{index:04d}", "ffff0000ffff0000", "0f0f0f0f0f0f0f0f")
        for index in range(3000)
    ]

    started = time.perf_counter()
    groups = build_groups(items, 4)
    build_time = time.perf_counter() - started
    started = time.perf_counter()
    page = fetch(test_client(config, raise_server_exceptions=False), "per_page=10")
    page_time = time.perf_counter() - started

    assert [len(group) for group in groups] == [3000]
    assert build_time < BUDGET_SECONDS
    assert page.status == 200
    assert len(page.cards) == 3000
    assert len({card.group for card in page.cards}) == 1
    assert page_time < BUDGET_SECONDS


def test_cr2_tc82_random_hashes_produce_no_groups_quickly(tmp_path: Path) -> None:
    rng = random.Random(7)
    items = [
        Fingerprint(index, "image", f"sha{index:05d}", random_hash(rng), random_hash(rng))
        for index in range(10000)
    ]

    started = time.perf_counter()
    groups = build_groups(items, 4)
    elapsed = time.perf_counter() - started

    assert len(groups) == 10000
    assert all(len(group) == 1 for group in groups)
    assert elapsed < BUDGET_SECONDS
