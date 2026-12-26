"""Grouping must stay fast whatever the hash values or the copy distance."""

import random
import time

import pytest

from photos_finder.web.grouping import Fingerprint, build_groups

pytestmark = pytest.mark.perf

COUNT = 4000
PREFIX = 0xABCDEF << 40  # 24 constant high bits shared by every hash


def flip(value: str, bits: int) -> str:
    """Flip the `bits` lowest bits of a 16-digit hex hash."""
    return f"{int(value, 16) ^ ((1 << bits) - 1):016x}"


@pytest.mark.parametrize("limit", [4, 7])
def test_skewed_hashes_group_within_budget(limit: int) -> None:
    rng = random.Random(7)
    items = [
        Fingerprint(
            key=index,
            media_type="image",
            sha256=None,
            phash=f"{PREFIX | rng.getrandbits(40):016x}",
            dhash=f"{PREFIX | rng.getrandbits(40):016x}",
        )
        for index in range(COUNT)
    ]
    # Near-duplicate pairs: flip 1-3 bits of both hashes of an existing photo.
    planted = [(100, 4000), (200, 4001), (300, 4002)]
    for offset, (original, key) in enumerate(planted):
        items.append(
            Fingerprint(
                key=key,
                media_type="image",
                sha256=None,
                phash=flip(items[original].phash or "", offset + 1),
                dhash=flip(items[original].dhash or "", offset + 1),
            )
        )
    # One pair just over the limit: the phash is `limit + 1` bits away.
    items.append(
        Fingerprint(
            key=4003,
            media_type="image",
            sha256=None,
            phash=flip(items[400].phash or "", limit + 1),
            dhash=items[400].dhash,
        )
    )

    started = time.perf_counter()
    groups = build_groups(items, limit)
    assert time.perf_counter() - started < 5.0

    assert sorted(key for group in groups for key in group) == list(range(COUNT + 4))
    group_of = {key: group for group in groups for key in group}
    for original, key in planted:
        assert key in group_of[original]
    assert 4003 not in group_of[400]
