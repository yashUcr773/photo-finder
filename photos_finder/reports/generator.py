"""Markdown and HTML report generation."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database
from photos_finder.scanner.classifier import is_expected_noise_error
from photos_finder.utils.files import human_size


def generate_markdown(config: AppConfig) -> Path:
    """Generate results.md."""
    config.ensure_output_dirs()
    target = config.reports_dir / "results.md"
    with Database(config.database_path) as db:
        stats = db.stats()
        rows = filter_internal_matches(db.search_matches(limit=100000), config)
        failed_media = db.conn.execute(
            """
            SELECT path, media_type, error, scanned_at
            FROM media
            WHERE scan_status = 'failed'
            ORDER BY scanned_at DESC
            """
        ).fetchall()
        actionable_errors, expected_noise_errors = split_failed_media(failed_media)

    lines = [
        "# Photos Finder Results",
        "",
        "## Summary",
        "",
        f"- Media indexed: {stats['media_total']}",
        f"- Matching faces: {stats['matches_total']}",
        f"- Current failed media: {len(failed_media)}",
        f"- Actionable failures: {len(actionable_errors)}",
        f"- Expected broad-scan noise: {len(expected_noise_errors)}",
        f"- By status: `{stats['by_status']}`",
        f"- By type: `{stats['by_type']}`",
        "",
        "## Matches",
        "",
        "| Similarity | Type | Path | Timestamp | Modified | Size | Thumbnail |",
        "|---:|---|---|---:|---|---:|---|",
    ]
    for row in rows:
        path = Path(row["path"])
        link = f"[{path.name}](file://{path})"
        thumb = row["thumbnail_path"] or ""
        timestamp = "" if row["timestamp"] is None else f"{row['timestamp']:.2f}s"
        lines.append(
            f"| {row['similarity']:.4f} | {row['media_type']} | {link} | {timestamp} | "
            f"{row['modified_time']} | {human_size(int(row['size'] or 0))} | {thumb} |"
        )

    lines.extend(
        [
            "",
            "## Actionable Failures",
            "",
            "These are current failed media rows after filtering known `/Volumes` "
            "broad-scan noise.",
            "",
            "| Type | Path | Error | Time |",
            "|---|---|---|---|",
        ]
    )
    for row in actionable_errors[:500]:
        lines.append(
            f"| {row['media_type']} | `{row['path']}` | {row['error'] or ''} "
            f"| {row['scanned_at']} |"
        )

    lines.extend(
        [
            "",
            "## Expected Broad-Scan Noise",
            "",
            f"{len(expected_noise_errors)} current failed rows look like expected noise "
            "from scanning all of `/Volumes`, such as TypeScript `.ts` files, Crossover "
            "pseudo-drives, simulator internals, and invalid sticker/cache assets.",
        ]
    )

    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def generate_html(config: AppConfig) -> Path:
    """Generate a static read-only HTML report."""
    config.ensure_output_dirs()
    target = config.reports_dir / "results.html"
    with Database(config.database_path) as db:
        stats = db.stats()
        rows = filter_internal_matches(db.search_matches(limit=100000), config)
        failed_media = db.conn.execute(
            "SELECT path, media_type, error, scanned_at FROM media WHERE scan_status = 'failed'"
        ).fetchall()
        actionable_errors, expected_noise_errors = split_failed_media(failed_media)

    cards = []
    for row in rows:
        path = Path(row["path"])
        thumb = row["thumbnail_path"]
        img = ""
        if thumb:
            src = html.escape(relative_to_report(Path(thumb), target.parent))
            img = f'<img src="{src}" alt="thumbnail">'
        timestamp = "" if row["timestamp"] is None else f"{row['timestamp']:.2f}s"
        cards.append(
            f"""
            <article class="card" data-type="{html.escape(row['media_type'])}"
                     data-path="{html.escape(row['path'].lower())}"
                     data-similarity="{row['similarity']:.6f}">
              {img}
              <div class="body">
                <div class="score">{row['similarity']:.4f}</div>
                <div>{html.escape(row['media_type'])} {html.escape(timestamp)}</div>
                <a href="file://{html.escape(row['path'])}">{html.escape(path.name)}</a>
                <small>{html.escape(str(path.parent))}</small>
              </div>
            </article>
            """
        )

    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Photos Finder Results</title>
  <style>
    :root {{ color-scheme: dark; font-family: -apple-system, BlinkMacSystemFont, sans-serif; }}
    body {{ margin: 0; background: #0d1117; color: #e6edf3; }}
    header {{ position: sticky; top: 0; background: #161b22; padding: 16px; z-index: 1; }}
    input, select {{ padding: 10px; border-radius: 8px; border: 1px solid #30363d; background:#0d1117; color:#e6edf3; }}
    .stats {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 12px 0; }}
    .stat {{ background:#21262d; border-radius: 10px; padding: 10px 12px; }}
    main {{ display:grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap:16px; padding:16px; }}
    .card {{ background:#161b22; border:1px solid #30363d; border-radius: 12px; overflow:hidden; }}
    .card img {{ width:100%; height:180px; object-fit:cover; background:#010409; display:block; }}
    .body {{ padding:12px; display:flex; flex-direction:column; gap:6px; }}
    .score {{ font-size: 20px; font-weight: 700; }}
    a {{ color:#58a6ff; word-break:break-word; }}
    small {{ color:#8b949e; word-break:break-word; }}
  </style>
</head>
<body>
  <header>
    <h1>Photos Finder Results</h1>
    <div class="stats">
      <div class="stat">Media: {stats['media_total']}</div>
      <div class="stat">Matches: {stats['matches_total']}</div>
      <div class="stat">Actionable failures: {len(actionable_errors)}</div>
      <div class="stat">Expected noise: {len(expected_noise_errors)}</div>
    </div>
    <input id="search" placeholder="Search path">
    <select id="type"><option value="">All</option><option value="image">Images</option><option value="video">Videos</option></select>
  </header>
  <main id="grid">{''.join(cards)}</main>
  <script>
    const search = document.getElementById('search');
    const type = document.getElementById('type');
    const cards = Array.from(document.querySelectorAll('.card'));
    function applyFilters() {{
      const q = search.value.toLowerCase();
      const t = type.value;
      for (const card of cards) {{
        const visible = card.dataset.path.includes(q) && (!t || card.dataset.type === t);
        card.style.display = visible ? '' : 'none';
      }}
    }}
    search.addEventListener('input', applyFilters);
    type.addEventListener('change', applyFilters);
  </script>
</body>
</html>"""  # noqa: E501 - embedded HTML/CSS template
    target.write_text(document, encoding="utf-8")
    return target


def relative_to_report(path: Path, report_dir: Path) -> str:
    """Return a report-relative thumbnail path if possible."""
    try:
        return str(path.resolve().relative_to(report_dir.resolve()))
    except ValueError:
        try:
            return str(Path("..") / path.resolve().relative_to(report_dir.parent.resolve()))
        except ValueError:
            return str(path)


def split_failed_media(rows: list[Any]) -> tuple[list[Any], list[Any]]:
    """Split failed media rows into actionable failures and expected broad-scan noise."""
    actionable = []
    expected_noise = []
    for row in rows:
        if is_expected_noise_error(row["path"], row["error"]):
            expected_noise.append(row)
        else:
            actionable.append(row)
    return actionable, expected_noise


def filter_internal_matches(rows: list[Any], config: AppConfig) -> list[Any]:
    """Remove app-owned output/reference paths from reports."""
    return [row for row in rows if not is_internal_path(Path(row["path"]), config)]


def is_internal_path(path: Path, config: AppConfig) -> bool:
    """Return True when a path belongs to app-generated state or reference inputs."""
    resolved = safe_resolve(path)
    for internal in [
        config.output_dir,
        config.reference_path,
        config.reference_store_path,
    ]:
        internal_resolved = safe_resolve(internal)
        if resolved == internal_resolved or internal_resolved in resolved.parents:
            return True
    return False


def safe_resolve(path: Path) -> Path:
    """Resolve a path without failing on stale broad-scan paths."""
    try:
        return path.resolve()
    except OSError:
        return path.absolute()
