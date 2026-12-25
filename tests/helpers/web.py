"""Report and web page access for tests."""

from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig
from photos_finder.reports.generator import generate_html, generate_markdown
from photos_finder.web.app import create_app
from tests.helpers.html_tools import parse_page


def test_client(config: AppConfig) -> Any:
    """FastAPI TestClient for create_app(config). Needs httpx in the dev extra."""
    from fastapi.testclient import TestClient

    return TestClient(create_app(config))


test_client.__test__ = False  # type: ignore[attr-defined]


def web_page(config: AppConfig) -> str:
    """Body of GET /."""
    response = test_client(config).get("/")
    assert response.status_code == 200
    return str(response.text)


def md_matches(markdown: str) -> str:
    """The Matches table of results.md, without the failure sections."""
    start = markdown.index("## Matches")
    end = markdown.index("## Actionable Failures")
    return markdown[start:end]


def report_texts(config: AppConfig) -> tuple[str, str]:
    """Generate results.md and results.html and return their text."""
    markdown = generate_markdown(config).read_text(encoding="utf-8")
    html = generate_html(config).read_text(encoding="utf-8")
    return markdown, html


def listed_in_report(config: AppConfig, path: Path) -> dict[str, bool]:
    """Whether the path appears as a match in md, html and the web page."""
    markdown, html = report_texts(config)
    lowered = str(path).lower()
    return {
        "md": str(path) in md_matches(markdown),
        "html": lowered in parse_page(html).card_paths(),
    }
