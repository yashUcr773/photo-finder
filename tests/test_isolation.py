import logging
import os
import re
import subprocess
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from photos_finder.cli.app import app
from tests.helpers.cli import CliEnv, cli_state_guard, write_config_file
from tests.helpers.scan_env import make_config

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULT_LINE = re.compile(r"^(\S+::\S+) (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)", re.MULTILINE)


def test_tc82_cli_state_guard_restores_logging_and_cwd(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    ok_config = write_config_file(config, tmp_path / "ok.yaml")
    missing_config = write_config_file(
        config.model_copy(update={"reference_path": tmp_path / "nowhere"}),
        tmp_path / "missing.yaml",
    )
    root = logging.getLogger()
    handlers = list(root.handlers)
    level = root.level
    cwd = os.getcwd()
    cli = CliEnv()

    with cli_state_guard():
        stats = cli.runner.invoke(app, ["stats", "--config", str(ok_config)])
        verify = cli.runner.invoke(app, ["verify", "--config", str(missing_config)])
        leaked_inside = any(isinstance(h, TimedRotatingFileHandler) for h in root.handlers)

    assert stats.exit_code == 0, stats.output
    assert verify.exit_code == 1, verify.output
    assert leaked_inside
    assert root.handlers == handlers
    assert not any(isinstance(h, TimedRotatingFileHandler) for h in root.handlers)
    assert root.level == level
    assert os.getcwd() == cwd


def inner_run(*files: str) -> dict[str, str]:
    completed = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "-p", "no:cacheprovider", "-v", *files],
        cwd=REPO_ROOT,
        env={k: v for k, v in os.environ.items() if k != "PF_REAL_MODEL"},
        capture_output=True,
        text=True,
        timeout=900,
    )
    results = dict(RESULT_LINE.findall(completed.stdout))
    assert results, completed.stdout + completed.stderr
    return results


def test_tc83_results_do_not_depend_on_order_or_repetition() -> None:
    seam = "tests/test_scan_engine_seam.py"
    cli = "tests/test_cli.py"

    forward = inner_run(seam, cli)
    backward = inner_run(cli, seam)
    again = inner_run(seam, cli)

    assert backward == forward
    assert again == forward
