import html as html_lib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

import pytest

from photos_finder.config.settings import AppConfig
from tests.helpers.db_seed import matched_paths, open_db, seed_identity, seed_media
from tests.helpers.html_tools import parse_page
from tests.helpers.scan_env import ScanEnv, make_config
from tests.helpers.viewer import fetch
from tests.helpers.web import test_client, web_page

SCRIPT_PATH = "/tmp/<script>alert(1)</script>\"'&.jpg"


def seeded_config(tmp_path: Path, *paths: str, **kwargs: object) -> AppConfig:
    config = make_config(tmp_path)
    with open_db(config) as db:
        seed_identity(db)
        for path in paths:
            seed_media(db, Path(path), **kwargs)  # type: ignore[arg-type]
    return config


def test_tc44a_hostile_file_name_is_escaped_in_text_and_attributes(tmp_path: Path) -> None:
    config = seeded_config(tmp_path, SCRIPT_PATH)

    body = web_page(config)
    page = parse_page(body)

    assert "<script>alert(1)" not in body
    for escaped in ("&lt;script&gt;", "&amp;", "&quot;", "&#x27;"):
        assert escaped in body
    assert len(page.cards()) == 1
    assert len(page.by_tag("script")) == 1
    assert page.by_tag("img") == []
    assert "onerror" not in page.attribute_names()
    assert html_lib.unescape(page.card_paths()[0]).lower() == SCRIPT_PATH.lower()


def test_tc44b_hostile_real_file_name_with_thumbnail_is_escaped(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    name = "<b>\"'&.jpg"
    real = tmp_path / "photos" / name
    real.parent.mkdir(parents=True)
    real.write_bytes(b"x" * 400)
    with open_db(config) as db:
        seed_identity(db)
        seed_media(db, real, thumbnails_dir=config.thumbnails_dir, thumbnail_names=["safe.jpg"])

    body = web_page(config)
    page = parse_page(body)

    assert "&lt;b&gt;" in body
    assert page.text_in("a") == [name]
    assert len(page.cards()) == 1
    assert len(page.by_tag("img")) == 1
    assert page.by_tag("img")[0]["src"] == "/thumbnails/safe.jpg"
    assert page.card_paths()[0] == str(real).lower()


def test_tc45a_hostile_media_type_cannot_inject_markup(tmp_path: Path) -> None:
    media_type = '"><img src=x onerror=alert(1)>'
    config = seeded_config(tmp_path, "/seeded/a.jpg", media_type=media_type)

    page = parse_page(web_page(config))

    assert "onerror" not in page.attribute_names()
    assert page.by_tag("img") == []
    assert [a.get("data-type") for a in page.cards()] == [media_type]


def test_tc45b_hostile_thumbnail_name_cannot_inject_attributes(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    name = 'a"onerror="alert(1).jpg'
    with open_db(config) as db:
        seed_identity(db)
        seed_media(
            db,
            Path("/seeded/a.jpg"),
            thumbnails_dir=config.thumbnails_dir,
            thumbnail_names=[name],
            thumbnail_files=False,
        )

    page = parse_page(web_page(config))

    assert "onerror" not in page.attribute_names()
    images = page.by_tag("img")
    assert len(images) == 1
    assert str(images[0]["src"]).startswith("/thumbnails/")


def test_tc46_path_with_quotes_and_ampersand_round_trips_in_the_link(tmp_path: Path) -> None:
    path = '/tmp/a&b/"q"/it\'s.jpg'
    config = seeded_config(tmp_path, path)

    body = web_page(config)
    page = parse_page(body)

    hrefs = [a["href"] for a in page.by_tag("a")]
    assert hrefs == [f"file://{path}"]
    assert page.text_in("a") == ["it's.jpg"]
    assert page.text_in("small") == [path]
    assert '/"q"/' not in body


def test_tc47_literal_entity_text_and_unicode_are_shown_as_typed(tmp_path: Path) -> None:
    names = ["&amp;&lt;b&gt;.jpg", "ünï 日本.jpg", 'x" onmouseover="alert(1).jpg']
    paths = [f"/tmp/<b>dir</b>/{name}" for name in names]
    config = seeded_config(tmp_path, *paths)

    body = web_page(config)
    page = parse_page(body)

    assert sorted(page.text_in("a")) == sorted(names)
    assert "&amp;amp;&amp;lt;b&amp;gt;.jpg" in body
    assert sorted(page.card_paths()) == sorted(p.lower() for p in paths)
    assert "onmouseover" not in page.attribute_names()


def test_tc48_one_card_per_file(
    scanned_env: ScanEnv, make_scan_env: Callable[..., ScanEnv]
) -> None:
    # CR-002 (TC-85): rewrites "one card per match". A file with two faces is one card.
    env = make_scan_env(
        base=scanned_env.base / "two", images={"duo.jpg": ["me", "me"], "one.jpg": "me"}
    )
    env.scan()

    with open_db(env.config) as db:
        stored = [row["path"].lower() for row in db.search_matches(limit=1000)]
    page = parse_page(web_page(env.config))

    assert len(stored) == 3
    assert matched_paths(env.config) == {str(env.path("duo.jpg")), str(env.path("one.jpg"))}
    assert len(page.cards()) == 2
    assert sorted(page.card_paths()) == sorted(
        {str(env.path("duo.jpg")).lower(), str(env.path("one.jpg")).lower()}
    )


def test_tc49_thumbnail_route_serves_the_file_bytes(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    with open_db(config) as db:
        seed_identity(db)
        row = seed_media(
            db,
            Path("/seeded/a.jpg"),
            thumbnails_dir=config.thumbnails_dir,
            thumbnail_names=["t.jpg"],
        )

    response = test_client(config).get("/thumbnails/t.jpg")

    assert response.status_code == 200
    assert response.content == row.thumbnails[0].read_bytes()
    assert response.headers["content-type"].startswith("image/")


def test_tc50_thumbnail_route_rejects_traversal_and_serves_unicode_names(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    secret = "TOP-SECRET-CONTENT"
    (tmp_path / "config.yaml").write_text(secret)
    (config.output_dir / "private.txt").parent.mkdir(parents=True, exist_ok=True)
    (config.output_dir / "private.txt").write_text(secret)
    with open_db(config) as db:
        seed_identity(db)
        row = seed_media(
            db,
            Path("/seeded/a.jpg"),
            thumbnails_dir=config.thumbnails_dir,
            thumbnail_names=["ünï 日本 pic.jpg"],
        )
    client = test_client(config)

    assert client.get("/thumbnails/missing.jpg").status_code == 404
    for attempt in (
        "/thumbnails/../config.yaml",
        "/thumbnails/%2e%2e%2fprivate.txt",
        "/thumbnails/..%2fprivate.txt",
    ):
        response = client.get(attempt)
        assert response.status_code != 200, attempt
        assert secret not in response.text
    unicode = client.get("/thumbnails/" + quote("ünï 日本 pic.jpg"))
    assert unicode.status_code == 200
    assert unicode.content == row.thumbnails[0].read_bytes()


@pytest.mark.parametrize("state", ["empty", "stale-matches"])
def test_tc51_pages_without_matches_render_zero_cards(tmp_path: Path, state: str) -> None:
    config = make_config(tmp_path)
    if state == "stale-matches":
        with open_db(config) as db:
            seed_identity(db)
            seed_media(db, Path("/seeded/s.jpg"), status="skipped")
            seed_media(db, Path("/seeded/f.jpg"), status="failed")

    assert parse_page(web_page(config)).cards() == []


def test_tc52_a_thousand_matches_are_paged_not_truncated(tmp_path: Path) -> None:
    # CR-002 (TC-86): rewrites "1000 cards on one page". Paging keeps every file reachable.
    config = make_config(tmp_path)
    with open_db(config) as db:
        seed_identity(db)
        for index in range(1000):
            seed_media(db, Path(f"/seeded/{index:04d}.jpg"), similarity=0.5 + index / 10000)
    client = test_client(config)

    default = fetch(client)
    pages = [fetch(client, f"per_page=200&page={number}") for number in range(1, 6)]

    assert len(default.cards) == 50
    assert (default.total, default.pages) == (1000, 20)
    assert [len(page.cards) for page in pages] == [200] * 5
    everything = [path for page in pages for path in page.paths]
    assert everything == [f"/seeded/{index:04d}.jpg" for index in range(999, -1, -1)]
