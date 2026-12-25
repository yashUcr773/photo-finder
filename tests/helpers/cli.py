"""CLI helpers: restore global state around CliRunner calls."""

import logging
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from click.testing import Result
from typer.testing import CliRunner

from photos_finder.cli.app import app
from photos_finder.config.settings import AppConfig


@contextmanager
def cli_state_guard() -> Iterator[None]:
    """Save and restore root logging handlers, level and the working directory."""
    root = logging.getLogger()
    handlers = list(root.handlers)
    level = root.level
    cwd = os.getcwd()
    try:
        yield
    finally:
        for handler in list(root.handlers):
            if handler not in handlers:
                handler.close()
        root.handlers[:] = handlers
        root.setLevel(level)
        os.chdir(cwd)


def write_config_file(config: AppConfig, path: Path) -> Path:
    """Dump an AppConfig as YAML so the CLI can load it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False))
    return path


@dataclass
class CliEnv:
    """CliRunner bound to the photos-finder app."""

    runner: CliRunner = field(default_factory=CliRunner)

    def invoke(self, args: Sequence[str], input: str | None = None) -> Result:
        with cli_state_guard():
            return self.runner.invoke(app, list(args), input=input)

    def run(self, command: str, config_path: Path, *extra: str) -> Result:
        return self.invoke([command, "--config", str(config_path), *extra])
