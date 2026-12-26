"""Copy grouping for the web viewer (BR-005)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

HASH_FIELDS = ("phash", "dhash")


@dataclass(frozen=True)
class Fingerprint:
    """What copy grouping needs to know about one matched media file."""

    key: int
    media_type: str
    sha256: str | None
    phash: str | None
    dhash: str | None


def hamming_distance(first: str, second: str) -> int:
    """Number of differing bits between two hex hashes (hex case is ignored)."""
    return (int(first, 16) ^ int(second, 16)).bit_count()


@dataclass(frozen=True)
class _Hash:
    """A parsed perceptual hash: its integer value and width in bits."""

    value: int
    bits: int


def _parse_hash(text: str | None) -> _Hash | None:
    """Parse a hex hash. Malformed or empty text counts as a missing hash."""
    if not text:
        return None
    try:
        return _Hash(int(text, 16), len(text) * 4)
    except ValueError:
        return None


def _within(first: _Hash | None, second: _Hash | None, limit: int) -> bool | None:
    """True or False when both hashes exist and are comparable, None when there is no basis."""
    if first is None or second is None:
        return None
    if first.bits != second.bits:
        return False
    return (first.value ^ second.value).bit_count() <= limit


class _UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, item: int) -> int:
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, first: int, second: int) -> None:
        root_a, root_b = self.find(first), self.find(second)
        if root_a != root_b:
            self.parent[max(root_a, root_b)] = min(root_a, root_b)


def _chunks(hash_: _Hash, count: int) -> list[tuple[int, int, int]]:
    """Split a hash into `count` disjoint bit chunks, as (chunk number, width, value)."""
    out = []
    for number in range(count):
        low = hash_.bits * number // count
        high = hash_.bits * (number + 1) // count
        out.append((number, hash_.bits, (hash_.value >> low) & ((1 << (high - low)) - 1)))
    return out


_BLOCK_ROWS = 256
_M1, _M2, _M4, _H01 = (
    np.uint64(0x5555555555555555),
    np.uint64(0x3333333333333333),
    np.uint64(0x0F0F0F0F0F0F0F0F),
    np.uint64(0x0101010101010101),
)


def _popcount(values: np.ndarray) -> np.ndarray:
    """Per-element bit count of a uint64 array."""
    if hasattr(np, "bitwise_count"):  # numpy >= 2.0
        return np.bitwise_count(values)  # type: ignore[no-any-return]
    values = values - ((values >> np.uint64(1)) & _M1)
    values = (values & _M2) + ((values >> np.uint64(2)) & _M2)
    values = (values + (values >> np.uint64(4))) & _M4
    return (values * _H01) >> np.uint64(56)


def _close_pairs(
    rows: list[tuple[int, int]],
    cols: list[tuple[int, int]],
    limit: int,
    triangular: bool,
) -> list[tuple[int, int]]:
    """Item index pairs whose hashes differ in at most `limit` bits (blocked XOR + popcount).

    `rows` and `cols` hold (item index, hash value) with values under 64 bits. When
    `triangular` the two lists are the same and each pair is produced once.
    """
    if not rows or not cols:
        return []
    row_values = np.array([value for _, value in rows], dtype=np.uint64)
    col_values = np.array([value for _, value in cols], dtype=np.uint64)
    found: list[tuple[int, int]] = []
    for start in range(0, len(rows), _BLOCK_ROWS):
        stop = min(start + _BLOCK_ROWS, len(rows))
        offset = start if triangular else 0
        distances = _popcount(row_values[start:stop, None] ^ col_values[None, offset:])
        for row, col in zip(*np.nonzero(distances <= limit), strict=True):
            first = rows[start + int(row)][0]
            second = cols[offset + int(col)][0]
            if (triangular and offset + int(col) > start + int(row)) or (
                not triangular and first != second
            ):
                found.append((first, second))
    return found


def build_groups(items: Sequence[Fingerprint], copy_max_distance: int = 4) -> list[list[int]]:
    """Partition the item keys into copy groups. Every key appears in exactly one list.

    Items are copies when they share a sha256, or (for photos) when every perceptual hash
    they both have is within `copy_max_distance` bits and they share at least one. Groups
    are transitive. Hashes of 64 bits or fewer (every phash and dhash) find candidates with
    blocked numpy XOR and popcount over all distinct pairs, whose cost does not depend on the
    hash values or the limit. Wider hashes use a multi-index over hash chunks (two hashes
    within `limit` bits agree on at least one of `limit + 1` disjoint chunks).
    """
    count = len(items)
    sets = _UnionFind(count)

    by_sha: dict[str, int] = {}
    for index, item in enumerate(items):
        if item.sha256:
            first = by_sha.setdefault(item.sha256, index)
            sets.union(first, index)

    hashes: list[dict[str, _Hash]] = []
    for item in items:
        parsed: dict[str, _Hash] = {}
        if item.media_type == "image":
            for name in HASH_FIELDS:
                value = _parse_hash(getattr(item, name))
                if value is not None:
                    parsed[name] = value
        hashes.append(parsed)

    def compatible(first: int, second: int) -> bool:
        shared = [name for name in HASH_FIELDS if name in hashes[first] and name in hashes[second]]
        if not shared:
            return False
        return all(
            _within(hashes[first][name], hashes[second][name], copy_max_distance)
            for name in shared
        )

    # Identical hash signatures are copies; only distinct signatures need a candidate search.
    representative: dict[tuple[tuple[str, int, int], ...], int] = {}
    distinct: list[int] = []
    for index, parsed in enumerate(hashes):
        if not parsed:
            continue
        signature = tuple((name, h.value, h.bits) for name, h in sorted(parsed.items()))
        seen = representative.setdefault(signature, index)
        if seen == index:
            distinct.append(index)
        else:
            sets.union(seen, index)

    def join(first: int, second: int) -> None:
        if sets.find(first) != sets.find(second) and compatible(first, second):
            sets.union(first, second)

    chunk_count = copy_max_distance + 1
    for name in HASH_FIELDS:
        widths: dict[int, list[int]] = defaultdict(list)
        for index in distinct:
            if name in hashes[index]:
                widths[hashes[index][name].bits].append(index)
        for bits, members in widths.items():
            if bits <= 64:
                # A pair with both perceptual hashes is already found by the first field,
                # so later fields only need rows that lack an earlier one.
                earlier = HASH_FIELDS[: HASH_FIELDS.index(name)]
                rows = [
                    (index, hashes[index][name].value)
                    for index in members
                    if not any(field in hashes[index] for field in earlier)
                ]
                cols = [(index, hashes[index][name].value) for index in members]
                same = len(rows) == len(cols)
                for first, second in _close_pairs(rows, cols, copy_max_distance, same):
                    join(first, second)
                continue
            buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
            for index in members:
                for number, _width, part in _chunks(hashes[index][name], chunk_count):
                    buckets[(number, part)].append(index)
            for bucket in buckets.values():
                for position, first in enumerate(bucket):
                    for second in bucket[position + 1 :]:
                        join(first, second)

    grouped: dict[int, list[int]] = {}
    for index, item in enumerate(items):
        grouped.setdefault(sets.find(index), []).append(item.key)
    return list(grouped.values())
