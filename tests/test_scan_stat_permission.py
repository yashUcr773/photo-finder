import os
from pathlib import Path
from typing import Any

import pytest

from photos_finder.scanner import scan
from tests.helpers.db_seed import media_status, query
from tests.helpers.scan_env import ScanEnv


def test_permission_error_on_stat_is_recorded_as_failed_and_scan_continues(
    scanned_env: ScanEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = scanned_env.path("a.jpg")
    real_stat = scan.stat_path
    real_os_stat = os.stat

    def denied_stat(path: Path, **kwargs: bool) -> object:
        if Path(path) == target:
            raise PermissionError(13, "Permission denied")
        return real_stat(path, **kwargs)

    def denied_os_stat(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        # The end-of-scan prune checks existence through os.stat.
        if os.fspath(path) == str(target):
            raise PermissionError(13, "Permission denied")
        return real_os_stat(path, *args, **kwargs)

    monkeypatch.setattr("photos_finder.scanner.scan.stat_path", denied_stat)
    monkeypatch.setattr(os, "stat", denied_os_stat)

    counters = scanned_env.scan()

    assert media_status(scanned_env.config, target) == "failed"
    errors = query(scanned_env.config, "SELECT stage FROM errors WHERE path = ?", (str(target),))
    assert [e["stage"] for e in errors] == ["stat"]
    assert counters["failed"] == 1
    assert counters["seen"] == 2
    assert counters["pruned"] == 0
