"""The paged web viewer (CR-002): one card per file, copy groups, paging, filters, URL state."""

import random
from pathlib import Path
from typing import Any

import pytest

from photos_finder.database.db import Database
from tests.helpers.db_seed import (
    bookmark_paths,
    count,
    flip_bits,
    open_db,
    prune,
    query,
    seed_identity,
    seed_media,
)
from tests.helpers.scan_env import make_config
from tests.helpers.viewer import (
    fetch,
    follow,
    numbered,
    query_of,
    seed_library,
)
from tests.helpers.web import test_client

PHASH = "ffff000000000000"
DHASH = "0f0f0f0f0f0f0f0f"
LABEL2 = "Same photo \u00b7 2 copies"


def adjacent(paths: list[str], first: str, second: str) -> bool:
    return abs(paths.index(first) - paths.index(second)) == 1


def thumb(name: str) -> str:
    return f"/thumbnails/{name}"


def photos(*paths: str, **kwargs: Any) -> list[tuple[str, dict[str, Any]]]:
    return [(path, dict(kwargs)) for path in paths]


# ---------------------------------------------------------------- cards and dedupe


def test_cr2_tc1_a_photo_with_three_faces_is_one_card_with_its_best_match(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/three.jpg",
            {
                "faces": 3,
                "similarities": [0.71, 0.82, 0.64],
                "thumbnail_names": ["t71.jpg", "t82.jpg", "t64.jpg"],
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 1
    card = page.cards[0]
    assert card.path == "/seeded/three.jpg"
    assert card.score == pytest.approx(0.82, abs=0.0006)
    assert card.img_src == thumb("t82.jpg")


def test_cr2_tc3_a_video_card_uses_its_earliest_match_and_its_best_score(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/clip.mp4",
            {
                "media_type": "video",
                "faces": 3,
                "timestamps": [12.0, 3.5, 7.0],
                "similarities": [0.95, 0.70, 0.80],
                "thumbnail_names": ["t12.jpg", "t3.jpg", "t7.jpg"],
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 1
    card = page.cards[0]
    assert card.img_src == thumb("t3.jpg")
    assert card.clock == "0:03"
    assert card.score == pytest.approx(0.95, abs=0.0006)


def test_cr2_tc4_a_video_without_timestamps_uses_its_best_match_and_shows_no_time(
    tmp_path: Path,
) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/clip.mp4",
            {
                "media_type": "video",
                "faces": 3,
                "timestamps": [None, None, None],
                "similarities": [0.6, 0.9, 0.7],
                "thumbnail_names": ["t6.jpg", "t9.jpg", "t7.jpg"],
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 1
    assert page.cards[0].img_src == thumb("t9.jpg")
    assert page.cards[0].score == pytest.approx(0.9, abs=0.0006)
    assert page.cards[0].clock is None


def test_cr2_tc5_a_real_timestamp_beats_a_null_one_and_ties_go_to_higher_similarity(
    tmp_path: Path,
) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/v1.mp4",
            {
                "media_type": "video",
                "faces": 3,
                "timestamps": [None, 20.0, 9.0],
                "similarities": [0.99, 0.5, 0.6],
                "thumbnail_names": ["tn.jpg", "ta.jpg", "tb.jpg"],
            },
        ),
        (
            "/seeded/v2.mp4",
            {
                "media_type": "video",
                "faces": 2,
                "timestamps": [4.0, 4.0],
                "similarities": [0.5, 0.8],
                "thumbnail_names": ["tc.jpg", "td.jpg"],
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 2
    first, second = page.card("/seeded/v1.mp4"), page.card("/seeded/v2.mp4")
    assert (first.img_src, first.clock) == (thumb("tb.jpg"), "0:09")
    assert first.score == pytest.approx(0.99, abs=0.0006)
    assert (second.img_src, second.clock) == (thumb("td.jpg"), "0:04")
    assert second.score == pytest.approx(0.8, abs=0.0006)


def test_cr2_tc6_a_timestamp_of_zero_is_a_real_timestamp(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/clip.mp4",
            {
                "media_type": "video",
                "faces": 3,
                "timestamps": [0.0, 3.5, None],
                "similarities": [0.5, 0.9, 0.99],
                "thumbnail_names": ["t0.jpg", "t35.jpg", "tn.jpg"],
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 1
    assert page.cards[0].img_src == thumb("t0.jpg")
    assert page.cards[0].clock == "0:00"
    assert page.cards[0].score == pytest.approx(0.99, abs=0.0006)


def test_cr2_tc7_ties_and_a_missing_thumbnail_never_break_a_card(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        (
            "/seeded/p1.jpg",
            {
                "faces": 2,
                "similarities": [0.8, 0.8],
                "thumbnail_names": ["p1a.jpg", "p1b.jpg"],
            },
        ),
        (
            "/seeded/p2.jpg",
            {
                "faces": 2,
                "similarities": [0.9, 0.7],
                "thumbnail_names": [None, "p2b.jpg"],
            },
        ),
    )
    client = test_client(config, raise_server_exceptions=False)

    pages = [fetch(client) for _ in range(3)]

    for page in pages:
        assert page.status == 200
        assert sorted(page.paths) == ["/seeded/p1.jpg", "/seeded/p2.jpg"]
        assert page.card("/seeded/p2.jpg").img_src is None
    sources = {page.card("/seeded/p1.jpg").img_src for page in pages}
    assert len(sources) == 1
    assert sources <= {thumb("p1a.jpg"), thumb("p1b.jpg")}


def test_cr2_tc8_timestamps_are_truncated_to_whole_seconds(tmp_path: Path) -> None:
    seconds = {"a": 3.5, "b": 59.9, "c": 60.0, "d": 125.0}
    config = seed_library(
        tmp_path,
        *[
            (f"/seeded/{key}.mp4", {"media_type": "video", "timestamps": [value]})
            for key, value in seconds.items()
        ],
    )

    page = fetch(test_client(config))

    assert {c.path: c.clock for c in page.cards} == {
        "/seeded/a.mp4": "0:03",
        "/seeded/b.mp4": "0:59",
        "/seeded/c.mp4": "1:00",
        "/seeded/d.mp4": "2:05",
    }


def test_cr2_tc9_the_viewer_counts_files_not_matches(tmp_path: Path) -> None:
    kept = [f"/seeded/ok{n}.jpg" for n in range(5)]
    config = seed_library(
        tmp_path,
        *[(path, {"faces": 3 if n == 0 else 2}) for n, path in enumerate(kept)],
        ("/seeded/none.jpg", {"faces": 0}),
        ("/seeded/failed.jpg", {"status": "failed", "faces": 2}),
        ("/seeded/skipped.jpg", {"status": "skipped", "faces": 2}),
        ("/seeded/pending.jpg", {"status": "pending", "faces": 2}),
    )
    assert count(config, "matches") > 11

    page = fetch(test_client(config))

    assert sorted(page.paths) == kept
    assert page.total == 5


@pytest.mark.parametrize("case_id", ["TC-10"])
def test_cr2_tc10_only_processed_or_matched_media_with_a_match_are_listed(
    case_id: str, tmp_path: Path
) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/ok.jpg", {}),
        ("/seeded/m.jpg", {"status": "matched"}),
        ("/seeded/p.jpg", {"status": "pending"}),
        ("/seeded/n.jpg", {"faces": 0}),
        ("/seeded/f.jpg", {"status": "failed"}),
        ("/seeded/s.jpg", {"status": "skipped"}),
    )

    page = fetch(test_client(config))

    assert sorted(page.paths) == ["/seeded/m.jpg", "/seeded/ok.jpg"]


@pytest.mark.parametrize("stale_status", ["failed", "skipped"])
def test_cr2_tc11_a_failed_or_skipped_twin_is_not_a_copy(tmp_path: Path, stale_status: str) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/a.jpg", {"sha256": "S", "phash": PHASH, "dhash": DHASH}),
        ("/seeded/b.jpg", {"sha256": "S", "phash": PHASH, "dhash": DHASH, "status": stale_status}),
    )

    page = fetch(test_client(config))

    assert page.paths == ["/seeded/a.jpg"]
    assert page.cards[0].group == ""
    assert not page.has_text("copies")


# ---------------------------------------------------------------- copy grouping


def test_cr2_tc12_identical_content_is_grouped_and_labelled(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        ("/a/x.jpg", {"sha256": "S1", "similarity": 0.9}),
        ("/c/other.jpg", {"sha256": "S2", "similarity": 0.8}),
        ("/b/x.jpg", {"sha256": "S1", "similarity": 0.7}),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 3
    assert adjacent(page.paths, "/a/x.jpg", "/b/x.jpg")
    assert page.card("/a/x.jpg").group
    assert page.card("/a/x.jpg").group == page.card("/b/x.jpg").group
    assert page.card("/c/other.jpg").group == ""
    assert page.count_text(LABEL2) == 1


def test_cr2_tc13_a_resized_copy_with_close_hashes_is_grouped(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/a.jpg", {"sha256": "SA", "phash": PHASH, "dhash": DHASH, "similarity": 0.9}),
        ("/seeded/c.jpg", {"sha256": "SC", "similarity": 0.8}),
        (
            "/seeded/b.jpg",
            {
                "sha256": "SB",
                "phash": flip_bits(PHASH, 4),
                "dhash": flip_bits(DHASH, 3),
                "similarity": 0.7,
            },
        ),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 3
    assert adjacent(page.paths, "/seeded/a.jpg", "/seeded/b.jpg")
    assert page.card("/seeded/a.jpg").group
    assert page.card("/seeded/a.jpg").group == page.card("/seeded/b.jpg").group
    assert page.card("/seeded/c.jpg").group == ""
    assert page.count_text(LABEL2) == 1


def test_cr2_tc16_burst_shots_beyond_the_limit_are_not_grouped(tmp_path: Path) -> None:
    bases = ["ffff000000000000", "0000ffff00000000", "00000000ffff0000"]
    dbases = ["f0f0f0f0f0f0f0f0", "0f0f0f0f0f0f0f0f", "00ff00ff00ff00ff"]
    bits = [(5, 0), (0, 5), (5, 5)]
    entries = []
    for index, ((p_bits, d_bits), base, dbase) in enumerate(zip(bits, bases, dbases, strict=True)):
        entries.append(
            (f"/seeded/pair{index}_a.jpg", {"sha256": f"a{index}", "phash": base, "dhash": dbase})
        )
        entries.append(
            (
                f"/seeded/pair{index}_b.jpg",
                {
                    "sha256": f"b{index}",
                    "phash": flip_bits(base, p_bits),
                    "dhash": flip_bits(dbase, d_bits),
                },
            )
        )
    config = seed_library(tmp_path, *entries)

    page = fetch(test_client(config))

    assert len(page.cards) == 6
    assert [card.group for card in page.cards] == [""] * 6
    assert not page.has_text("copies")


def test_cr2_tc17_a_group_is_transitive_across_sha_and_hash_links(tmp_path: Path) -> None:
    c_p, c_d = flip_bits(PHASH, 8), flip_bits(DHASH, 8)
    b_p, b_d = flip_bits(c_p, 4, start=8), flip_bits(c_d, 4, start=8)
    config = seed_library(
        tmp_path,
        ("/seeded/a.jpg", {"sha256": "SAB", "phash": PHASH, "dhash": DHASH}),
        ("/seeded/b.jpg", {"sha256": "SAB", "phash": b_p, "dhash": b_d}),
        ("/seeded/c.jpg", {"sha256": "SC", "phash": c_p, "dhash": c_d}),
    )

    page = fetch(test_client(config))

    groups = {card.group for card in page.cards}
    assert len(page.cards) == 3
    assert len(groups) == 1
    assert groups != {""}
    assert page.count_text("Same photo \u00b7 3 copies") == 1


def test_cr2_tc22_videos_group_only_when_byte_identical(tmp_path: Path) -> None:
    video = {"media_type": "video", "phash": PHASH, "dhash": DHASH}
    config = seed_library(
        tmp_path,
        ("/seeded/v1.mp4", {**video, "sha256": "same"}),
        ("/seeded/v2.mp4", {**video, "sha256": "same"}),
        ("/seeded/v3.mp4", {**video, "sha256": "other3"}),
        ("/seeded/v4.mp4", {**video, "sha256": "other4"}),
        ("/seeded/photo.jpg", {"sha256": "photo", "phash": PHASH, "dhash": DHASH}),
    )

    page = fetch(test_client(config))

    assert page.card("/seeded/v1.mp4").group
    assert page.card("/seeded/v1.mp4").group == page.card("/seeded/v2.mp4").group
    for path in ("/seeded/v3.mp4", "/seeded/v4.mp4", "/seeded/photo.jpg"):
        assert page.card(path).group == ""
    assert page.count_text("2 copies") == 1


def test_cr2_tc24_a_limit_of_zero_groups_only_exact_matches(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        ("/seeded/x1.jpg", {"sha256": "x1", "phash": PHASH, "dhash": DHASH}),
        ("/seeded/x2.jpg", {"sha256": "x2", "phash": PHASH, "dhash": DHASH}),
        (
            "/seeded/y1.jpg",
            {"sha256": "y1", "phash": "00ff00ff00ff00ff", "dhash": "ff00ff00ff00ff00"},
        ),
        (
            "/seeded/y2.jpg",
            {
                "sha256": "y2",
                "phash": flip_bits("00ff00ff00ff00ff", 1),
                "dhash": "ff00ff00ff00ff00",
            },
        ),
        ("/seeded/z1.jpg", {"sha256": "z"}),
        ("/seeded/z2.jpg", {"sha256": "z"}),
        viewer={"copy_max_distance": 0},
    )

    page = fetch(test_client(config))

    assert page.card("/seeded/x1.jpg").group
    assert page.card("/seeded/x1.jpg").group == page.card("/seeded/x2.jpg").group
    assert page.card("/seeded/z1.jpg").group
    assert page.card("/seeded/z1.jpg").group == page.card("/seeded/z2.jpg").group
    assert page.card("/seeded/y1.jpg").group == ""
    assert page.card("/seeded/y2.jpg").group == ""


def group_library(tmp_path: Path) -> Any:
    return seed_library(
        tmp_path,
        ("/z/g1.jpg", {"sha256": "G", "similarity": 0.60}),
        ("/y/g2.jpg", {"sha256": "G", "similarity": 0.90}),
        ("/s/s1.jpg", {"sha256": "S1", "similarity": 0.80}),
        ("/s/s2.jpg", {"sha256": "S2", "similarity": 0.50}),
    )


def test_cr2_tc28_a_group_takes_the_position_of_its_best_member(tmp_path: Path) -> None:
    client = test_client(group_library(tmp_path))

    by_similarity = fetch(client, "sort=similarity").paths
    by_path = fetch(client, "sort=path").paths

    assert by_similarity == ["/y/g2.jpg", "/z/g1.jpg", "/s/s1.jpg", "/s/s2.jpg"]
    assert by_path == ["/s/s1.jpg", "/s/s2.jpg", "/y/g2.jpg", "/z/g1.jpg"]


# ---------------------------------------------------------------- pagination, sorting, parameters


def many(tmp_path: Path, total: int, **kwargs: Any) -> Any:
    return seed_library(tmp_path, *photos(*numbered("/seeded/p", total), **kwargs))


def test_cr2_tc30_pages_split_the_results_without_gaps_or_repeats(tmp_path: Path) -> None:
    config = many(tmp_path, 130)
    client = test_client(config)

    pages = [fetch(client, f"per_page=50&page={number}") for number in (1, 2, 3)]

    assert [len(page.cards) for page in pages] == [50, 50, 30]
    everything = [path for page in pages for path in page.paths]
    assert len(everything) == len(set(everything)) == 130
    for number, page in enumerate(pages, start=1):
        assert (page.page_no, page.pages, page.total) == (number, 3, 130)
        assert page.has_pagination
    assert pages[0].rel_href("prev") is None and pages[0].rel_href("next")
    assert pages[1].rel_href("prev") and pages[1].rel_href("next")
    assert pages[2].rel_href("prev") and pages[2].rel_href("next") is None
    assert follow(client, str(pages[0].rel_href("next"))).paths == pages[1].paths
    assert follow(client, str(pages[1].rel_href("prev"))).paths == pages[0].paths
    assert follow(client, str(pages[1].rel_href("next"))).paths == pages[2].paths


def test_cr2_tc32_only_the_five_page_sizes_are_accepted(tmp_path: Path) -> None:
    client = test_client(many(tmp_path, 260))

    default = fetch(client)

    assert len(default.cards) == 50
    assert default.option_values("per_page") == ["10", "20", "50", "100", "200"]
    assert default.control("per_page") == "50"
    for size in (10, 20, 50, 100, 200):
        page = fetch(client, f"per_page={size}")
        assert len(page.cards) == size
        assert page.control("per_page") == str(size)
    for size in (11, 199, 201):
        page = fetch(client, f"per_page={size}")
        assert len(page.cards) == 50
        assert page.control("per_page") == "50"


def test_cr2_tc35_a_huge_group_gets_its_own_page_and_a_page_past_the_end_is_clamped(
    tmp_path: Path,
) -> None:
    config = seed_library(tmp_path, *photos(*numbered("/seeded/c", 300), sha256="same"))
    client = test_client(config)

    first = fetch(client, "per_page=10")
    beyond = fetch(client, "per_page=10&page=9999")

    assert len(first.cards) == 300
    assert first.pages == 1
    assert first.count_text("Same photo \u00b7 300 copies") == 1
    assert beyond.status == 200
    assert sorted(beyond.paths) == sorted(first.paths)


def sort_library(tmp_path: Path) -> Any:
    return seed_library(
        tmp_path,
        ("/m/b.jpg", {"similarity": 0.8, "modified_time": 100.0}),
        ("/m/a.jpg", {"similarity": 0.8, "modified_time": 300.0}),
        ("/m/c.jpg", {"similarity": 0.9, "modified_time": 200.0}),
        ("/m/d.jpg", {"similarity": 0.5, "modified_time": 400.0}),
    )


def test_cr2_tc36_each_sort_orders_by_its_key_with_path_as_the_tiebreaker(tmp_path: Path) -> None:
    client = test_client(sort_library(tmp_path))
    expected = {
        "similarity": ["/m/c.jpg", "/m/a.jpg", "/m/b.jpg", "/m/d.jpg"],
        "newest": ["/m/d.jpg", "/m/a.jpg", "/m/c.jpg", "/m/b.jpg"],
        "path": ["/m/a.jpg", "/m/b.jpg", "/m/c.jpg", "/m/d.jpg"],
    }

    for sort, paths in expected.items():
        assert fetch(client, f"sort={sort}").paths == paths
        assert fetch(client, f"sort={sort}").paths == paths
    assert fetch(client).paths == expected["similarity"]


@pytest.mark.parametrize("sort", ["similarity", "newest", "path"])
def test_cr2_tc37_identical_keys_fall_back_to_path_order_on_every_load(
    tmp_path: Path, sort: str
) -> None:
    paths = numbered("/s/p", 20)
    shuffled = paths[:]
    random.Random(11).shuffle(shuffled)
    config = seed_library(
        tmp_path, *[(p, {"similarity": 0.7, "modified_time": 500.0}) for p in shuffled]
    )
    client = test_client(config)

    first = fetch(client, f"sort={sort}").paths
    second = fetch(client, f"sort={sort}").paths

    assert first == paths
    assert second == first


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "", "1.5", "%00"])
def test_cr2_tc38_an_invalid_page_number_shows_the_first_page(tmp_path: Path, bad: str) -> None:
    config = seed_library(
        tmp_path,
        *[(p, {"similarity": 0.4 + i / 1000}) for i, p in enumerate(numbered("/seeded/p", 60))],
    )
    client = test_client(config, raise_server_exceptions=False)
    default = fetch(client)

    page = fetch(client, f"page={bad}")

    assert page.status == 200
    assert page.paths == default.paths
    assert len(page.cards) == 50
    assert (page.page_no, page.pages, page.total) == (1, 2, 60)


@pytest.mark.parametrize("page_number", ["999", "9" * 26, "3"])
def test_cr2_tc39_a_page_past_the_end_shows_the_last_page(tmp_path: Path, page_number: str) -> None:
    client = test_client(many(tmp_path, 60), raise_server_exceptions=False)
    first = fetch(client)

    page = fetch(client, f"page={page_number}")

    assert page.status == 200
    assert len(page.cards) == 10
    assert not set(page.paths) & set(first.paths)
    assert (page.page_no, page.pages) == (2, 2)


def test_cr2_tc39_a_filtered_page_past_the_end_says_there_are_no_results(tmp_path: Path) -> None:
    client = test_client(many(tmp_path, 60), raise_server_exceptions=False)

    page = fetch(client, "q=zzz-nothing&page=5")

    assert page.status == 200
    assert page.cards == []
    assert "No results for these filters" in page.html


@pytest.mark.parametrize(
    "query",
    [
        "per_page=37",
        "per_page=0",
        "per_page=-5",
        "per_page=abc",
        "per_page=10000",
        "sort=bogus",
        "type=gif",
        "type=",
        "bookmarked=abc",
    ],
)
def test_cr2_tc40_invalid_parameters_fall_back_to_the_defaults(tmp_path: Path, query: str) -> None:
    entries = [(f"/seeded/img{n:02d}.jpg", {"similarity": 0.4 + n / 1000}) for n in range(40)] + [
        (f"/seeded/vid{n:02d}.mp4", {"media_type": "video", "similarity": 0.5 + n / 1000})
        for n in range(20)
    ]
    client = test_client(seed_library(tmp_path, *entries), raise_server_exceptions=False)
    default = fetch(client)

    page = fetch(client, query)

    assert page.status == 200
    assert len(default.cards) == 50
    if query.startswith("bookmarked"):
        return
    assert page.paths == default.paths
    assert page.total == 60
    assert {card.type for card in page.cards} == {"image", "video"}


def test_cr2_tc40_a_valid_filter_survives_an_invalid_page(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        *[(f"/seeded/beta{n}.jpg", {}) for n in range(5)],
        *[(f"/seeded/other{n}.jpg", {}) for n in range(5)],
    )

    page = fetch(test_client(config, raise_server_exceptions=False), "page=abc&q=beta")

    assert page.status == 200
    assert len(page.cards) == 5
    assert all("beta" in card.path for card in page.cards)


def test_cr2_tc42_an_empty_library_shows_the_first_run_hint(tmp_path: Path) -> None:
    only_identity = make_config(tmp_path / "empty")
    with open_db(only_identity) as db:
        seed_identity(db)
    stale = seed_library(
        tmp_path / "stale",
        ("/seeded/f.jpg", {"status": "failed"}),
        ("/seeded/s.jpg", {"status": "skipped"}),
    )

    for config in (only_identity, stale):
        client = test_client(config, raise_server_exceptions=False)
        for raw in (None, "page=7"):
            page = fetch(client, raw)
            assert page.status == 200
            assert page.cards == []
            assert "No matches yet" in page.html
            assert "scan" in page.html.lower()
            assert not page.has_pagination


# ---------------------------------------------------------------- filters and URL state


def test_cr2_tc43_search_filters_across_all_pages_case_insensitively(tmp_path: Path) -> None:
    holiday = [f"/seeded/{'HoLiDaY' if n % 2 else 'holiday'}_{n:03d}.jpg" for n in range(70)]
    work = [f"/seeded/work_{n:03d}.jpg" for n in range(50)]
    client = test_client(seed_library(tmp_path, *holiday, *work))

    first = fetch(client, "q=holiday&per_page=50")
    second = fetch(client, "q=holiday&per_page=50&page=2")

    assert (len(first.cards), len(second.cards)) == (50, 20)
    assert all("holiday" in path for path in first.paths + second.paths)
    assert first.total == second.total == 70


def test_cr2_tc44_search_text_is_matched_literally(tmp_path: Path) -> None:
    names = [
        "/s/50%.jpg",
        "/s/500.jpg",
        "/s/a_b.jpg",
        "/s/axb.jpg",
        "/s/back\\slash.jpg",
        "/s/My Holiday 2024.jpg",
        "/s/\u00fcn\u00ef.jpg",
    ]
    client = test_client(seed_library(tmp_path, *names))
    wanted = {
        "50%": "/s/50%.jpg",
        "a_b": "/s/a_b.jpg",
        "back\\slash": "/s/back\\slash.jpg",
        "HOLIDAY": "/s/My Holiday 2024.jpg",
        "my holiday": "/s/My Holiday 2024.jpg",
        "\u00fcn\u00ef": "/s/\u00fcn\u00ef.jpg",
    }

    for text, path in wanted.items():
        page = fetch(client, {"q": text})
        assert page.paths == [path.lower()], text
        assert page.total == 1, text


def test_cr2_tc45_hostile_search_text_is_harmless(tmp_path: Path) -> None:
    config = seed_library(tmp_path, "/seeded/a.jpg", "/seeded/b.jpg", "/seeded/c.jpg")
    client = test_client(config, raise_server_exceptions=False)

    for text in ("' OR 1=1 --", "'; DROP TABLE media; --"):
        page = fetch(client, {"q": text})
        assert page.status == 200
        assert page.cards == []
        assert "No results for these filters" in page.html
    for raw in ("q=%00", "q=%ff"):
        assert fetch(client, raw).status == 200
    long_text = "a" * 10000
    marks = "e" + "\u0301" * 2000
    for text in (long_text, marks):
        page = fetch(client, {"q": text})
        assert page.status == 200
        assert page.control("q") == text
    everything = fetch(client, "q=")
    assert everything.status == 200
    assert len(everything.cards) == 3
    assert (count(config, "media"), count(config, "matches"), count(config, "bookmarks")) == (
        3,
        3,
        0,
    )


def test_cr2_tc46_filters_that_match_nothing_offer_a_way_back(tmp_path: Path) -> None:
    config = seed_library(tmp_path, "/seeded/a.jpg", "/seeded/b.jpg", "/seeded/c.jpg")
    client = test_client(config, raise_server_exceptions=False)

    page = fetch(client, "q=zzz&type=video&bookmarked=1")
    nothing_saved = fetch(client, "bookmarked=1")

    for empty in (page, nothing_saved):
        assert empty.status == 200
        assert empty.cards == []
        assert "No results for these filters" in empty.html
        assert "No matches yet" not in empty.html
        assert not empty.has_pagination
    href = page.clear_href()
    assert href is not None
    assert not {"q", "type", "bookmarked"} & set(query_of(href))
    assert len(follow(client, href).cards) == 3


def test_cr2_tc47_the_type_filter_lists_only_that_media_type(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        "/seeded/a.jpg",
        "/seeded/b.jpg",
        "/seeded/c.jpg",
        ("/seeded/d.mp4", {"media_type": "video"}),
        ("/seeded/e.mp4", {"media_type": "video"}),
    )
    client = test_client(config)

    images = fetch(client, "type=image")
    videos = fetch(client, "type=video")

    assert [c.type for c in images.cards] == ["image"] * 3
    assert [c.type for c in videos.cards] == ["video"] * 2
    assert (images.total, videos.total) == (3, 2)


def test_cr2_tc48_the_bookmarked_filter_lists_only_starred_files(tmp_path: Path) -> None:
    config = seed_library(tmp_path, *numbered("/seeded/p", 5))
    with open_db(config) as db:
        db.set_bookmark("/seeded/p001.jpg", True)
        db.set_bookmark("/seeded/p003.jpg", True)

    page = fetch(test_client(config), "bookmarked=1")

    assert sorted(page.paths) == ["/seeded/p001.jpg", "/seeded/p003.jpg"]
    assert [card.bookmarked for card in page.cards] == [True, True]
    assert page.total == 2


def test_cr2_tc49_filters_apply_to_files_not_to_whole_copy_groups(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        ("/s/holiday/x.jpg", {"sha256": "same"}),
        ("/s/work/x.jpg", {"sha256": "same"}),
        ("/s/misc/x.jpg", {"sha256": "same"}),
    )
    with open_db(config) as db:
        db.set_bookmark("/s/work/x.jpg", True)
    client = test_client(config, raise_server_exceptions=False)

    searched = fetch(client, "q=holiday")
    starred = fetch(client, "bookmarked=1")

    assert (searched.status, starred.status) == (200, 200)
    assert searched.paths == ["/s/holiday/x.jpg"] and searched.total == 1
    assert starred.paths == ["/s/work/x.jpg"] and starred.total == 1


def mixed_library(tmp_path: Path) -> Any:
    return seed_library(
        tmp_path,
        ("/seeded/Beta.jpg", {}),
        ("/seeded/Alpha.jpg", {}),
        ("/seeded/Clip.mp4", {"media_type": "video"}),
    )


def test_cr2_tc50_the_controls_show_the_parameters_in_the_url(tmp_path: Path) -> None:
    client = test_client(mixed_library(tmp_path))

    page = fetch(client, "q=beta&type=video&sort=path&per_page=20&bookmarked=1")
    plain = fetch(client)

    assert page.control("q") == "beta"
    assert page.control("type") == "video"
    assert page.control("sort") == "path"
    assert page.control("per_page") == "20"
    assert page.control("bookmarked") is True
    assert plain.control("q") == ""
    assert plain.control("type") in ("", "all")
    assert plain.control("sort") == "similarity"
    assert plain.control("per_page") == "50"
    assert plain.control("bookmarked") is False


def test_cr2_tc51_links_keep_every_parameter_and_the_form_never_sets_a_page(tmp_path: Path) -> None:
    text = "a&b #1+\u00e9"
    paths = [f"/seeded/{text} <script>{n:02d}.jpg" for n in range(25)]
    config = seed_library(tmp_path, *paths)
    with open_db(config) as db:
        for path in paths:
            db.set_bookmark(path, True)
    client = test_client(config)
    params = {"q": text, "type": "image", "sort": "path", "per_page": "10", "bookmarked": "1"}

    first = fetch(client, params)
    next_href = first.rel_href("next")

    assert next_href is not None
    assert first.rel_href("prev") is None
    wanted = {key: [value] for key, value in params.items()}
    assert query_of(next_href) == {**wanted, "page": ["2"]}
    second = follow(client, next_href)
    assert second.page_no == 2
    assert second.control("q") == text
    assert second.control("type") == "image"
    assert second.control("sort") == "path"
    assert second.control("per_page") == "10"
    assert second.control("bookmarked") is True
    last = fetch(client, {**params, "page": "3"})
    assert last.rel_href("next") is None and last.rel_href("prev")
    assert "page" not in first.control_names
    assert first.form_methods == ["get"]


# ---------------------------------------------------------------- bookmarks and the cache


def test_cr2_tc64_a_changed_bookmark_shows_without_any_other_change(tmp_path: Path) -> None:
    config = many(tmp_path, 3)
    client = test_client(config)
    path = "/seeded/p001.jpg"
    assert fetch(client).card(path).bookmarked is False

    with open_db(config) as db:
        db.set_bookmark(path, True)
    starred = fetch(client)
    with open_db(config) as db:
        db.set_bookmark(path, False)
    cleared = fetch(client)

    assert (starred.card(path).bookmarked, starred.bookmark_count) == (True, 1)
    assert (cleared.card(path).bookmarked, cleared.bookmark_count) == (False, 0)


# ---------------------------------------------------------------- escaping and internal paths


def test_cr2_tc72_hostile_parameters_are_escaped_and_never_reflected(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        *[f'/seeded/"><script>alert(1)</script>{n:02d}.jpg' for n in range(60)],
    )
    client = test_client(config, raise_server_exceptions=False)
    plain_scripts = fetch(client).scripts
    hostile = '"><img src=x onerror=alert(1)>'

    for text in ('"><script>alert(1)</script>', '"'):
        for number in (1, 2):
            page = fetch(client, {"q": text, "page": str(number)})
            assert page.status == 200
            assert page.control("q") == text
            assert "onerror" not in page.attribute_names
            assert page.scripts == plain_scripts
            links = page.non_file_links()
            assert links, "a two page result must link to the other page"
            for href in links:
                assert query_of(href)["q"] == [text]
                assert not any(char in href for char in '"<>')
    reflected = fetch(
        client, {"sort": hostile, "type": hostile, "per_page": hostile, "page": hostile}
    )
    assert reflected.status == 200
    assert "onerror" not in reflected.attribute_names
    assert "src=x" not in reflected.html
    assert reflected.control("sort") == "similarity"
    assert reflected.control("per_page") == "50"


def test_cr2_tc73_hostile_copy_groups_and_types_stay_inert(tmp_path: Path) -> None:
    hostile = '"><img src=x onerror=alert(1)>'
    first, second = '/one/<script>x</script>"&.jpg', "/two/o'k.jpg"
    config = seed_library(
        tmp_path,
        (first, {"sha256": hostile}),
        (second, {"sha256": hostile}),
        ("/three/odd.jpg", {"media_type": hostile}),
    )

    page = fetch(test_client(config))

    assert len(page.cards) == 3
    assert page.card(first).group
    assert page.card(first).group == page.card(second).group
    assert "onerror" not in page.attribute_names
    assert "<script>x" not in page.html
    assert "&lt;script&gt;x" in page.html
    assert page.count_text("2 copies") == 1
    assert all(str(card.media_id).isdigit() for card in page.cards)
    assert sorted(page.paths) == sorted(p.lower() for p in (first, second, "/three/odd.jpg"))


def test_cr2_tc74_files_under_the_app_folders_are_never_listed(tmp_path: Path) -> None:
    base = tmp_path
    config = make_config(base)
    inside = {
        "out": config.output_dir / "internal_a.jpg",
        "ref": config.reference_path / "internal_b.jpg",
        "store": config.reference_store_path / "internal_c.jpg",
    }
    outside = {
        "norm1": base / "photos" / "norm1.jpg",
        "norm2": base / "photos" / "norm2.jpg",
        "old_out": base / "outputs_old" / "x.jpg",
        "ref2": base / "reference2" / "y.jpg",
    }
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, inside["out"], sha256="shared")
        seed_media(db, inside["ref"])
        seed_media(db, inside["store"])
        seed_media(db, outside["norm1"], sha256="shared")
        for key in ("norm2", "old_out", "ref2"):
            seed_media(db, outside[key])
        db.set_bookmark(str(inside["out"]), True)
    client = test_client(config)

    page = fetch(client)
    starred = fetch(client, "bookmarked=1")

    assert sorted(page.paths) == sorted(str(p).lower() for p in outside.values())
    assert page.card(outside["norm1"]).group == ""
    assert page.total == 4
    assert page.bookmark_count == 0
    assert starred.cards == []
    assert starred.bookmark_count == 0


# ---------------------------------------------------------------- compatibility and cache


def test_cr2_tc80_the_viewer_does_not_read_every_match_through_search_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = seed_library(tmp_path, *[f"/seeded/a{n:03d}.jpg" for n in range(60)])

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the viewer must use the paged query, not search_matches")

    monkeypatch.setattr(Database, "search_matches", forbidden)
    client = test_client(config, raise_server_exceptions=False)

    plain = fetch(client)
    paged = fetch(client, "q=a&page=2")

    assert plain.status == 200 and len(plain.cards) == 50
    assert paged.status == 200 and len(paged.cards) == 10


def set_status(db: Database, path: str, status: str) -> None:
    db.upsert_media(
        path=Path(path),
        inode=1,
        device=1,
        size=2048,
        modified_time=1000.0,
        media_type="image",
        status=status,
    )


def test_cr2_tc83_every_kind_of_database_change_shows_on_the_next_request(tmp_path: Path) -> None:
    gone_root = tmp_path / "gone_root"
    gone = str(gone_root / "x.jpg")
    config = seed_library(
        tmp_path,
        ("/seeded/g1.jpg", {"sha256": "G", "similarity": 0.9}),
        ("/seeded/g2.jpg", {"sha256": "G", "similarity": 0.8}),
        ("/seeded/s_a.jpg", {"similarity": 0.7}),
        ("/seeded/s_b.jpg", {"similarity": 0.5}),
        (gone, {"similarity": 0.4}),
    )
    client = test_client(config)
    assert len(fetch(client).cards) == 5

    with open_db(config) as db:
        set_status(db, "/seeded/s_a.jpg", "failed")
    after_status = fetch(client)

    with open_db(config) as db:
        seed_media(db, Path("/seeded/s_b.jpg"), similarity=0.99)
    after_matches = fetch(client)

    with open_db(config) as db:
        seed_media(db, Path("/seeded/g3.jpg"), sha256="G", similarity=0.6)
    after_copy = fetch(client)

    with open_db(config) as db:
        prune(db, [gone_root])
    after_prune = fetch(client)

    with open_db(config) as db:
        db.upsert_media(
            path=Path("/seeded/g3.jpg"),
            inode=1,
            device=1,
            size=2048,
            modified_time=1000.0,
            media_type="image",
            status="processed",
            sha256="OTHER",
        )
    after_rehash = fetch(client)

    assert "/seeded/s_a.jpg" not in after_status.paths
    assert after_matches.paths[0] == "/seeded/s_b.jpg"
    assert after_matches.card("/seeded/s_b.jpg").score == pytest.approx(0.99, abs=0.0006)
    assert after_copy.count_text("3 copies") == 1
    assert gone.lower() in after_copy.paths
    assert gone.lower() not in after_prune.paths
    assert after_rehash.count_text("3 copies") == 0
    assert after_rehash.count_text("2 copies") == 1
    assert after_rehash.card("/seeded/g3.jpg").group == ""


# ---------------------------------------------------------------- markup hooks


def test_cr2_tc84_every_card_carries_the_hooks_the_page_scripts_and_tests_rely_on(
    tmp_path: Path,
) -> None:
    hostile = ["/h/<b>one</b>.jpg", '/h/"two".jpg', "/h/a&b.jpg"]
    config = seed_library(
        tmp_path,
        ("/seeded/starred.jpg", {"similarity": 0.99}),
        ("/seeded/plain.jpg", {"similarity": 0.98}),
        ("/seeded/clip.mp4", {"media_type": "video", "similarity": 0.97}),
        ("/seeded/c1.jpg", {"sha256": "C", "similarity": 0.96}),
        ("/seeded/c2.jpg", {"sha256": "C", "similarity": 0.95}),
        *[(path, {"sha256": "H", "similarity": 0.9}) for path in hostile],
    )
    with open_db(config) as db:
        db.set_bookmark("/seeded/starred.jpg", True)
    ids = {
        row["path"].lower(): str(row["id"]) for row in query(config, "SELECT id, path FROM media")
    }
    stored = {p.lower() for p in bookmark_paths(config)}

    page = fetch(test_client(config))

    assert len(page.cards) == 8
    assert len({c.media_id for c in page.cards}) == 8
    for card in page.cards:
        assert card.media_id == ids[card.path]
        assert card.type in ("image", "video")
        assert card.group is not None
        assert card.bookmarked is (card.path in stored)
    assert {c.group for c in page.cards if c.path.startswith("/seeded/c")} != {""}
    singles = ("/seeded/starred.jpg", "/seeded/plain.jpg", "/seeded/clip.mp4")
    assert [page.card(p).group for p in singles] == ["", "", ""]
    first = page.card("/seeded/c1.jpg").group
    second = page.card(hostile[0]).group
    assert first == page.card("/seeded/c2.jpg").group
    assert second == page.card(hostile[1]).group == page.card(hostile[2]).group
    assert first and second and first != second
    assert page.count_text("2 copies") == 1
    assert page.count_text("3 copies") == 1
