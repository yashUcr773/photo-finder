"""FastAPI local web UI: a paged results viewer plus the bookmark API (the only writes)."""

from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from photos_finder.config.settings import AppConfig
from photos_finder.database.db import Database
from photos_finder.reports.generator import is_internal_path
from photos_finder.web.grouping import Fingerprint, build_groups
from photos_finder.web.paging import RankedItem, order_groups, paginate, parse_params
from photos_finder.web.render import CardData, render_page

LOCAL_HOST = re.compile(r"^(127\.0\.0\.1|localhost):\d{1,5}$")
MEDIA_ID = re.compile(r"[0-9]{1,18}")

RowSignature = tuple[tuple[Any, ...], ...]


def guard_writes(request: Request) -> None:
    """Refuse a state-changing request unless it is a local, same-origin JSON request (BR-009).

    Add this as a dependency to every route that changes state.
    """
    content_type = request.headers.get("content-type", "")
    if content_type.split(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=403, detail="JSON content type required")
    host = request.headers.get("host", "")
    if not LOCAL_HOST.match(host):
        raise HTTPException(status_code=403, detail="Host not allowed")
    origin = request.headers.get("origin")
    if origin is not None and origin != f"http://{host}":
        raise HTTPException(status_code=403, detail="Origin not allowed")


@dataclass(frozen=True)
class _Snapshot:
    """Copy groups of the listed files, valid while the grouping inputs are unchanged."""

    signature: RowSignature
    listed_ids: frozenset[int]
    groups: list[list[int]]


class _GroupCache:
    """Builds the copy groups once per distinct set of grouping inputs (AC-29)."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.lock = threading.Lock()
        self.snapshot: _Snapshot | None = None

    def listed(self, rows: list[sqlite3.Row]) -> tuple[list[sqlite3.Row], list[list[int]]]:
        """Rows outside the app's own folders, and their copy groups."""
        signature = tuple(
            (r["media_id"], r["path"], r["media_type"], r["hash"], r["phash"], r["dhash"])
            for r in rows
        )
        with self.lock:
            snapshot = self.snapshot
            if snapshot is None or snapshot.signature != signature:
                snapshot = self._build(rows, signature)
                self.snapshot = snapshot
        kept = [row for row in rows if row["media_id"] in snapshot.listed_ids]
        return kept, snapshot.groups

    def _build(self, rows: list[sqlite3.Row], signature: RowSignature) -> _Snapshot:
        kept = [r for r in rows if not is_internal_path(Path(r["path"]), self.config)]
        fingerprints = [
            Fingerprint(r["media_id"], r["media_type"], r["hash"], r["phash"], r["dhash"])
            for r in kept
        ]
        return _Snapshot(
            signature,
            frozenset(r["media_id"] for r in kept),
            build_groups(fingerprints, self.config.viewer.copy_max_distance),
        )


def create_app(config: AppConfig) -> FastAPI:
    """Create the local web application."""
    app = FastAPI(title="Photos Finder")
    config.ensure_output_dirs()
    app.mount("/thumbnails", StaticFiles(directory=config.thumbnails_dir), name="thumbnails")
    cache = _GroupCache(config)

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> str:
        params = parse_params(request.query_params)
        with Database(config.database_path) as db:
            rows, _total = db.viewer_items()
            stats = db.stats()
        listed, groups = cache.listed(rows)
        needle = params.q.lower()
        visible = {
            row["media_id"]: row
            for row in listed
            if (params.media_type == "all" or row["media_type"] == params.media_type)
            and (not params.bookmarked or row["bookmarked"])
            and (not needle or needle in row["path"].lower())
        }
        shown = [[key for key in group if key in visible] for group in groups]
        ranked = [
            RankedItem(key, row["path"], row["similarity"], row["modified_time"])
            for key, row in visible.items()
        ]
        ordered = order_groups(ranked, [group for group in shown if group], params.sort)
        current = paginate(ordered, params.page, params.per_page)
        cards = [
            [_card(visible[key], min(group) if len(group) > 1 else None) for key in group]
            for group in current.groups
        ]
        return render_page(
            stats=stats,
            bookmark_count=sum(1 for row in listed if row["bookmarked"]),
            params=params,
            groups=cards,
            page=current.page,
            pages=current.total_pages,
            total=current.total_items,
            has_any=bool(listed),
        )

    def set_bookmark(media_id: str, on: bool) -> dict[str, bool]:
        if not MEDIA_ID.fullmatch(media_id):
            raise HTTPException(status_code=422, detail="Invalid media id")
        with Database(config.database_path) as db:
            path = db.listed_media_path(int(media_id))
            if path is None or is_internal_path(Path(path), config):
                raise HTTPException(status_code=404, detail="Unknown media id")
            db.set_bookmark(path, on)
        return {"bookmarked": on}

    @app.put("/api/media/{media_id}/bookmark", dependencies=[Depends(guard_writes)])
    def add_bookmark(media_id: str) -> dict[str, bool]:
        return set_bookmark(media_id, True)

    @app.delete("/api/media/{media_id}/bookmark", dependencies=[Depends(guard_writes)])
    def remove_bookmark(media_id: str) -> dict[str, bool]:
        return set_bookmark(media_id, False)

    return app


def _card(row: sqlite3.Row, group_anchor: int | None) -> CardData:
    return CardData(
        media_id=row["media_id"],
        path=row["path"],
        media_type=row["media_type"],
        similarity=row["similarity"],
        timestamp=row["timestamp"],
        thumbnail_path=row["thumbnail_path"],
        bookmarked=bool(row["bookmarked"]),
        group=f"g{group_anchor}" if group_anchor is not None else "",
    )
