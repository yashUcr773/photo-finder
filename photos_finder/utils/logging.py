"""Logging setup."""

from __future__ import annotations

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path


def setup_logging(log_dir: Path, verbose: bool = False) -> None:
    """Configure console and rotating file logging."""
    log_dir.mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)

    formatter = logging.Formatter(
        "%(asctime)s %(processName)s %(levelname)s %(name)s: %(message)s"
    )

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(level)
    root.addHandler(console)

    app_log = TimedRotatingFileHandler(log_dir / "app.log", when="midnight", backupCount=14)
    app_log.setFormatter(formatter)
    app_log.setLevel(level)
    root.addHandler(app_log)

    error_log = TimedRotatingFileHandler(log_dir / "errors.log", when="midnight", backupCount=30)
    error_log.setFormatter(formatter)
    error_log.setLevel(logging.ERROR)
    root.addHandler(error_log)
