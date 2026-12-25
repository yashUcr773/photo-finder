import re
from pathlib import Path

import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.reports.generator import (
    filter_internal_matches,
    generate_html,
    generate_markdown,
    is_internal_path,
    split_failed_media,
)
from tests.helpers.cli import CliEnv, write_config_file
from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.html_tools import parse_page
from tests.helpers.scan_env import make_config
from tests.helpers.web import md_matches, report_texts, web_page

HOSTILE = "/tmp/<script>alert(1)</script>\"'&.jpg"


def seed_statuses(config: AppConfig) -> Path:
    with open_db(config) as db:
        seed_identity(db)
        for status in ("processed", "skipped", "failed", "pending"):
            seed_media(db, Path(f"/seeded/{status}.jpg"), status=status)
    return Path("/seeded/processed.jpg")


@pytest.mark.parametrize("surface", ["markdown", "html", "web"])
def test_tc31_every_surface_lists_only_processed_media(tmp_path: Path, surface: str) -> None:
    config = make_config(tmp_path)
    processed = seed_statuses(config)

    if surface == "markdown":
        listed = re.findall(r"\(file://(.*?)\)", md_matches(report_texts(config)[0]))
    elif surface == "html":
        listed = parse_page(report_texts(config)[1]).card_paths()
    else:
        listed = parse_page(web_page(config)).card_paths()

    assert {path.lower() for path in listed} == {str(processed).lower()}


def test_tc54_hostile_path_is_escaped_in_the_reports(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, Path(HOSTILE))

    markdown, html = report_texts(config)

    assert "<script>alert(1)" not in html
    assert parse_page(html).card_paths() == [HOSTILE.lower()]
    assert len(parse_page(html).by_tag("script")) == 1
    assert (config.reports_dir / "results.md").exists()
    assert "alert(1)" in markdown


def test_tc55_report_lists_unusual_names_exactly_once(tmp_path: Path, cli_env: CliEnv) -> None:
    config = make_config(tmp_path)
    paths = [Path("/seeded/my photo é 日本.jpg"), Path('/seeded/a&b "q".jpg')]
    with open_db(config) as db:
        seed_identity(db)
        for path in paths:
            seed_media(db, path)

    result = cli_env.run("report", write_config_file(config, tmp_path / "config.yaml"))

    assert result.exit_code == 0, result.output
    markdown = (config.reports_dir / "results.md").read_text(encoding="utf-8")
    html = (config.reports_dir / "results.html").read_text(encoding="utf-8")
    card_paths = parse_page(html).card_paths()
    for path in paths:
        assert markdown.count(f"file://{path}") == 1
        assert card_paths.count(str(path).lower()) == 1
    assert "a&amp;b &quot;q&quot;.jpg" in html
    assert 'a&b "q".jpg</a>' not in html


def test_tc88_reports_hide_internal_paths_and_section_failures(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    internal = config.output_dir / "reference" / "me.jpg"
    matched = Path("/seeded/matched.jpg")
    failed = Path("/seeded/broken.jpg")
    noise = Path("/seeded/node_modules/pkg/index.d.ts")
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, matched)
        seed_media(db, internal)
        seed_media(db, failed, status="failed", faces=0, error="cannot identify image file")
        seed_media(db, noise, status="failed", faces=0, media_type="video", error="cannot open")
        rows = db.search_matches(limit=100)
        failed_rows = db.conn.execute(
            "SELECT path, media_type, error, scanned_at FROM media WHERE scan_status = 'failed'"
        ).fetchall()

    assert is_internal_path(internal, config)
    assert not is_internal_path(matched, config)
    assert {r["path"] for r in filter_internal_matches(rows, config)} == {str(matched)}
    actionable, expected_noise = split_failed_media(failed_rows)
    assert [r["path"] for r in actionable] == [str(failed)]
    assert [r["path"] for r in expected_noise] == [str(noise)]

    markdown_path = generate_markdown(config)
    html_path = generate_html(config)

    assert markdown_path.parent == config.reports_dir
    assert html_path.parent == config.reports_dir
    markdown = markdown_path.read_text(encoding="utf-8")
    assert str(matched) in md_matches(markdown)
    assert str(internal) not in markdown
    assert str(failed) in markdown.split("## Actionable Failures")[1]
    assert parse_page(html_path.read_text(encoding="utf-8")).card_paths() == [str(matched).lower()]
