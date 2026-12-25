import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.helpers.browser import INSTALL_HINT, launch_chromium_or_fail

REPO_ROOT = Path(__file__).resolve().parents[1]


class MissingBrowserPlaywright:
    class chromium:  # noqa: N801 - mimics the playwright API shape
        @staticmethod
        def launch(*args: Any, **kwargs: Any) -> Any:
            raise Exception(  # noqa: TRY002
                "BrowserType.launch: Executable doesn't exist at /nowhere/chrome\n"
                "Looks like Playwright was just installed or updated."
            )


def test_tc75_missing_chromium_fails_with_the_install_hint() -> None:
    with pytest.raises(pytest.fail.Exception) as caught:
        launch_chromium_or_fail(MissingBrowserPlaywright)

    assert INSTALL_HINT in str(caught.value)
    assert not isinstance(caught.value, pytest.skip.Exception)


def test_tc76_an_inner_run_without_chromium_fails_instead_of_skipping(tmp_path: Path) -> None:
    inner = tmp_path / "test_inner_browser.py"
    inner.write_text(
        f"import sys\nsys.path.insert(0, {str(REPO_ROOT)!r})\n"
        "from tests.helpers.browser import chromium_page  # noqa: F401\n\n\n"
        "def test_needs_chromium(chromium_page):\n    assert chromium_page is not None\n"
    )
    empty = tmp_path / "no-browsers"
    empty.mkdir()
    env = {k: v for k, v in os.environ.items() if k != "PF_REAL_MODEL"}
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(empty)

    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            f"--rootdir={tmp_path}",
            str(inner),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode != 0, output
    assert INSTALL_HINT in output
    assert re.search(r"\b(failed|error)\b", output)
    assert not re.search(r"\d+ skipped", output)
