"""Typer command line interface."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer
import uvicorn
from rich import print

from photos_finder.config.settings import AppConfig, load_config, write_default_config
from photos_finder.database.db import Database
from photos_finder.reports.generator import generate_html, generate_markdown
from photos_finder.scanner.classifier import is_expected_noise_error
from photos_finder.scanner.scan import prepare_identity, run_scan
from photos_finder.utils.files import sha256_file
from photos_finder.utils.logging import setup_logging
from photos_finder.web.app import create_app

app = typer.Typer(help="Offline macOS face search for local photos and videos.")


def cfg(config: Path | None, verbose: bool = False) -> AppConfig:
    """Load config and configure logging."""
    loaded = load_config(config)
    loaded.ensure_output_dirs()
    setup_logging(loaded.logs_dir, verbose)
    return loaded


@app.command()
def init_config(path: Path = typer.Argument(Path("config.yaml"))) -> None:
    """Write a default config file."""
    write_default_config(path)
    print(f"Wrote {path}")


@app.command()
def scan(
    config: Path = typer.Option(..., "--config", "-c"),
    full_scan: bool = typer.Option(False, "--full-scan"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run a scan."""
    loaded = cfg(config, verbose)
    try:
        counters = run_scan(loaded, full_scan=full_scan)
    except ValueError as exc:
        print(f"[red]Scan setup failed:[/red] {exc}")
        raise typer.Exit(1) from exc
    print(counters)


@app.command()
def resume(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Resume by running an incremental scan."""
    loaded = cfg(config)
    try:
        print(run_scan(loaded, full_scan=False))
    except ValueError as exc:
        print(f"[red]Resume setup failed:[/red] {exc}")
        raise typer.Exit(1) from exc


@app.command()
def report(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Generate Markdown and HTML reports."""
    loaded = cfg(config)
    md = generate_markdown(loaded)
    html = generate_html(loaded)
    print(f"Generated {md}")
    print(f"Generated {html}")


@app.command()
def reindex(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Rebuild identity embedding from reference photos."""
    loaded = cfg(config)
    with Database(loaded.database_path) as db:
        try:
            identity_id = prepare_identity(loaded, db)
        except ValueError as exc:
            print(f"[red]Reference validation failed:[/red] {exc}")
            raise typer.Exit(1) from exc
    print(f"Reindexed identity {identity_id}")


@app.command()
def stats(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Print database stats."""
    loaded = cfg(config)
    with Database(loaded.database_path) as db:
        print(db.stats())


@app.command()
def verify(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Verify config, database, models path readiness, and scan paths."""
    loaded = cfg(config)
    problems: list[str] = []
    if not loaded.reference_path.exists():
        problems.append(f"reference_path missing: {loaded.reference_path}")
    for path in loaded.scan_paths:
        if not path.exists():
            problems.append(f"scan path missing: {path}")
    with Database(loaded.database_path) as db:
        ok, message = db.verify_integrity()
        if not ok:
            problems.append(f"sqlite integrity: {message}")
    if problems:
        for problem in problems:
            print(f"[red]{problem}[/red]")
        raise typer.Exit(1)
    print("[green]verify ok[/green]")


@app.command()
def clean(
    config: Path = typer.Option(..., "--config", "-c"),
    confirmation: str = typer.Option(
        "", "--confirm", prompt="Type DELETE to remove ./outputs state"
    ),
) -> None:
    """Delete generated state after typed confirmation."""
    loaded = load_config(config)
    if confirmation != "DELETE":
        print("Aborted")
        raise typer.Exit(1)
    if loaded.output_dir.exists():
        shutil.rmtree(loaded.output_dir)
        print(f"Deleted {loaded.output_dir}")


@app.command()
def find(
    config: Path = typer.Option(..., "--config", "-c"),
    min_similarity: float | None = typer.Option(None),
    media_type: str | None = typer.Option(None),
    path_contains: str | None = typer.Option(None),
    limit: int = typer.Option(50),
) -> None:
    """Search matches."""
    loaded = cfg(config)
    with Database(loaded.database_path) as db:
        rows = db.search_matches(
            min_similarity=min_similarity,
            media_type=media_type,
            path_contains=path_contains,
            limit=limit,
        )
    for row in rows:
        timestamp = "" if row["timestamp"] is None else f" @{row['timestamp']:.2f}s"
        print(f"{row['similarity']:.4f} {row['media_type']}{timestamp} {row['path']}")


@app.command()
def duplicates(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Report SHA256 duplicate matches among matched media."""
    loaded = cfg(config)
    with Database(loaded.database_path) as db:
        rows = db.duplicate_groups()
    for row in rows:
        print(f"hash={row['hash']} count={row['count']}\n{row['paths']}")


@app.command("reclassify-noise")
def reclassify_noise(config: Path = typer.Option(..., "--config", "-c")) -> None:
    """Mark known broad-scan noise failures as skipped."""
    loaded = cfg(config)
    with Database(loaded.database_path) as db:
        rows = db.conn.execute(
            """
            SELECT id, path, error
            FROM media
            WHERE scan_status = 'failed'
            """
        ).fetchall()
        ids = [
            int(row["id"])
            for row in rows
            if is_expected_noise_error(row["path"], row["error"])
        ]
        db.conn.executemany(
            """
            UPDATE media
            SET scan_status = 'skipped',
                error = 'expected broad-scan noise: ' || COALESCE(error, '')
            WHERE id = ?
            """,
            [(media_id,) for media_id in ids],
        )
        db.conn.commit()
    print(f"Reclassified {len(ids)} failed rows as skipped")


@app.command()
def benchmark(config: Path = typer.Option(..., "--config", "-c"), sample: int = 100) -> None:
    """Run a lightweight IO hashing benchmark over configured scan paths."""
    loaded = cfg(config)
    count = 0
    from photos_finder.utils.files import iter_media_files

    for path in iter_media_files(
        loaded.scan_paths,
        loaded.all_extensions,
        loaded.ignore_paths,
        follow_symlinks=loaded.follow_symlinks,
        skip_network_mounts=loaded.skip_network_mounts,
    ):
        sha256_file(path)
        count += 1
        if count >= sample:
            break
    print(f"Hashed {count} files")


@app.command()
def web(
    config: Path = typer.Option(..., "--config", "-c"),
    host: str = "127.0.0.1",
    port: int = 8765,
) -> None:
    """Start the read-only local web UI."""
    loaded = cfg(config)
    uvicorn.run(create_app(loaded), host=host, port=port)


if __name__ == "__main__":
    app()
