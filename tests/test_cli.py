from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI

from tests.helpers.cli import CliEnv, write_config_file
from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.media import write_image
from tests.helpers.scan_env import make_config


def test_tc53_web_command_passes_host_and_port_to_uvicorn(
    tmp_path: Path, cli_env: CliEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    config_path = write_config_file(make_config(tmp_path), tmp_path / "config.yaml")

    explicit = cli_env.run("web", config_path, "--host", "127.0.0.1", "--port", "9123")
    default = cli_env.run("web", config_path)

    assert explicit.exit_code == 0, explicit.output
    assert default.exit_code == 0, default.output
    assert len(calls) == 2
    assert all(isinstance(args[0], FastAPI) for args, _kwargs in calls)
    assert [(k["host"], k["port"]) for _a, k in calls] == [("127.0.0.1", 9123), ("127.0.0.1", 8765)]


class CleanEnv:
    def __init__(self, tmp_path: Path) -> None:
        self.config = make_config(tmp_path)
        self.config_path = write_config_file(self.config, tmp_path / "config.yaml")
        self.sentinel = tmp_path / "sibling" / "sentinel.txt"
        self.sentinel.parent.mkdir()
        self.sentinel.write_text("keep me")
        self.media = write_image(self.config.scan_paths[0] / "keep.jpg", "me")
        with open_db(self.config) as db:
            seed_identity(db)
            seed_media(db, self.media, thumbnails_dir=self.config.thumbnails_dir)
        self.config.reports_dir.mkdir(parents=True, exist_ok=True)
        (self.config.reports_dir / "results.md").write_text("report")
        assert self.config.output_dir.resolve().is_relative_to(tmp_path.resolve())

    def untouched_outside(self) -> bool:
        return self.sentinel.read_text() == "keep me" and self.media.exists()


def test_tc57_clean_with_delete_removes_only_the_output_dir(
    tmp_path: Path, cli_env: CliEnv
) -> None:
    env = CleanEnv(tmp_path)

    first = cli_env.run("clean", env.config_path, "--confirm", "DELETE")
    second = cli_env.run("clean", env.config_path, "--confirm", "DELETE")

    assert first.exit_code == 0, first.output
    assert not env.config.output_dir.exists()
    assert env.untouched_outside()
    assert second.exit_code == 0, second.output
    assert second.exception is None
    assert env.untouched_outside()


@pytest.mark.parametrize(
    "confirmation",
    ["", "delete", "DELETE ", " DELETE", "yes", "DELET"],
    ids=["empty", "lower-case", "trailing-space", "leading-space", "yes", "truncated"],
)
def test_tc58a_clean_aborts_for_anything_but_exact_delete(
    tmp_path: Path, cli_env: CliEnv, confirmation: str
) -> None:
    env = CleanEnv(tmp_path)
    before = sorted(p.relative_to(tmp_path) for p in env.config.output_dir.rglob("*"))

    result = cli_env.run("clean", env.config_path, "--confirm", confirmation)

    assert result.exit_code == 1
    assert "Aborted" in result.output
    assert sorted(p.relative_to(tmp_path) for p in env.config.output_dir.rglob("*")) == before
    assert env.untouched_outside()


def test_tc58b_clean_aborts_when_the_prompt_is_answered_no(tmp_path: Path, cli_env: CliEnv) -> None:
    env = CleanEnv(tmp_path)

    result = cli_env.invoke(["clean", "--config", str(env.config_path)], input="no\n")

    assert result.exit_code == 1
    assert "Aborted" in result.output
    assert env.config.output_dir.exists()
    assert env.config.database_path.exists()
    assert env.untouched_outside()
