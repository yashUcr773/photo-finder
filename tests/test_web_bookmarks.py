"""Bookmarks and the write guard of the web viewer (CR-002, BR-007, BR-009)."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database
from tests.helpers.db_seed import bookmark_paths, media_id_of, open_db, seed_media
from tests.helpers.scan_env import ScanEnv
from tests.helpers.viewer import fetch, seed_library
from tests.helpers.web import GUARD_HOST, bookmark_call, guarded_client, test_client

PHOTO = "/seeded/photo.jpg"


def one_photo(tmp_path: Path, path: str = PHOTO) -> tuple[AppConfig, int]:
    config = seed_library(tmp_path, path)
    return config, media_id_of(config, path)


def ok(status: int) -> bool:
    return 200 <= status < 300


def test_cr2_tc52_the_api_stores_and_removes_a_bookmark_and_the_page_follows(
    tmp_path: Path,
) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)

    put = bookmark_call(client, "PUT", media_id)
    after_put = (bookmark_paths(config), fetch(client))
    delete = bookmark_call(client, "DELETE", media_id)
    after_delete = (bookmark_paths(config), fetch(client))

    assert ok(put.status_code), put.status_code
    assert after_put[0] == [PHOTO]
    assert after_put[1].cards[0].bookmarked is True
    assert after_put[1].bookmark_count == 1
    assert ok(delete.status_code), delete.status_code
    assert after_delete[0] == []
    assert after_delete[1].cards[0].bookmarked is False
    assert after_delete[1].bookmark_count == 0


@pytest.mark.parametrize("full_scan", [False, True])
def test_cr2_tc55_a_bookmark_survives_a_rescan(scanned_env: ScanEnv, full_scan: bool) -> None:
    config = scanned_env.config
    path = str(scanned_env.path("a.jpg"))
    with open_db(config) as db:
        db.set_bookmark(path, True)

    scanned_env.scan(full_scan=full_scan)

    page = fetch(test_client(config))
    assert page.card(path).bookmarked is True
    assert bookmark_paths(config) == [path]


def test_cr2_tc56_a_bookmark_comes_back_when_the_file_does(scanned_env: ScanEnv) -> None:
    config = scanned_env.config
    original = scanned_env.path("a.jpg")
    path = str(original)
    with open_db(config) as db:
        db.set_bookmark(path, True)
    client = test_client(config)
    assert fetch(client).bookmark_count == 1

    original.unlink()
    scanned_env.scan()
    while_missing = fetch(client)

    assert path.lower() not in while_missing.paths
    assert while_missing.bookmark_count == 0
    assert bookmark_paths(config) == [path]

    scanned_env.add_image("a.jpg")
    scanned_env.scan()
    back = fetch(client)

    assert back.card(path).bookmarked is True
    assert back.bookmark_count == 1


def test_cr2_tc57_bookmarks_of_unlisted_files_stay_stored_but_hidden(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        "/seeded/a.jpg",
        ("/seeded/b.jpg", {"status": "failed"}),
        ("/seeded/c.jpg", {"status": "skipped"}),
    )
    with open_db(config) as db:
        for name in "abc":
            db.set_bookmark(f"/seeded/{name}.jpg", True)
    client = test_client(config)

    everything, starred = fetch(client), fetch(client, "bookmarked=1")

    assert everything.paths == ["/seeded/a.jpg"]
    assert starred.paths == ["/seeded/a.jpg"]
    assert everything.bookmark_count == 1
    assert len(bookmark_paths(config)) == 3

    with open_db(config) as db:
        seed_media(db, Path("/seeded/b.jpg"), status="processed")
    back = fetch(client)

    assert sorted(back.paths) == ["/seeded/a.jpg", "/seeded/b.jpg"]
    assert back.card("/seeded/b.jpg").bookmarked is True
    assert back.bookmark_count == 2


def test_cr2_tc58_repeating_a_request_gives_the_same_state_and_status(tmp_path: Path) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)
    steps = ["DELETE", "PUT", "PUT", "PUT", "DELETE", "DELETE", "PUT"]
    expected_rows = [0, 1, 1, 1, 0, 0, 1]
    statuses: dict[str, set[int]] = {"PUT": set(), "DELETE": set()}

    for method, rows in zip(steps, expected_rows, strict=True):
        response = bookmark_call(client, method, media_id)
        statuses[method].add(response.status_code)
        assert ok(response.status_code), (method, response.status_code)
        assert len(bookmark_paths(config)) == rows

    assert len(statuses["PUT"]) == 1
    assert len(statuses["DELETE"]) == 1
    assert bookmark_paths(config) == [PHOTO]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_cr2_tc59_unknown_or_malformed_ids_are_refused_without_a_server_error(
    tmp_path: Path, method: str
) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)
    control = bookmark_call(client, "PUT", media_id)
    assert ok(control.status_code), control.status_code

    for bad in ("999999", "0", "-1", "abc", "1.5", "1e3", "%201", str(2**63), str(10**30), ""):
        response = bookmark_call(client, method, bad)
        assert response.status_code in (404, 422), (bad, response.status_code)
    assert bookmark_paths(config) == [PHOTO]


def test_cr2_tc60_files_outside_the_result_set_cannot_be_bookmarked(tmp_path: Path) -> None:
    config = seed_library(
        tmp_path,
        "/seeded/listed.jpg",
        ("/seeded/failed.jpg", {"status": "failed"}),
        ("/seeded/skipped.jpg", {"status": "skipped"}),
        ("/seeded/pending.jpg", {"status": "pending"}),
        ("/seeded/nomatch.jpg", {"faces": 0}),
    )
    internal = [
        config.output_dir / "internal.jpg",
        config.reference_path / "reference.jpg",
        config.reference_store_path / "stored.jpg",
    ]
    with open_db(config) as db:
        for path in internal:
            seed_media(db, path)
        db.set_bookmark("/seeded/failed.jpg", True)
    client = guarded_client(config)
    control = bookmark_call(client, "PUT", media_id_of(config, "/seeded/listed.jpg"))
    assert ok(control.status_code), control.status_code
    before = bookmark_paths(config)
    blocked = [
        "/seeded/failed.jpg",
        "/seeded/skipped.jpg",
        "/seeded/pending.jpg",
        "/seeded/nomatch.jpg",
        *[str(p) for p in internal],
    ]

    for path in blocked:
        for method in ("PUT", "DELETE"):
            response = bookmark_call(client, method, media_id_of(config, path))
            assert response.status_code in (404, 422), (path, method, response.status_code)

    assert bookmark_paths(config) == before
    assert "/seeded/failed.jpg" in before


def test_cr2_tc61_the_stored_path_keeps_its_case_and_unicode(tmp_path: Path) -> None:
    upper, odd = "/a/Photo.jpg", '/a/\u00fcn\u00ef "q" 50%.jpg'
    config = seed_library(tmp_path, upper, "/a/photo.jpg", odd)
    client = guarded_client(config)

    for path in (upper, odd):
        response = bookmark_call(client, "PUT", media_id_of(config, path))
        assert ok(response.status_code), response.status_code
    page = fetch(client)

    assert bookmark_paths(config) == sorted([upper, odd])
    starred = {c.media_id for c in page.cards if c.bookmarked}
    assert starred == {str(media_id_of(config, upper)), str(media_id_of(config, odd))}
    assert len(page.cards) == 3
    assert page.bookmark_count == 2


def test_cr2_tc62_a_failing_write_is_a_server_error_and_leaves_no_row(tmp_path: Path) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)

    def broken(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Database, "set_bookmark", broken)
        failed = bookmark_call(client, "PUT", media_id)
        rows_after_failure = bookmark_paths(config)
    repeated = bookmark_call(client, "PUT", media_id)

    assert failed.status_code >= 500
    assert rows_after_failure == []
    assert ok(repeated.status_code), repeated.status_code
    assert bookmark_paths(config) == [PHOTO]


def test_cr2_tc63_parallel_requests_never_fail_or_double_a_row(tmp_path: Path) -> None:
    config = seed_library(tmp_path, "/seeded/a.jpg", "/seeded/b.jpg")
    first, second = media_id_of(config, "/seeded/a.jpg"), media_id_of(config, "/seeded/b.jpg")
    local = threading.local()

    def client() -> Any:
        if not hasattr(local, "client"):
            local.client = guarded_client(config)
        return local.client

    def call(method: str, media_id: int) -> int:
        return int(bookmark_call(client(), method, media_id).status_code)

    with ThreadPoolExecutor(max_workers=16) as pool:
        wave_one = list(pool.map(lambda _: call("PUT", first), range(16)))
        wave_two = list(
            pool.map(lambda n: call("PUT" if n % 2 == 0 else "DELETE", second), range(16))
        )

    assert all(ok(status) for status in wave_one), wave_one
    assert all(ok(status) for status in wave_two), wave_two
    rows = bookmark_paths(config)
    assert rows.count("/seeded/a.jpg") == 1
    assert rows.count("/seeded/b.jpg") <= 1
    assert ok(call("DELETE", second))
    assert "/seeded/b.jpg" not in bookmark_paths(config)
    assert ok(call("PUT", second))
    assert bookmark_paths(config) == ["/seeded/a.jpg", "/seeded/b.jpg"]


# ---------------------------------------------------------------- the write guard (BR-009)


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765"])
@pytest.mark.parametrize("with_origin", [False, True])
def test_cr2_tc65_a_local_json_request_is_accepted(
    tmp_path: Path, host: str, with_origin: bool
) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)
    origin = f"http://{host}" if with_origin else None

    page = client.get("/", params={"q": "x", "bookmarked": "1", "bookmark": "1", "add": "1"})
    assert page.status_code == 200
    assert bookmark_paths(config) == []
    response = bookmark_call(client, "PUT", media_id, host=host, origin=origin)

    assert ok(response.status_code), response.status_code
    assert bookmark_paths(config) == [PHOTO]


BAD_TYPES = [
    "text/plain",
    "application/x-www-form-urlencoded",
    "multipart/form-data",
    "application/jsonp",
    "text/plain; application/json",
    None,
]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("content_type", BAD_TYPES, ids=lambda v: str(v))
def test_cr2_tc66_a_request_without_a_json_content_type_is_refused(
    tmp_path: Path, method: str, content_type: str | None
) -> None:
    config = seed_library(tmp_path, PHOTO, "/seeded/other.jpg")
    other = media_id_of(config, "/seeded/other.jpg")
    media_id = media_id_of(config, PHOTO)
    client = guarded_client(config)
    assert ok(bookmark_call(client, "PUT", other).status_code)
    before = bookmark_paths(config)

    response = bookmark_call(client, method, media_id, content_type=content_type)

    assert response.status_code == 403
    assert bookmark_paths(config) == before


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example",
        "http://127.0.0.1:9999",
        "http://localhost.evil.example",
        "http://127.0.0.1:8765.evil.example",
        "null",
        "https://127.0.0.1:8765",
        "",
    ],
)
def test_cr2_tc67_a_foreign_origin_is_refused(tmp_path: Path, method: str, origin: str) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)
    if method == "DELETE":
        assert ok(bookmark_call(client, "PUT", media_id).status_code)
    before = bookmark_paths(config)

    response = bookmark_call(client, method, media_id, origin=origin)

    assert response.status_code == 403
    assert bookmark_paths(config) == before


def test_cr2_tc67_matching_or_missing_origin_is_accepted(tmp_path: Path) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)

    same = bookmark_call(client, "PUT", media_id, origin=f"http://{GUARD_HOST}")
    none = bookmark_call(client, "DELETE", media_id)

    assert ok(same.status_code) and ok(none.status_code)


EVIL_HOSTS = [
    "evil.example",
    "evil.example:8765",
    "127.0.0.1.evil.example:8765",
    "localhost.evil.example:8765",
    "0.0.0.0:8765",
    "localhost:abc",
    "localhost:",
    "testserver",
]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("host", EVIL_HOSTS)
def test_cr2_tc68_a_foreign_host_header_is_refused(tmp_path: Path, method: str, host: str) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)
    if method == "DELETE":
        assert ok(bookmark_call(client, "PUT", media_id).status_code)
    before = bookmark_paths(config)

    response = bookmark_call(client, method, media_id, host=host, origin=f"http://{host}")

    assert response.status_code == 403
    assert bookmark_paths(config) == before


def test_cr2_tc68_the_localhost_name_is_accepted_as_a_control(tmp_path: Path) -> None:
    config, media_id = one_photo(tmp_path)

    response = bookmark_call(
        guarded_client(config),
        "PUT",
        media_id,
        host="localhost:8765",
        origin="http://localhost:8765",
    )

    assert ok(response.status_code), response.status_code
    assert bookmark_paths(config) == [PHOTO]


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "HEAD", "OPTIONS"])
def test_cr2_tc69_no_other_method_on_the_bookmark_route_changes_anything(
    tmp_path: Path, method: str
) -> None:
    config = seed_library(tmp_path, PHOTO, "/seeded/control.jpg")
    media_id = media_id_of(config, PHOTO)
    client = guarded_client(config)
    assert ok(bookmark_call(client, "PUT", media_id_of(config, "/seeded/control.jpg")).status_code)

    response = bookmark_call(client, method, media_id)
    page = client.get("/", params={"q": "x", "bookmarked": "1", "page": "2", "bookmark": "1"})

    assert response.status_code in (403, 404, 405)
    assert page.status_code == 200
    assert bookmark_paths(config) == ["/seeded/control.jpg"]


@pytest.mark.parametrize("case_id", ["TC-70"])
def test_cr2_tc70_the_server_never_allows_cross_origin_writes(case_id: str, tmp_path: Path) -> None:
    config, media_id = one_photo(tmp_path)
    client = guarded_client(config)

    response = client.options(
        f"/api/media/{media_id}/bookmark",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    allowed = [h for h in response.headers if h.lower().startswith("access-control-allow")]
    assert allowed == []
