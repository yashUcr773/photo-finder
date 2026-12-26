"""Copy grouping for the web viewer (BR-005)."""

from __future__ import annotations

import string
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


_MAX_HASH_DIGITS = 16  # at most 64 bits, so every value fits a uint64


def _parse_hash(text: str | None) -> _Hash | None:
    """Parse a hex hash of 1 to 16 plain hex digits. Anything else counts as a missing hash.

    No sign, `0x` prefix, whitespace or `_` is accepted, so a value never exceeds 64 bits.
    """
    if not text or len(text) > _MAX_HASH_DIGITS or any(c not in string.hexdigits for c in text):
        return None
    return _Hash(int(text, 16), len(text) * 4)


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


_BLOCK_ROWS = 256  # with _BLOCK_COLS, keeps each temporary array to a few MB
_BLOCK_COLS = 2048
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
    """Item index pairs whose hashes differ in at most `limit` bits (tiled XOR + popcount).

    `rows` and `cols` hold (item index, hash value) with values under 64 bits. When
    `triangular` the two lists are the same and each pair is produced once. The comparison
    is tiled over rows and columns so temporary arrays stay small whatever the library size.
    """
    if not rows or not cols:
        return []
    row_values = np.array([value for _, value in rows], dtype=np.uint64)
    col_values = np.array([value for _, value in cols], dtype=np.uint64)
    found: list[tuple[int, int]] = []
    for row_start in range(0, len(rows), _BLOCK_ROWS):
        row_stop = min(row_start + _BLOCK_ROWS, len(rows))
        first_col = (row_start // _BLOCK_COLS) * _BLOCK_COLS if triangular else 0
        for col_start in range(first_col, len(cols), _BLOCK_COLS):
            col_stop = min(col_start + _BLOCK_COLS, len(cols))
            if triangular and col_stop <= row_start:
                continue
            distances = _popcount(
                row_values[row_start:row_stop, None] ^ col_values[None, col_start:col_stop]
            )
            for row, col in zip(*np.nonzero(distances <= limit), strict=True):
                row_at, col_at = row_start + int(row), col_start + int(col)
                first, second = rows[row_at][0], cols[col_at][0]
                if (triangular and col_at > row_at) or (not triangular and first != second):
                    found.append((first, second))
    return found


def build_groups(items: Sequence[Fingerprint], copy_max_distance: int = 4) -> list[list[int]]:
    """Partition the item keys into copy groups. Every key appears in exactly one list.

    Items are copies when they share a sha256, or (for photos) when every perceptual hash
    they both have is within `copy_max_distance` bits and they share at least one. Groups
    are transitive. Candidates come from tiled numpy XOR and popcount over all distinct pairs
    of hashes (each at most 64 bits), whose cost does not depend on the hash values or the limit.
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
            _within(hashes[first][name], hashes[second][name], copy_max_distance) for name in shared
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

    for name in HASH_FIELDS:
        members = [index for index in distinct if name in hashes[index]]
        # A pair with both perceptual hashes is already found by the first field,
        # so later fields only need rows that lack an earlier one.
        earlier = HASH_FIELDS[: HASH_FIELDS.index(name)]
        rows = [
            (index, hashes[index][name].value)
            for index in members
            if not any(field in hashes[index] for field in earlier)
        ]
        cols = [(index, hashes[index][name].value) for index in members]
        for first, second in _close_pairs(rows, cols, copy_max_distance, len(rows) == len(cols)):
            join(first, second)

    grouped: dict[int, list[int]] = {}
    for index, item in enumerate(items):
        grouped.setdefault(sets.find(index), []).append(item.key)
    return list(grouped.values())
