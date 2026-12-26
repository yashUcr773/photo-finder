"""Pure query parsing, ordering and group-aware pagination (CR-002)."""

import pytest

from photos_finder.web.paging import RankedItem, ViewerParams, order_groups, paginate, parse_params


def test_cr2_tc41_invalid_values_fall_back_to_the_defaults() -> None:
    defaults = ViewerParams()
    invalid = {
        "page": "abc",
        "per_page": "37",
        "sort": "bogus",
        "type": "gif",
        "bookmarked": "abc",
    }

    parsed = parse_params(invalid)

    assert (parsed.page, parsed.per_page, parsed.sort, parsed.media_type) == (
        1,
        50,
        "similarity",
        "all",
    )
    assert parsed.bookmarked is False
    assert parsed == defaults
    for bad_page in ("0", "-1", "", "1.5", "\x00"):
        assert parse_params({"page": bad_page}).page == 1
    for bad_size in ("0", "-5", "abc", "10000", "11", ""):
        assert parse_params({"per_page": bad_size}).per_page == 50
    assert parse_params({}) == defaults


def test_cr2_tc41_valid_values_pass_through() -> None:
    parsed = parse_params(
        {
            "page": "2",
            "per_page": "100",
            "sort": "path",
            "type": "video",
            "q": " Holiday ",
            "bookmarked": "1",
        }
    )

    assert parsed.page == 2
    assert parsed.per_page == 100
    assert parsed.sort == "path"
    assert parsed.media_type == "video"
    assert parsed.q.strip() == "Holiday"
    assert parsed.bookmarked is True
    assert parse_params({"bookmarked": "0"}).bookmarked is False
    assert parse_params({"bookmarked": "yes"}).bookmarked is False
    assert parse_params({"type": "image"}).media_type == "image"
    assert parse_params({"sort": "newest"}).sort == "newest"


def ranked(sort: str) -> list[RankedItem]:
    """Five items whose rank 0..4 under `sort` is the key order; other sorts run backwards."""
    items = []
    for rank in range(5):
        reverse = 4 - rank
        similarity = 0.99 - 0.1 * rank if sort == "similarity" else 0.5 + 0.1 * reverse
        modified = 500.0 - 100 * rank if sort == "newest" else 100.0 + 100 * reverse
        name = (
            f"/p/{chr(ord('a') + rank)}.jpg"
            if sort == "path"
            else f"/p/{chr(ord('a') + reverse)}.jpg"
        )
        items.append(RankedItem(key=rank, path=name, similarity=similarity, modified_time=modified))
    return items


@pytest.mark.parametrize("sort", ["similarity", "newest", "path"])
def test_cr2_tc29_a_group_sits_at_its_best_ranked_member(sort: str) -> None:
    items = ranked(sort)
    groups = [[4, 0], [1], [2], [3]]

    first = order_groups(items, groups, sort)
    second = order_groups(items, list(reversed(groups)), sort)

    assert first == [[0, 4], [1], [2], [3]]
    assert second == first


def test_cr2_tc31_pages_cover_every_item_once() -> None:
    for count, sizes in (
        (0, []),
        (1, [1]),
        (49, [49]),
        (50, [50]),
        (51, [50, 1]),
        (130, [50, 50, 30]),
    ):
        groups = [[index] for index in range(count)]
        seen: list[int] = []
        first = paginate(groups, 1, 50)

        assert first.total_items == count
        assert first.total_pages == len(sizes)
        for number, size in enumerate(sizes, start=1):
            page = paginate(groups, number, 50)
            flat = [item for group in page.groups for item in group]
            assert len(flat) == size
            assert page.page == number
            seen.extend(flat)
        assert seen == list(range(count))
    assert paginate([], 1, 50).groups == []


def flat_sizes(groups: list[list[int]], per_page: int) -> list[int]:
    total = paginate(groups, 1, per_page).total_pages
    pages = [paginate(groups, number, per_page) for number in range(1, total + 1)]
    flat = [item for page in pages for group in page.groups for item in group]
    assert flat == [item for group in groups for item in group]
    return [sum(len(group) for group in page.groups) for page in pages]


def test_cr2_tc33_a_group_is_never_split_across_pages() -> None:
    singles = [[index] for index in range(49)]
    four = [[100, 101, 102, 103]]
    tail = [[200 + index] for index in range(10)]
    assert flat_sizes(singles + four + tail, 50) == [53, 10]

    fifty = [[index] for index in range(50)]
    three = [[300, 301, 302]]
    assert flat_sizes(fifty + three, 50) == [50, 3]


def test_cr2_tc34_a_group_larger_than_a_page_gets_a_page_of_its_own() -> None:
    assert flat_sizes([list(range(10))], 10) == [10]
    assert flat_sizes([list(range(11))], 10) == [11]
    page = paginate([list(range(11))], 1, 10)
    assert page.total_pages == 1
    assert page.groups == [list(range(11))]
