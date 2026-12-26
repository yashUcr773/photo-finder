"""Strict hash parsing and the numpy search paths (CR-002 follow-up to BR-005)."""

from pathlib import Path

import numpy as np
import pytest

from photos_finder.web import grouping
from photos_finder.web.grouping import Fingerprint, _close_pairs, _parse_hash, build_groups
from tests.helpers.viewer import fetch, seed_library
from tests.helpers.web import test_client

GOOD = "ffff000000000000"
MALFORMED = ["-ff", "-1", "+ff", "0xff", " ff", "ff ", "f_f", "f" * 17, "f" * 40, "", "zzzz", "ﬀ"]


def fp(key: int, phash: str | None, dhash: str | None = None) -> Fingerprint:
    return Fingerprint(key=key, media_type="image", sha256=None, phash=phash, dhash=dhash)


@pytest.mark.parametrize("text", MALFORMED)
def test_malformed_hashes_parse_as_missing(text: str) -> None:
    assert _parse_hash(text) is None


@pytest.mark.parametrize("text", ["0", "f", "FF", "abcdef0123456789", "0" * 16])
def test_plain_hex_of_one_to_sixteen_digits_parses(text: str) -> None:
    parsed = _parse_hash(text)
    assert parsed is not None
    assert parsed.value == int(text, 16)
    assert parsed.bits == len(text) * 4


@pytest.mark.parametrize("text", MALFORMED)
@pytest.mark.parametrize("field", ["phash", "dhash"])
def test_build_groups_never_raises_on_malformed_hashes(text: str, field: str) -> None:
    bad = fp(2, text, GOOD) if field == "phash" else fp(2, GOOD, text)
    groups = build_groups([fp(1, GOOD, GOOD), bad, fp(3, text, text)], 4)

    assert sorted(key for group in groups for key in group) == [1, 2, 3]


@pytest.mark.parametrize("text", MALFORMED)
def test_a_malformed_hash_is_a_missing_hash_for_grouping(text: str) -> None:
    # A malformed phash is ignored, so the row still groups on its valid dhash.
    groups = build_groups([fp(1, GOOD, GOOD), fp(2, text, GOOD), fp(3, text, None)], 4)

    assert sorted(sorted(group) for group in groups) == [[1, 2], [3]]


@pytest.mark.parametrize("text", MALFORMED)
def test_the_page_lists_every_file_once_next_to_a_malformed_hash(tmp_path: Path, text: str) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/p1.jpg", {"sha256": "s1", "phash": GOOD, "dhash": GOOD}),
        ("/seeded/p2.jpg", {"sha256": "s2", "phash": text, "dhash": text}),
    )

    page = fetch(test_client(config, raise_server_exceptions=False))

    assert page.status == 200
    assert sorted(page.paths) == ["/seeded/p1.jpg", "/seeded/p2.jpg"]


def test_the_numpy_below_two_popcount_fallback_matches_bitwise_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = np.random.default_rng(3).integers(0, 2**63, size=500, dtype=np.uint64)
    values[:3] = [0, 2**64 - 1, 1 << 63]
    expected = [int(v).bit_count() for v in values]

    monkeypatch.delattr(np, "bitwise_count", raising=False)

    assert [int(v) for v in grouping._popcount(values)] == expected
    groups = build_groups([fp(1, GOOD, GOOD), fp(2, "ffff000000000001", GOOD)], 4)
    assert sorted(sorted(group) for group in groups) == [[1, 2]]


def test_tiling_gives_the_same_pairs_as_one_big_block(monkeypatch: pytest.MonkeyPatch) -> None:
    rng = np.random.default_rng(5)
    values = [int(v) for v in rng.integers(0, 2**16, size=300, dtype=np.uint64)]
    items = [(index, value) for index, value in enumerate(values)]

    for triangular in (True, False):
        whole = sorted(_close_pairs(items, items, 3, triangular))
        monkeypatch.setattr(grouping, "_BLOCK_ROWS", 7)
        monkeypatch.setattr(grouping, "_BLOCK_COLS", 11)
        assert sorted(_close_pairs(items, items, 3, triangular)) == whole
        monkeypatch.undo()

    brute = {
        (a, b)
        for a in range(300)
        for b in range(a + 1, 300)
        if (values[a] ^ values[b]).bit_count() <= 3
    }
    assert set(_close_pairs(items, items, 3, True)) == brute
