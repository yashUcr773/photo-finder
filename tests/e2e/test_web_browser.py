import re
import socket
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from photos_finder.config.settings import AppConfig
from tests.helpers.browser import LiveServer, thumbnails_loaded, visible_paths
from tests.helpers.db_seed import bookmark_paths, media_id_of, open_db, seed_identity, seed_media
from tests.helpers.scan_env import make_config
from tests.helpers.viewer import numbered, seed_library

HOSTILE = "/tmp/<img src=x onerror=alert(1)>.jpg"
STAR = ".card button[data-bookmarked]"
LABEL2 = "Same photo \u00b7 2 copies"


def seed_web(base: Path, rows: dict[str, tuple[Any, ...]]) -> AppConfig:
    """rows: key -> (path, media_type) or (path, media_type, seed_media keyword arguments)."""
    config = make_config(base)
    with open_db(config) as db:
        seed_identity(db)
        for key, (path, media_type, *extra) in rows.items():
            seed_media(
                db,
                Path(path),
                media_type=media_type,
                thumbnails_dir=config.thumbnails_dir,
                thumbnail_names=[f"{key}.jpg"],
                **(extra[0] if extra else {}),
            )
    return config


def port_is_closed(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def collect_problems(page: Any) -> list[str]:
    """Fail fast (8 s per wait) and record dialogs and uncaught page errors."""
    page.set_default_timeout(8000)
    problems: list[str] = []
    page.on(
        "dialog", lambda dialog: (problems.append(f"dialog: {dialog.message}"), dialog.dismiss())
    )
    page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))
    return problems


def navigate(page: Any, action: Callable[[], object]) -> None:
    """Run an action that submits a form or follows a link and wait for the new page."""
    with page.expect_navigation():
        action()
    page.wait_for_selector("body")


def shown(page: Any) -> list[str]:
    """data-path of the cards of the current page, once at least one card exists."""
    page.wait_for_selector(".card")
    return visible_paths(page)


def star_states(page: Any) -> list[list[str]]:
    return list(
        page.locator(".card").evaluate_all(
            "els => els.map(e => [e.dataset.path,"
            " e.querySelector('button[data-bookmarked]').dataset.bookmarked])"
        )
    )


def wait_star(page: Any, index: int, value: str) -> None:
    page.wait_for_function(
        "([i, v]) => document.querySelectorAll('.card button[data-bookmarked]')[i]"
        ".dataset.bookmarked === v",
        arg=[index, value],
    )


def wait_count(page: Any, number: int) -> None:
    page.wait_for_function(
        "n => ((document.getElementById('bookmark-count')?.innerText.match(/\\d+/) || [''])[0]"
        " === String(n))",
        arg=number,
    )


def query_of_url(page: Any) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query, keep_blank_values=True)


def test_tc56_hostile_file_name_never_runs_script_in_the_browser(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    # CR-002 (TC-87): the search is now a server-side form, so the test waits for navigation.
    config = seed_web(tmp_path, {"hostile": (HOSTILE, "image")})
    server = live_server(config)
    page = chromium_page
    problems = collect_problems(page)

    page.goto(f"{server.url}/?q={quote(HOSTILE, safe='')}")
    page.wait_for_selector(".card")

    assert problems == []
    assert page.locator(".card").count() == 1
    assert "<img src=x onerror=alert(1)>" in page.locator(".card").inner_text()
    assert page.input_value("#q") == HOSTILE
    page.click(STAR)
    wait_star(page, 0, "true")
    navigate(page, lambda: (page.fill("#q", "zzz-nothing"), page.press("#q", "Enter")))
    page.get_by_text("No results for these filters").wait_for()
    assert page.locator(".card").count() == 0
    assert problems == []


def test_tc73_live_web_ui_renders_searches_and_filters(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    # CR-002 (TC-88): every filter now reloads the page, so each step waits for the navigation.
    config = seed_web(
        tmp_path,
        {
            "one": ("/seeded/Alpha.jpg", "image"),
            "two": ("/seeded/Beta.jpg", "image"),
            "three": ("/seeded/Gamma.avi", "video"),
        },
    )
    with open_db(config) as db:
        db.set_bookmark("/seeded/Beta.jpg", True)
    server = live_server(config)
    page = chromium_page
    collect_problems(page)
    seen: list[list[str]] = []

    page.goto(server.url)
    seen.append(sorted(shown(page)))
    assert thumbnails_loaded(page)
    navigate(page, lambda: (page.fill("#q", "beta"), page.press("#q", "Enter")))
    seen.append(shown(page))
    page.fill("#q", "")
    navigate(page, lambda: page.select_option("#t", "video"))
    seen.append(shown(page))
    page.goto(f"{server.url}/?bookmarked=1")
    seen.append(shown(page))
    page.goto(f"{server.url}/?q=beta&type=image")
    seen.append(shown(page))

    assert seen == [
        ["/seeded/alpha.jpg", "/seeded/beta.jpg", "/seeded/gamma.avi"],
        ["/seeded/beta.jpg"],
        ["/seeded/gamma.avi"],
        ["/seeded/beta.jpg"],
        ["/seeded/beta.jpg"],
    ]
    assert thumbnails_loaded(page)


def test_tc74_the_live_server_cycles_cleanly(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    # CR-002 (TC-89): the name filter is a URL parameter instead of a client-side fill.
    page = chromium_page
    collect_problems(page)
    seen_rows: list[list[str]] = []
    ports: list[int] = []
    for index, name in enumerate(("first", "second")):
        config = seed_web(
            tmp_path / name,
            {
                f"row{index}": (f"/seeded/{name}.jpg", "image"),
                f"decoy{index}": ("/seeded/decoy.jpg", "image"),
            },
        )
        server = live_server(config)
        ports.append(server.port)
        page.goto(f"{server.url}/?q={name}")
        seen_rows.append(shown(page))

        server.stop()

        assert not server.thread.is_alive()
        assert port_is_closed(server.port)

    assert seen_rows == [["/seeded/first.jpg"], ["/seeded/second.jpg"]]
    assert all(port > 0 for port in ports)


def test_cr2_tc90_pagination_and_page_size_work_in_the_browser(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_library(tmp_path, *numbered("/seeded/p", 130))
    server = live_server(config)
    page = chromium_page
    collect_problems(page)

    page.goto(f"{server.url}/?type=image")
    page.wait_for_selector(".card")
    assert page.locator("a[rel=prev]").count() == 0
    assert len(visible_paths(page)) == 50
    navigate(page, lambda: page.click("a[rel=next]"))
    second = query_of_url(page)
    assert second["page"] == ["2"]
    assert len(shown(page)) == 50
    navigate(page, lambda: page.select_option("select[name=per_page]", "10"))
    chosen = query_of_url(page)

    assert chosen["per_page"] == ["10"]
    assert chosen.get("page", ["1"]) == ["1"]
    assert chosen["type"] == ["image"]
    assert len(shown(page)) == 10


def test_cr2_tc91_copies_sit_next_to_each_other_in_the_browser(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_library(
        tmp_path,
        ("/a/copy.jpg", {"sha256": "same", "similarity": 0.9}),
        ("/m/between.jpg", {"sha256": "other", "similarity": 0.8}),
        ("/z/copy.jpg", {"sha256": "same", "similarity": 0.7}),
    )
    server = live_server(config)
    page = chromium_page
    collect_problems(page)

    page.goto(server.url)
    paths = shown(page)
    groups = page.locator(".card").evaluate_all("els => els.map(e => e.dataset.group)")

    assert sorted(paths) == ["/a/copy.jpg", "/m/between.jpg", "/z/copy.jpg"]
    assert abs(paths.index("/a/copy.jpg") - paths.index("/z/copy.jpg")) == 1
    copies = [groups[paths.index(p)] for p in ("/a/copy.jpg", "/z/copy.jpg")]
    assert copies[0] and copies[0] == copies[1]
    assert page.get_by_text(LABEL2).count() == 1
    assert page.get_by_text(LABEL2).is_visible()


def library_92(tmp_path: Path) -> tuple[AppConfig, str]:
    entries: list[Any] = [(p, {}) for p in numbered("/seeded/item_img_", 40)]
    entries += [(p, {"media_type": "video"}) for p in numbered("/seeded/item_vid_", 20, ".mp4")]
    config = seed_library(tmp_path, *entries)
    with open_db(config) as db:
        for name in ("item_img_012.jpg", "item_img_015.jpg", "item_vid_012.mp4"):
            db.set_bookmark(f"/seeded/{name}", True)
    return config, "q=item&type=image&sort=path&per_page=10&page=2"


def test_cr2_tc92_the_url_reproduces_the_page_and_the_form_resets_to_page_one(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config, query = library_92(tmp_path)
    server = live_server(config)
    page = chromium_page
    collect_problems(page)
    url = f"{server.url}/?{query}"

    page.goto(url)
    first_paths = shown(page)
    first_state = star_states(page)
    fresh = page.context.browser.new_page()
    fresh.goto(url)
    fresh_paths = shown(fresh)

    assert fresh_paths == first_paths
    assert star_states(fresh) == first_state
    assert len(first_paths) == 10
    assert first_paths[0] == "/seeded/item_img_010.jpg"
    assert page.input_value("#q") == "item"
    assert page.input_value("select[name=type]") == "image"
    assert page.input_value("select[name=sort]") == "path"
    assert page.input_value("select[name=per_page]") == "10"
    fresh.close()

    navigate(page, lambda: page.select_option("select[name=type]", "video"))
    changed = query_of_url(page)
    assert changed.get("page", ["1"]) == ["1"]
    assert (changed["q"], changed["type"], changed["sort"], changed["per_page"]) == (
        ["item"],
        ["video"],
        ["path"],
        ["10"],
    )
    navigate(page, lambda: page.click("a[rel=next]"))
    video_page_two = page.url
    before = shown(page)
    before_state = star_states(page)
    navigate(page, lambda: page.select_option("select[name=type]", "image"))
    assert page.url != video_page_two
    page.go_back()
    page.wait_for_selector(".card")

    assert page.url == video_page_two
    assert shown(page) == before
    page.reload()
    assert page.url == video_page_two
    assert shown(page) == before
    assert star_states(page) == before_state


def test_cr2_tc93_a_star_toggles_in_place_and_survives_a_reload(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_web(tmp_path, {"a": ("/seeded/a.jpg", "image"), "b": ("/seeded/b.jpg", "image")})
    server = live_server(config)
    page = chromium_page
    problems = collect_problems(page)

    page.goto(server.url)
    page.wait_for_selector(".card")
    page.evaluate("window.__marker = 'same-document'")
    wait_count(page, 0)
    page.locator(STAR).first.click()
    wait_star(page, 0, "true")
    wait_count(page, 1)

    assert page.evaluate("window.__marker") == "same-document"
    assert bookmark_paths(config) == ["/seeded/a.jpg"]
    page.reload()
    page.wait_for_selector(".card")
    assert star_states(page) == [["/seeded/a.jpg", "true"], ["/seeded/b.jpg", "false"]]
    page.goto(f"{server.url}/?bookmarked=1")
    assert shown(page) == ["/seeded/a.jpg"]
    assert star_states(page) == [["/seeded/a.jpg", "true"]]
    page.locator(STAR).first.click()
    wait_star(page, 0, "false")
    wait_count(page, 0)
    page.wait_for_load_state("networkidle")

    assert bookmark_paths(config) == []
    assert problems == []


@pytest.mark.parametrize("failure", [403, 404, 500, "abort"])
def test_cr2_tc94_a_failed_request_puts_the_star_back_and_shows_an_error(
    tmp_path: Path,
    live_server: Callable[[AppConfig], LiveServer],
    chromium_page: Any,
    failure: object,
) -> None:
    config = seed_web(tmp_path, {"a": ("/seeded/a.jpg", "image"), "b": ("/seeded/b.jpg", "image")})
    with open_db(config) as db:
        db.set_bookmark("/seeded/b.jpg", True)
    server = live_server(config)
    page = chromium_page
    collect_problems(page)

    def handler(route: Any) -> None:
        if failure == "abort":
            route.abort()
        else:
            route.fulfill(status=int(str(failure)), body="no", content_type="text/plain")

    page.route("**/api/media/*/bookmark", handler)
    page.goto(server.url)
    page.wait_for_selector(".card")
    page.evaluate("window.__marker = 'same-document'")
    wait_count(page, 1)

    page.locator(STAR).nth(0).click()
    page.wait_for_selector("[role=alert]")
    wait_star(page, 0, "false")
    wait_count(page, 1)

    assert page.evaluate("window.__marker") == "same-document"
    assert bookmark_paths(config) == ["/seeded/b.jpg"]
    page.reload()
    page.wait_for_selector(".card")
    page.locator(STAR).nth(1).click()
    page.wait_for_selector("[role=alert]")
    wait_star(page, 1, "true")
    wait_count(page, 1)

    assert bookmark_paths(config) == ["/seeded/b.jpg"]


def test_cr2_tc95_a_stopped_server_leaves_the_star_off_and_shows_an_error(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_web(tmp_path, {"a": ("/seeded/a.jpg", "image")})
    server = live_server(config)
    page = chromium_page
    problems = collect_problems(page)
    page.goto(server.url)
    page.wait_for_selector(".card")

    server.stop()
    assert port_is_closed(server.port)
    page.locator(STAR).first.click()
    page.wait_for_selector("[role=alert]")

    assert page.locator(STAR).first.get_attribute("data-bookmarked") == "false"
    assert problems == []


@pytest.mark.parametrize("variant", ["double-click", "three-clicks-slow"])
def test_cr2_tc96_rapid_clicks_leave_the_star_and_the_table_in_agreement(
    tmp_path: Path,
    live_server: Callable[[AppConfig], LiveServer],
    chromium_page: Any,
    variant: str,
) -> None:
    config = seed_web(tmp_path, {"a": ("/seeded/a.jpg", "image")})
    server = live_server(config)
    page = chromium_page
    problems = collect_problems(page)
    if variant == "three-clicks-slow":

        def slow(route: Any) -> None:
            time.sleep(0.2)
            route.continue_()

        page.route("**/api/media/*/bookmark", slow)
    page.goto(server.url)
    page.wait_for_selector(".card")
    wait_count(page, 0)

    if variant == "double-click":
        page.locator(STAR).first.dblclick()
        last = "false"
    else:
        for _ in range(3):
            page.locator(STAR).first.click()
        last = "true"
    page.wait_for_load_state("networkidle")
    wait_star(page, 0, last)
    stored = bookmark_paths(config)

    assert stored == (["/seeded/a.jpg"] if last == "true" else [])
    wait_count(page, len(stored))
    assert problems == []


def test_cr2_tc97_two_tabs_toggling_the_same_star_end_in_the_last_state(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config = seed_web(tmp_path, {"a": ("/seeded/a.jpg", "image")})
    server = live_server(config)
    first = chromium_page
    collect_problems(first)
    second = first.context.browser.new_page()
    second.set_default_timeout(8000)
    for tab in (first, second):
        tab.goto(server.url)
        tab.wait_for_selector(".card")

    first.locator(STAR).first.click()
    wait_star(first, 0, "true")
    first.wait_for_load_state("networkidle")
    second.locator(STAR).first.click()
    wait_star(second, 0, "true")
    second.wait_for_load_state("networkidle")
    assert bookmark_paths(config) == ["/seeded/a.jpg"]
    second.locator(STAR).first.click()
    wait_star(second, 0, "false")
    second.wait_for_load_state("networkidle")

    assert bookmark_paths(config) == []
    for tab in (first, second):
        tab.reload()
        tab.wait_for_selector(".card")
        assert star_states(tab) == [["/seeded/a.jpg", "false"]]
        assert tab.locator("[role=alert]").count() == 0
        wait_count(tab, 0)


CROSS_ORIGIN = """async ([url, method, mode, type]) => {
  try {
    const response = await fetch(url, {method, mode, headers: {'Content-Type': type}});
    return {ok: response.ok, status: response.status};
  } catch (error) {
    return {error: String(error)};
  }
}"""


def test_cr2_tc71_a_page_from_another_server_cannot_write_bookmarks(
    tmp_path: Path, live_server: Callable[[AppConfig], LiveServer], chromium_page: Any
) -> None:
    config_a = seed_web(tmp_path / "a", {"a": ("/seeded/a.jpg", "image")})
    config_b = seed_web(tmp_path / "b", {"b": ("/seeded/b.jpg", "image")})
    server_a, server_b = live_server(config_a), live_server(config_b)
    page = chromium_page
    collect_problems(page)
    target = f"{server_a.url}/api/media/{media_id_of(config_a, '/seeded/a.jpg')}/bookmark"

    page.goto(server_b.url)
    page.wait_for_selector(".card")
    attempts = [
        page.evaluate(CROSS_ORIGIN, [target, "PUT", "cors", "application/json"]),
        page.evaluate(CROSS_ORIGIN, [target, "PUT", "no-cors", "text/plain"]),
        page.evaluate(CROSS_ORIGIN, [target, "POST", "no-cors", "text/plain"]),
    ]

    assert all(not attempt.get("ok") for attempt in attempts), attempts
    assert bookmark_paths(config_a) == []
    page.goto(server_a.url)
    page.wait_for_selector(".card")
    own = page.evaluate(
        CROSS_ORIGIN, [re.sub(r"^https?://[^/]+", "", target), "PUT", "cors", "application/json"]
    )

    assert own == {"ok": True, "status": own["status"]} and 200 <= own["status"] < 300
    assert bookmark_paths(config_a) == ["/seeded/a.jpg"]
