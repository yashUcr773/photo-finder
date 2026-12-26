"""Copy grouping for the web viewer (BR-005)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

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


def build_groups(items: Sequence[Fingerprint], copy_max_distance: int = 4) -> list[list[int]]:
    """Partition the item keys into copy groups. Every key appears in exactly one list.

    Items are copies when they share a sha256, or (for photos) when every perceptual hash
    they both have is within `copy_max_distance` bits and they share at least one. Groups
    are transitive. Candidate pairs come from a multi-index over hash chunks (two hashes
    within `limit` bits agree on at least one of `limit + 1` disjoint chunks), so the work
    stays far below all-pairs for real libraries.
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

    chunk_count = copy_max_distance + 1
    for name in HASH_FIELDS:
        buckets: dict[tuple[int, int, int], list[int]] = defaultdict(list)
        for index in distinct:
            if name in hashes[index]:
                for chunk in _chunks(hashes[index][name], chunk_count):
                    buckets[chunk].append(index)
        for members in buckets.values():
            for position, first in enumerate(members):
                for second in members[position + 1 :]:
                    if sets.find(first) != sets.find(second) and compatible(first, second):
                        sets.union(first, second)

    grouped: dict[int, list[int]] = {}
    for index, item in enumerate(items):
        grouped.setdefault(sets.find(index), []).append(item.key)
    return list(grouped.values())
