"""Bookmark ids must be plain ASCII integers (CR-002 AC-23)."""

from pathlib import Path

import pytest

from tests.helpers.db_seed import bookmark_paths, media_id_of
from tests.helpers.viewer import seed_library
from tests.helpers.web import bookmark_call, guarded_client

NON_ASCII_OR_TRAILING = ["1%0A", "%D9%A1", "%EF%BC%91"]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
@pytest.mark.parametrize("media_id", NON_ASCII_OR_TRAILING)
def test_non_ascii_or_newline_terminated_ids_are_rejected(
    tmp_path: Path, method: str, media_id: str
) -> None:
    config = seed_library(tmp_path, "/seeded/photo.jpg")
    assert media_id_of(config, "/seeded/photo.jpg") == 1
    client = guarded_client(config)

    response = bookmark_call(client, method, media_id)

    assert response.status_code in (404, 422)
    assert bookmark_paths(config) == []
