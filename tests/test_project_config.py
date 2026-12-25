import tomllib
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def workflow_steps() -> list[str]:
    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text())
    return [str(step["run"]) for step in workflow["jobs"]["test"]["steps"] if "run" in step]


def pyproject() -> dict[str, Any]:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())


def test_tc90a_ci_runs_on_macos_14() -> None:
    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text())

    assert workflow["jobs"]["test"]["runs-on"] == "macos-14"


def test_tc90b_ci_steps_run_in_the_required_order() -> None:
    steps = workflow_steps()
    wanted = [
        "uv sync --extra dev",
        "ruff check .",
        "mypy photos_finder",
        "python -m playwright install chromium",
        "pytest",
    ]

    positions = []
    for fragment in wanted:
        matching = [i for i, step in enumerate(steps) if fragment in step]
        assert matching, f"CI has no step containing {fragment!r}: {steps}"
        positions.append(matching[0])
    assert positions == sorted(positions)
    assert "--cov=photos_finder" in steps[positions[-1]]
    assert "--cov-fail-under=75" in steps[positions[-1]]


def test_tc91a_dev_extra_declares_httpx_and_pytest_playwright() -> None:
    dev = pyproject()["project"]["optional-dependencies"]["dev"]
    names = {entry.split(">")[0].split("=")[0].split("<")[0].strip() for entry in dev}

    assert {"httpx", "pytest-playwright"} <= names


def test_tc91b_pytest_markers_are_registered() -> None:
    markers = pyproject()["tool"]["pytest"]["ini_options"]["markers"]
    registered = {entry.split(":")[0].strip() for entry in markers}

    assert {"realmodel", "browser", "e2e"} <= registered


def test_tc91c_the_lock_file_pins_both_packages() -> None:
    lock = (REPO_ROOT / "uv.lock").read_text()

    assert 'name = "httpx"' in lock
    assert 'name = "pytest-playwright"' in lock
