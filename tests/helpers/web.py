"""Report and web page access for tests."""

from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig
from photos_finder.reports.generator import generate_html, generate_markdown
from photos_finder.web.app import create_app
from tests.helpers.html_tools import parse_page


def test_client(
    config: AppConfig,
    base_url: str = "http://testserver",
    raise_server_exceptions: bool = True,
) -> Any:
    """FastAPI TestClient for create_app(config). Needs httpx in the dev extra.

    BR-009 rejects state-changing requests whose Host is not 127.0.0.1:<port> or localhost:<port>,
    so write tests pass base_url="http://127.0.0.1:8765" (see guarded_client).
    """
    from fastapi.testclient import TestClient

    return TestClient(
        create_app(config), base_url=base_url, raise_server_exceptions=raise_server_exceptions
    )


test_client.__test__ = False  # type: ignore[attr-defined]


GUARD_HOST = "127.0.0.1:8765"


def guarded_client(config: AppConfig, raise_server_exceptions: bool = False) -> Any:
    """TestClient whose Host is 127.0.0.1:8765, so BR-009 accepts its state-changing requests."""
    return test_client(
        config,
        base_url=f"http://{GUARD_HOST}",
        raise_server_exceptions=raise_server_exceptions,
    )


def bookmark_call(
    client: Any,
    method: str,
    media_id: object,
    *,
    content_type: str | None = "application/json",
    host: str | None = GUARD_HOST,
    origin: str | None = None,
) -> Any:
    """PUT or DELETE /api/media/{media_id}/bookmark with explicit BR-009 headers.

    A None content_type, host or origin leaves that header out (the client's own Host stays).
    """
    headers: dict[str, str] = {}
    if content_type is not None:
        headers["Content-Type"] = content_type
    if host is not None:
        headers["Host"] = host
    if origin is not None:
        headers["Origin"] = origin
    return client.request(method, f"/api/media/{media_id}/bookmark", headers=headers)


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
