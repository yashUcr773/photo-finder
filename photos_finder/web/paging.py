"""Query parameters, ordering and group-aware pagination for the web viewer. STUB (CR-002)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

PER_PAGE_CHOICES = (10, 20, 50, 100, 200)


@dataclass(frozen=True)
class ViewerParams:
    """Validated viewer query parameters."""

    page: int = 1
    per_page: int = 50
    sort: str = "similarity"
    media_type: str = "all"
    q: str = ""
    bookmarked: bool = False


@dataclass(frozen=True)
class RankedItem:
    """What ordering needs to know about one card."""

    key: int
    path: str
    similarity: float
    modified_time: float | None


@dataclass(frozen=True)
class PageSlice:
    """One page of groups. `page` is the effective (clamped) page number."""

    groups: list[list[Any]]
    page: int
    total_pages: int
    total_items: int


def parse_params(query: Mapping[str, str]) -> ViewerParams:
    """Validate raw query values; invalid ones fall back to the defaults (AC-15)."""
    raise NotImplementedError("parse_params is not implemented")


def order_groups(
    items: Sequence[RankedItem], groups: Sequence[Sequence[int]], sort: str
) -> list[list[int]]:
    """Order groups by their best-ranked member and members by the sort (AC-10, AC-14)."""
    raise NotImplementedError("order_groups is not implemented")


def paginate(groups: Sequence[Sequence[Any]], page: int, per_page: int) -> PageSlice:
    """Cut ordered groups into pages without splitting a group (AC-11, AC-13)."""
    raise NotImplementedError("paginate is not implemented")
