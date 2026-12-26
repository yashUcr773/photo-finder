"""Copy grouping (CR-002, BR-005): the Hamming helper and the pure group builder."""

import random
from pathlib import Path

import pytest

from photos_finder.web.grouping import Fingerprint, build_groups, hamming_distance
from tests.helpers.db_seed import flip_bits
from tests.helpers.viewer import fetch, seed_library
from tests.helpers.web import test_client

PHASH = "ffff000000000000"
DHASH = "0f0f0f0f0f0f0f0f"


def fp(
    key: int,
    sha: str | None = None,
    phash: str | None = None,
    dhash: str | None = None,
    media_type: str = "image",
) -> Fingerprint:
    return Fingerprint(key=key, media_type=media_type, sha256=sha, phash=phash, dhash=dhash)


def partition(groups: list[list[int]]) -> set[frozenset[int]]:
    """Order-free view of a grouping. Fails when a key is missing or repeated."""
    keys = [key for group in groups for key in group]
    assert len(keys) == len(set(keys)), f"a key appears twice: {groups}"
    return {frozenset(group) for group in groups}


def test_cr2_tc14_hamming_distance_counts_differing_bits() -> None:
    assert hamming_distance(PHASH, PHASH) == 0
    assert hamming_distance(PHASH, flip_bits(PHASH, 1)) == 1
    assert hamming_distance(PHASH, flip_bits(PHASH, 4)) == 4
    assert hamming_distance("ffffffffffffffff", "0000000000000000") == 64
    assert hamming_distance("ABCDEF0123456789", "abcdef0123456789") == 0
    assert hamming_distance(PHASH, flip_bits(PHASH, 7)) == hamming_distance(
        flip_bits(PHASH, 7), PHASH
    )


@pytest.mark.parametrize(
    ("phash_bits", "dhash_bits", "grouped"),
    [(4, 4, True), (4, 5, False), (5, 0, False), (0, 5, False), (5, 5, False)],
)
def test_cr2_tc15_both_hashes_must_be_within_the_limit(
    phash_bits: int, dhash_bits: int, grouped: bool
) -> None:
    first = fp(1, "s1", PHASH, DHASH)
    second = fp(2, "s2", flip_bits(PHASH, phash_bits), flip_bits(DHASH, dhash_bits))

    groups = partition(build_groups([first, second], 4))

    if grouped:
        assert groups == {frozenset({1, 2})}
    else:
        assert groups == {frozenset({1}), frozenset({2})}


def chain() -> list[Fingerprint]:
    """A-B-C-D: neighbours 4 bits apart, A and D 12 bits apart. E is unrelated."""
    a_p, a_d = PHASH, DHASH
    b_p, b_d = flip_bits(a_p, 4), flip_bits(a_d, 4)
    c_p, c_d = flip_bits(b_p, 4, start=4), flip_bits(b_d, 4, start=4)
    d_p, d_d = flip_bits(c_p, 4, start=8), flip_bits(c_d, 4, start=8)
    return [
        fp(1, "sa", a_p, a_d),
        fp(2, "sb", b_p, b_d),
        fp(3, "sc", c_p, c_d),
        fp(4, "sd", d_p, d_d),
        fp(5, "se", flip_bits(a_p, 32, start=16), flip_bits(a_d, 32, start=16)),
    ]


def test_cr2_tc18_a_chain_forms_one_group_for_every_input_order() -> None:
    items = chain()
    expected = {frozenset({1, 2, 3, 4}), frozenset({5})}

    assert partition(build_groups(items, 4)) == expected
    rng = random.Random(20240601)
    for _ in range(12):
        shuffled = items[:]
        rng.shuffle(shuffled)
        assert partition(build_groups(shuffled, 4)) == expected


def test_cr2_tc19_missing_hashes_never_match_each_other() -> None:
    near_p = flip_bits(PHASH, 3)
    near_d = flip_bits(DHASH, 3)
    items = [
        fp(1, "unique", None, None),
        fp(2, None, None, None),
        fp(3, None, None, None),
        fp(4, None, PHASH, DHASH),
        fp(5, None, near_p, near_d),
    ]

    groups = partition(build_groups(items, 4))

    assert groups == {
        frozenset({1}),
        frozenset({2}),
        frozenset({3}),
        frozenset({4, 5}),
    }


def test_cr2_tc21_a_photo_missing_one_hash_is_compared_on_the_hash_it_has() -> None:
    items = [
        fp(1, "sp", PHASH, None),
        fp(2, "sq", flip_bits(PHASH, 3), None),
        fp(3, "sr", flip_bits(PHASH, 8, start=20), None),
        fp(4, "ss", flip_bits(PHASH, 13, start=20), None),
    ]

    groups = partition(build_groups(items, 4))

    assert frozenset({1, 2}) in groups
    assert frozenset({3}) in groups
    assert frozenset({4}) in groups


def test_cr2_tc23_a_photo_and_a_video_group_only_by_sha256() -> None:
    same_sha = [fp(1, "same", None, None, "image"), fp(2, "same", None, None, "video")]
    stray_hash = [fp(3, "x1", PHASH, DHASH, "image"), fp(4, "x2", PHASH, DHASH, "video")]

    assert partition(build_groups(same_sha, 4)) == {frozenset({1, 2})}
    assert partition(build_groups(stray_hash, 4)) == {frozenset({3}), frozenset({4})}


@pytest.mark.parametrize(
    ("limit", "distance", "grouped"),
    [
        (0, 0, True),
        (0, 1, False),
        (0, 16, False),
        (16, 0, True),
        (16, 1, True),
        (16, 16, True),
        (16, 17, False),
    ],
)
def test_cr2_tc25_the_limit_is_inclusive_and_zero_means_exact(
    limit: int, distance: int, grouped: bool
) -> None:
    pair = [
        fp(1, "s1", PHASH, DHASH),
        fp(2, "s2", flip_bits(PHASH, distance, start=8), flip_bits(DHASH, distance, start=8)),
    ]

    groups = partition(build_groups(pair, limit))

    assert (groups == {frozenset({1, 2})}) is grouped


def test_cr2_tc25_identical_sha256_groups_at_limit_zero_without_hashes() -> None:
    pair = [fp(1, "dup", None, None), fp(2, "dup", None, None)]

    assert partition(build_groups(pair, 0)) == {frozenset({1, 2})}


def test_cr2_tc20_malformed_hashes_never_break_the_page(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/p1.jpg", {"sha256": "s1"}),
        ("/seeded/p2.jpg", {"sha256": "s2"}),
        ("/seeded/p3.jpg", {"sha256": "s3", "phash": "zzzz", "dhash": ""}),
        ("/seeded/p4.jpg", {"sha256": "s4", "phash": "ffff0000", "dhash": "ffff0000"}),
        ("/seeded/p5.jpg", {"sha256": "s5", "phash": PHASH, "dhash": DHASH}),
    )

    page = fetch(test_client(config, raise_server_exceptions=False))

    assert page.status == 200
    assert sorted(page.paths) == [f"/seeded/p{n}.jpg" for n in range(1, 6)]
    assert [card.group for card in page.cards] == [""] * 5
