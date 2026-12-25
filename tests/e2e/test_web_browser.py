import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig
from tests.helpers.browser import LiveServer, thumbnails_loaded, visible_paths
from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.scan_env import make_config

HOSTILE = "/tmp/<img src=x onerror=alert(1)>.jpg"


def seed_web(base: Path, rows: dict[str, tuple[str, str]]) -> AppConfig:
    """rows: key -> (path, media_type)."""
    config = make_config(base)
    with open_db(config) as db:
        seed_identity(db)
        for key, (path, media_type) in rows.items():
            seed_media(
                db,
                Path(path),
                media_type=media_type,
                thumbnails_dir=config.thumbnails_dir,
                thumbnail_names=[f"{key}.jpg"],
            )
    return config


def port_is_closed(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def test_tc56_hostile_file_name_never_runs_script_in_the_browser(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_web(tmp_path, {"hostile": (HOSTILE, "image")})
    server = live_server(config)
    page = chromium_page
    problems: list[str] = []
    page.on(
        "dialog", lambda dialog: (problems.append(f"dialog: {dialog.message}"), dialog.dismiss())
    )
    page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))

    page.goto(server.url)
    page.wait_for_selector(".card")
    page.fill("#q", HOSTILE)

    assert problems == []
    assert page.locator(".card").count() == 1
    assert "<img src=x onerror=alert(1)>" in page.locator(".card").inner_text()
    assert visible_paths(page) == [HOSTILE.lower()]
    page.fill("#q", "zzz-nothing")
    assert visible_paths(page) == []
    assert problems == []


def test_tc73_live_web_ui_renders_searches_and_filters(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_web(
        tmp_path,
        {
            "one": ("/seeded/Alpha.jpg", "image"),
            "two": ("/seeded/Beta.jpg", "image"),
            "three": ("/seeded/Gamma.avi", "video"),
        },
    )
    server = live_server(config)
    page = chromium_page

    page.goto(server.url)
    page.wait_for_selector(".card")

    assert len(visible_paths(page)) == 3
    assert thumbnails_loaded(page)
    page.fill("#q", "beta")
    assert visible_paths(page) == ["/seeded/beta.jpg"]
    page.fill("#q", "")
    page.select_option("#t", "video")
    assert visible_paths(page) == ["/seeded/gamma.avi"]
    page.select_option("#t", "")
    assert len(visible_paths(page)) == 3


def test_tc74_the_live_server_cycles_cleanly(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    page = chromium_page
    seen_rows: list[list[str]] = []
    ports: list[int] = []
    for index, name in enumerate(("first", "second")):
        config = seed_web(tmp_path / name, {f"row{index}": (f"/seeded/{name}.jpg", "image")})
        server = live_server(config)
        ports.append(server.port)
        page.goto(server.url)
        page.wait_for_selector(".card")
        page.fill("#q", name)
        seen_rows.append(visible_paths(page))

        server.stop()

        assert not server.thread.is_alive()
        assert port_is_closed(server.port)

    assert seen_rows == [["/seeded/first.jpg"], ["/seeded/second.jpg"]]
    assert all(port > 0 for port in ports)
