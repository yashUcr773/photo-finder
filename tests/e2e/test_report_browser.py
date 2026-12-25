from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig
from photos_finder.reports.generator import generate_html
from tests.helpers.browser import file_url, thumbnails_loaded, visible_paths
from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.scan_env import make_config

UNICODE_NAME = "ünï 日本 & co.jpg"


def seeded_report(tmp_path: Path) -> tuple[AppConfig, Path, dict[str, Path]]:
    config = make_config(tmp_path)
    paths = {
        "alpha": Path("/seeded/Alpha Photo.jpg"),
        "unicode": Path(f"/seeded/{UNICODE_NAME}"),
        "movie": Path("/seeded/holiday/Movie.avi"),
        "clip": Path("/seeded/holiday/Clip.avi"),
    }
    with open_db(config) as db:
        seed_identity(db)
        for key, path in paths.items():
            seed_media(
                db,
                path,
                media_type="video" if path.suffix == ".avi" else "image",
                thumbnails_dir=config.thumbnails_dir,
                thumbnail_names=[f"{key}.jpg"],
                timestamp=1.0 if path.suffix == ".avi" else None,
            )
    return config, generate_html(config), paths


def lower(paths: list[Path]) -> set[str]:
    return {str(path).lower() for path in paths}


def test_tc70_search_and_type_filter_in_the_static_report(
    tmp_path: Path, chromium_page: Any
) -> None:
    config, report, paths = seeded_report(tmp_path)
    page = chromium_page

    page.goto(file_url(report))
    page.wait_for_selector(".card")

    assert set(visible_paths(page)) == lower(list(paths.values()))
    assert thumbnails_loaded(page)
    page.fill("#search", "alpha")
    assert set(visible_paths(page)) == lower([paths["alpha"]])
    page.fill("#search", "")
    page.select_option("#type", "video")
    assert set(visible_paths(page)) == lower([paths["movie"], paths["clip"]])
    assert thumbnails_loaded(page)
    assert config.thumbnails_dir.exists()


def test_tc71_search_edge_cases_leave_no_javascript_errors(
    tmp_path: Path, chromium_page: Any
) -> None:
    _config, report, paths = seeded_report(tmp_path)
    page = chromium_page
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    everything = lower(list(paths.values()))

    page.goto(file_url(report))
    page.wait_for_selector(".card")
    page.fill("#search", "zzz-no-such-file")
    assert visible_paths(page) == []
    page.fill("#search", "ALPHA pho")
    assert set(visible_paths(page)) == lower([paths["alpha"]])
    page.fill("#search", "")
    assert set(visible_paths(page)) == everything
    page.fill("#search", "日本")
    assert set(visible_paths(page)) == lower([paths["unicode"]])
    page.fill("#search", "")
    page.select_option("#type", "video")
    page.fill("#search", "alpha")
    assert visible_paths(page) == []
    assert errors == []


def test_tc72_report_of_an_empty_database_still_loads(tmp_path: Path, chromium_page: Any) -> None:
    config = make_config(tmp_path)
    report = generate_html(config)
    page = chromium_page
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(file_url(report))
    page.fill("#search", "anything")
    page.select_option("#type", "video")

    assert page.locator(".card").count() == 0
    assert errors == []
