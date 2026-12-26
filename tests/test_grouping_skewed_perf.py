"""Grouping must stay fast whatever the hash values or the copy distance."""

import random
import time

import pytest

from photos_finder.web.grouping import Fingerprint, build_groups


@pytest.mark.parametrize("limit", [4, 7])
def test_skewed_hashes_group_within_budget(limit: int) -> None:
    rng = random.Random(7)
    prefix = 0xABCDEF << 40  # 24 constant high bits shared by every hash
    items = [
        Fingerprint(
            key=index,
            media_type="image",
            sha256=None,
            phash=f"{prefix | rng.getrandbits(40):016x}",
            dhash=f"{prefix | rng.getrandbits(40):016x}",
        )
        for index in range(4000)
    ]
    started = time.perf_counter()
    groups = build_groups(items, limit)
    assert time.perf_counter() - started < 5.0
    assert sorted(key for group in groups for key in group) == list(range(4000))
