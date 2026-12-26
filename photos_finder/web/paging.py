"""Query parameters, ordering and group-aware pagination for the web viewer (CR-002)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

PER_PAGE_CHOICES = (10, 20, 50, 100, 200)
DEFAULT_PER_PAGE = 50
SORTS = ("similarity", "newest", "path")
MEDIA_TYPES = ("all", "image", "video")
MAX_PAGE_DIGITS = 9


@dataclass(frozen=True)
class ViewerParams:
    """Validated viewer query parameters."""

    page: int = 1
    per_page: int = DEFAULT_PER_PAGE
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


def _page_number(raw: str | None) -> int:
    if raw and raw.isascii() and raw.isdigit():
        if len(raw) > MAX_PAGE_DIGITS:
            return 10**MAX_PAGE_DIGITS
        return max(1, int(raw))
    return 1


def parse_params(query: Mapping[str, str]) -> ViewerParams:
    """Validate raw query values; invalid ones fall back to the defaults (AC-15)."""
    per_page = query.get("per_page", "")
    sort = query.get("sort", "")
    media_type = query.get("type", "")
    return ViewerParams(
        page=_page_number(query.get("page")),
        per_page=int(per_page)
        if per_page.isascii() and per_page.isdigit() and int(per_page) in PER_PAGE_CHOICES
        else DEFAULT_PER_PAGE,
        sort=sort if sort in SORTS else "similarity",
        media_type=media_type if media_type in MEDIA_TYPES else "all",
        q=query.get("q", "").strip(),
        bookmarked=query.get("bookmarked") == "1",
    )


def _rank_key(item: RankedItem, sort: str) -> tuple[Any, ...]:
    path = (item.path.lower(), item.path)
    if sort == "newest":
        return (-(item.modified_time or 0.0), *path)
    if sort == "path":
        return path
    return (-item.similarity, *path)


def order_groups(
    items: Sequence[RankedItem], groups: Sequence[Sequence[int]], sort: str
) -> list[list[int]]:
    """Order groups by their best-ranked member and members by the sort (AC-10, AC-14)."""
    keys = {item.key: _rank_key(item, sort) for item in items}
    ordered = [sorted(group, key=lambda key: keys[key]) for group in groups]
    ordered.sort(key=lambda group: keys[group[0]])
    return ordered


def paginate(groups: Sequence[Sequence[Any]], page: int, per_page: int) -> PageSlice:
    """Cut ordered groups into pages without splitting a group (AC-11, AC-13).

    A page takes whole groups until it holds at least `per_page` items, so it may run over
    by up to the size of its last group minus one. A group bigger than a page gets one alone.
    """
    pages: list[list[list[Any]]] = []
    current: list[list[Any]] = []
    size = 0
    for group in groups:
        if len(group) > per_page:
            if current:
                pages.append(current)
            pages.append([list(group)])
            current, size = [], 0
            continue
        current.append(list(group))
        size += len(group)
        if size >= per_page:
            pages.append(current)
            current, size = [], 0
    if current:
        pages.append(current)
    total_items = sum(len(group) for group in groups)
    if not pages:
        return PageSlice([], 1, 0, total_items)
    effective = min(max(page, 1), len(pages))
    return PageSlice(pages[effective - 1], effective, len(pages), total_items)
