"""FastAPI read-only web UI."""

from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database


def create_app(config: AppConfig) -> FastAPI:
    """Create the read-only local web application."""
    app = FastAPI(title="Photos Finder")
    config.ensure_output_dirs()
    app.mount("/thumbnails", StaticFiles(directory=config.thumbnails_dir), name="thumbnails")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        with Database(config.database_path) as db:
            rows = db.search_matches(limit=100000)
            stats = db.stats()
        cards = []
        for row in rows:
            thumb = ""
            if row["thumbnail_path"]:
                thumb_path = Path(row["thumbnail_path"])
                thumb = f'<img src="/thumbnails/{escape(thumb_path.name)}" alt="thumbnail">'
            path_text = escape(row["path"])
            cards.append(
                f"""
                <article class="card" data-path="{escape(row['path'].lower())}" data-type="{escape(row['media_type'])}">
                  {thumb}
                  <b>{row['similarity']:.4f}</b>
                  <a href="file://{path_text}">{escape(Path(row['path']).name)}</a>
                  <small>{path_text}</small>
                </article>
                """  # noqa: E501 - embedded HTML template
            )
        return f"""<!doctype html><html><head><title>Photos Finder</title>
        <style>
        body{{background:#0d1117;color:#e6edf3;font-family:-apple-system,BlinkMacSystemFont,sans-serif;margin:0}}
        header{{position:sticky;top:0;background:#161b22;padding:16px}}
        input,select{{padding:10px;background:#0d1117;color:#e6edf3;border:1px solid #30363d;border-radius:8px}}
        main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px;padding:16px}}
        .card{{display:flex;flex-direction:column;gap:8px;background:#161b22;border:1px solid #30363d;border-radius:12px;padding:12px}}
        img{{width:100%;height:180px;object-fit:cover}}a{{color:#58a6ff}}small{{color:#8b949e;word-break:break-word}}
        </style></head><body><header><h1>Photos Finder</h1>
        <p>Media {stats['media_total']} · Matches {stats['matches_total']} · Errors {stats['errors_total']}</p>
        <input id="q" placeholder="Search path"><select id="t"><option value="">All</option><option>image</option><option>video</option></select>
        </header><main>{''.join(cards)}</main><script>
        const q=document.getElementById('q'),t=document.getElementById('t'),cards=[...document.querySelectorAll('.card')];
        function f(){{const s=q.value.toLowerCase();const ty=t.value;cards.forEach(c=>c.style.display=(c.dataset.path.includes(s)&&(!ty||c.dataset.type===ty))?'':'none')}}
        q.oninput=f;t.onchange=f;</script></body></html>"""  # noqa: E501 - embedded HTML/CSS template

    return app
