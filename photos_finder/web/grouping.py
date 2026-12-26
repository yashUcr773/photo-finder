"""Copy grouping for the web viewer (BR-005). STUB: implemented by CR-002."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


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
    raise NotImplementedError("hamming_distance is not implemented")


def build_groups(items: Sequence[Fingerprint], copy_max_distance: int = 4) -> list[list[int]]:
    """Partition the item keys into copy groups. Every key appears in exactly one list."""
    raise NotImplementedError("build_groups is not implemented")
