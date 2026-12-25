"""Filesystem helpers for safe macOS traversal."""

from __future__ import annotations

import hashlib
import os
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from photos_finder.scanner.classifier import is_false_positive_ts_video


@dataclass(frozen=True)
class FileIdentity:
    """Stable-ish identity for incremental scans."""

    path: Path
    inode: int
    device: int
    size: int
    modified_time: float


def stat_path(path: Path, *, follow_symlinks: bool = True) -> FileIdentity:
    """Return file identity metadata."""
    st = path.stat() if follow_symlinks else path.lstat()
    return FileIdentity(
        path=path,
        inode=st.st_ino,
        device=st.st_dev,
        size=st.st_size,
        modified_time=st.st_mtime,
    )


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash a file using streaming reads."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_network_mount(path: Path) -> bool:
    """Best-effort macOS network mount detection."""
    try:
        resolved = path.resolve()
        result = subprocess.run(
            ["df", "-T", str(resolved)],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        output = result.stdout.lower()
        return any(token in output for token in ["smbfs", "nfs", "afpfs", "webdav"])
    except Exception:
        return False


def iter_media_files(
    roots: list[Path],
    extensions: set[str],
    ignore_paths: list[Path],
    *,
    follow_symlinks: bool,
    skip_network_mounts: bool,
) -> Iterator[Path]:
    """Yield media files without loading the full tree into memory.

    Directory cycles are prevented by tracking visited `(device, inode)` pairs.
    """
    ignored = [p.resolve() for p in ignore_paths if p.exists()]
    visited_dirs: set[tuple[int, int]] = set()
    stack = [root for root in roots]

    while stack:
        current = stack.pop()
        try:
            resolved = current.resolve()
            if any(resolved == ignore or ignore in resolved.parents for ignore in ignored):
                continue
            if skip_network_mounts and is_network_mount(resolved):
                continue
            st = current.stat() if follow_symlinks else current.lstat()
        except OSError:
            yield current
            continue

        if os.path.isdir(current):
            key = (st.st_dev, st.st_ino)
            if key in visited_dirs:
                continue
            visited_dirs.add(key)
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        stack.append(Path(entry.path))
            except OSError:
                yield current
            continue

        if current.suffix.lower() in extensions and not is_false_positive_ts_video(current):
            yield current


def human_size(num_bytes: int) -> str:
    """Format a byte count."""
    value = float(num_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} PB"
