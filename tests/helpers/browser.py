"""Playwright helpers. A missing Chromium is a failure, never a skip (AC-17)."""

import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.web.app import create_app

INSTALL_HINT = "uv run python -m playwright install chromium"


def launch_chromium_or_fail(playwright: Any) -> Any:
    """Launch Chromium or fail the test with the install command."""
    try:
        return playwright.chromium.launch()
    except Exception as exc:
        pytest.fail(
            f"Chromium could not be launched ({exc}). Install it with: {INSTALL_HINT}",
            pytrace=False,
        )


@pytest.fixture
def chromium_page() -> Iterator[Any]:
    """A fresh Chromium page."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.fail(
            f"playwright is not installed. Run `uv sync --extra dev`, then `{INSTALL_HINT}`.",
            pytrace=False,
        )
    with sync_playwright() as playwright:
        browser = launch_chromium_or_fail(playwright)
        try:
            page = browser.new_page()
            yield page
        finally:
            browser.close()


@dataclass
class LiveServer:
    """A running uvicorn server."""

    url: str
    port: int
    server: Any
    thread: threading.Thread

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=15)
        assert not self.thread.is_alive(), "uvicorn thread did not stop"


def free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def live_server() -> Iterator[Callable[[AppConfig], LiveServer]]:
    """Factory that serves create_app(config) on a free localhost port in a thread."""
    import time

    import uvicorn

    started: list[LiveServer] = []

    def start(config: AppConfig) -> LiveServer:
        port = free_port()
        server = uvicorn.Server(
            uvicorn.Config(create_app(config), host="127.0.0.1", port=port, log_level="warning")
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 15
        while not server.started:
            assert thread.is_alive(), "uvicorn thread exited during startup"
            assert time.monotonic() < deadline, "uvicorn did not start in time"
            time.sleep(0.02)
        live = LiveServer(f"http://127.0.0.1:{port}", port, server, thread)
        started.append(live)
        return live

    yield start
    for live in started:
        if live.thread.is_alive():
            live.stop()


def visible_paths(page: Any, selector: str = ".card") -> list[str]:
    """data-path of the cards that are currently displayed."""
    return list(
        page.locator(selector).evaluate_all(
            "els => els.filter(e => getComputedStyle(e).display !== 'none')"
            ".map(e => e.dataset.path)"
        )
    )


def thumbnails_loaded(page: Any) -> bool:
    """True when every visible card image decoded."""
    page.wait_for_function("Array.from(document.images).every(i => i.complete)")
    widths = page.locator(".card img").evaluate_all(
        "els => els.filter(e => getComputedStyle(e.closest('.card')).display !== 'none')"
        ".map(e => e.naturalWidth)"
    )
    return all(width > 0 for width in widths)


def file_url(path: Path) -> str:
    return path.resolve().as_uri()
