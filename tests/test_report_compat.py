"""The static report and search_matches stay as they are (CR-002, AC-28)."""

import re
from pathlib import Path

import pytest

from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.html_tools import parse_page
from tests.helpers.scan_env import make_config
from tests.helpers.web import md_matches, report_texts


@pytest.mark.parametrize("case_id", ["TC-79"])
def test_cr2_tc79_search_matches_and_the_static_report_keep_one_entry_per_match(case_id: str, 
    tmp_path: Path,
) -> None:
    config = make_config(tmp_path)
    photo = Path("/seeded/50%/photo.jpg")
    video = Path("/seeded/clip.mp4")
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, photo, faces=2, similarities=[0.7, 0.9])
        seed_media(
            db,
            video,
            media_type="video",
            faces=3,
            similarities=[0.6, 0.8, 0.95],
            timestamps=[1.0, 2.0, 3.0],
        )

        everything = db.search_matches(limit=1000)
        by_type = db.search_matches(media_type="video", limit=1000)
        by_floor = db.search_matches(min_similarity=0.85, limit=1000)
        by_path = db.search_matches(path_contains="50%", limit=1000)
        capped = db.search_matches(limit=2)
    markdown, html = report_texts(config)

    similarities = [row["similarity"] for row in everything]
    assert similarities == sorted(similarities, reverse=True)
    assert len(everything) == 5
    assert len(by_type) == 3
    assert {row["path"] for row in by_floor} == {str(photo), str(video)}
    assert {row["path"] for row in by_path} == {str(photo)}
    assert len(capped) == 2
    assert len(parse_page(html).cards()) == 5
    assert len(re.findall(r"\(file://(.*?)\)", md_matches(markdown))) == 5
