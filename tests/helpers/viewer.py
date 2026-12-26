"""Read the paged web viewer through stable hooks (CR-002 markup contract).

Contract the tests rely on (the AC-30 hooks plus the gaps listed in the test plan):
- every card has class `card` and data-path, data-type, data-media-id, data-group;
- each card holds a `<button data-bookmarked="true|false">`;
- one GET `<form>` with controls named q, type, bookmarked (checkbox), sort, per_page, no `page`;
- `#result-summary` (data-total, data-page, data-pages) whenever there are results;
- `nav.pagination` with `a[rel=prev]` / `a[rel=next]` only when there is more than one page;
- `#bookmark-count` holds the header count; `role="alert"` holds inline errors.
"""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit

from photos_finder.config.settings import AppConfig
from tests.helpers.db_seed import open_db, seed_identity, seed_media
from tests.helpers.scan_env import make_config

VOID = {"img", "input", "meta", "br", "link", "hr"}
SCORE = re.compile(r"(?<![\w.])([01]\.\d+)(?![\w.])")
CLOCK = re.compile(r"(?<![\w:])(\d+:\d{2})(?![\w:])")


@dataclass
class CardView:
    """One `.card` element."""

    attrs: dict[str, str | None]
    text: str = ""
    children: list[tuple[str, dict[str, str | None]]] = field(default_factory=list)

    @property
    def path(self) -> str:
        return self.attrs.get("data-path") or ""

    @property
    def type(self) -> str | None:
        return self.attrs.get("data-type")

    @property
    def media_id(self) -> str | None:
        return self.attrs.get("data-media-id")

    @property
    def group(self) -> str | None:
        return self.attrs.get("data-group")

    def tags(self, name: str) -> list[dict[str, str | None]]:
        return [attrs for tag, attrs in self.children if tag == name]

    @property
    def img_src(self) -> str | None:
        images = self.tags("img")
        return images[0].get("src") if images else None

    @property
    def bookmarked(self) -> bool | None:
        stars = [a for a in self.tags("button") if "data-bookmarked" in a]
        if not stars:
            return None
        return stars[0]["data-bookmarked"] == "true"

    @property
    def score(self) -> float | None:
        found = SCORE.search(self.text)
        return float(found.group(1)) if found else None

    @property
    def clock(self) -> str | None:
        found = CLOCK.search(self.text)
        return found.group(1) if found else None


@dataclass
class Control:
    """A form control."""

    kind: str
    attrs: dict[str, str | None]
    options: list[tuple[str, bool]] = field(default_factory=list)


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[dict[str, Any]] = []
        self.cards: list[CardView] = []
        self.controls: dict[str, Control] = {}
        self.ids: dict[str, dict[str, Any]] = {}
        self.alerts: list[str] = []
        self.anchors: list[tuple[dict[str, str | None], str]] = []
        self.forms: list[dict[str, str | None]] = []
        self.navs: list[dict[str, str | None]] = []
        self.text_nodes: list[str] = []
        self.scripts = 0
        self.all_attr_names: set[str] = set()
        self.html_tags: list[tuple[str, dict[str, str | None]]] = []
        self._select: Control | None = None
        self._option: list[Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        self.html_tags.append((tag, values))
        self.all_attr_names.update(values)
        for frame in reversed(self.stack):
            if frame["card"] is not None:
                frame["card"].children.append((tag, values))
                break
        if tag == "script":
            self.scripts += 1
        if tag == "form":
            self.forms.append(values)
        if tag == "nav":
            self.navs.append(values)
        name = values.get("name")
        if tag == "input" and name:
            kind = (values.get("type") or "text").lower()
            self.controls[name] = Control(kind, values)
        if tag == "select" and name:
            self._select = Control("select", values)
            self.controls[name] = self._select
        if tag == "option" and self._select is not None:
            self._option = [values, "", "selected" in values]
        if tag in VOID:
            return
        card = None
        if "card" in (values.get("class") or "").split():
            card = CardView(values)
            self.cards.append(card)
        self.stack.append({"tag": tag, "attrs": values, "card": card, "text": []})

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self._select is not None and self._option is not None:
            values, text, selected = self._option
            value = values["value"] if "value" in values else text.strip()
            self._select.options.append((str(value), bool(selected)))
            self._option = None
        if tag == "select":
            self._select = None
        if not any(frame["tag"] == tag for frame in self.stack):
            return
        while self.stack:
            frame = self.stack.pop()
            text = " ".join(frame["text"]).strip()
            if frame["card"] is not None:
                frame["card"].text = text
            attrs = frame["attrs"]
            if attrs.get("id"):
                self.ids[str(attrs["id"])] = {"tag": frame["tag"], "attrs": attrs, "text": text}
            if attrs.get("role") == "alert":
                self.alerts.append(text)
            if frame["tag"] == "a":
                self.anchors.append((attrs, text))
            if frame["tag"] == tag:
                break

    def handle_data(self, data: str) -> None:
        if not data.strip():
            return
        self.text_nodes.append(data.strip())
        if self._option is not None:
            self._option[1] += data
        for frame in self.stack:
            frame["text"].append(data.strip())


class ViewerPage:
    """A parsed viewer response."""

    def __init__(self, response: Any) -> None:
        self.status: int = response.status_code
        self.html: str = response.text
        parser = _Parser()
        parser.feed(self.html)
        parser.close()
        self._p = parser

    @property
    def cards(self) -> list[CardView]:
        return self._p.cards

    @property
    def paths(self) -> list[str]:
        return [c.path for c in self.cards]

    @property
    def ids(self) -> list[str | None]:
        return [c.media_id for c in self.cards]

    @property
    def scripts(self) -> int:
        return self._p.scripts

    @property
    def attribute_names(self) -> set[str]:
        return self._p.all_attr_names

    @property
    def text_nodes(self) -> list[str]:
        return self._p.text_nodes

    def card(self, path: str | Path) -> CardView:
        wanted = str(path).lower()
        found = [c for c in self.cards if c.path == wanted]
        assert len(found) == 1, f"expected one card for {wanted!r}, got {len(found)}"
        return found[0]

    def has_text(self, needle: str) -> bool:
        return any(needle in node for node in self.text_nodes)

    def count_text(self, needle: str) -> int:
        return sum(needle in node for node in self.text_nodes)

    # form controls
    def control(self, name: str) -> str | bool | None:
        """Effective value of a control: text value, checkbox state, or selected option."""
        control = self._p.controls.get(name)
        if control is None:
            return None
        if control.kind == "checkbox":
            return "checked" in control.attrs
        if control.kind == "select":
            chosen = [value for value, selected in control.options if selected]
            if chosen:
                return chosen[0]
            return control.options[0][0] if control.options else None
        return control.attrs.get("value") or ""

    def option_values(self, name: str) -> list[str]:
        control = self._p.controls.get(name)
        return [value for value, _ in control.options] if control else []

    @property
    def control_names(self) -> set[str]:
        return set(self._p.controls)

    @property
    def form_methods(self) -> list[str]:
        return [(f.get("method") or "get").lower() for f in self._p.forms]

    # summary, navigation, header
    def _summary_int(self, key: str) -> int | None:
        element = self._p.ids.get("result-summary")
        if element is None:
            return None
        raw = element["attrs"].get(key)
        return int(raw) if raw is not None and raw.lstrip("-").isdigit() else None

    @property
    def total(self) -> int | None:
        return self._summary_int("data-total")

    @property
    def page_no(self) -> int | None:
        return self._summary_int("data-page")

    @property
    def pages(self) -> int | None:
        return self._summary_int("data-pages")

    @property
    def has_pagination(self) -> bool:
        return any("pagination" in (n.get("class") or "").split() for n in self._p.navs)

    def rel_href(self, rel: str) -> str | None:
        for attrs, _text in self._p.anchors:
            if (attrs.get("rel") or "") == rel:
                return attrs.get("href")
        return None

    @property
    def bookmark_count(self) -> int | None:
        element = self._p.ids.get("bookmark-count")
        if element is None:
            return None
        digits = re.findall(r"\d+", element["text"])
        return int(digits[0]) if digits else None

    @property
    def alerts(self) -> list[str]:
        return self._p.alerts

    @property
    def anchors(self) -> list[tuple[dict[str, str | None], str]]:
        return self._p.anchors

    def non_file_links(self) -> list[str]:
        """href of every anchor that is not a card's file link."""
        return [
            str(a.get("href"))
            for a, _ in self._p.anchors
            if not str(a.get("href") or "").startswith("file://")
        ]

    def clear_href(self) -> str | None:
        for attrs, text in self._p.anchors:
            if "clear" in text.lower():
                return attrs.get("href")
        return None


def fetch(client: Any, query: str | dict[str, object] | None = None) -> ViewerPage:
    """GET / with a raw query string or a params dict."""
    if query is None:
        response = client.get("/")
    elif isinstance(query, str):
        response = client.get("/?" + query)
    else:
        response = client.get("/", params=query)
    return ViewerPage(response)


def follow(client: Any, href: str) -> ViewerPage:
    """GET a link taken from the page (relative to /)."""
    return ViewerPage(client.get(urljoin("/", href)))


def query_of(href: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(href).query, keep_blank_values=True)


def seed_library(
    base: Path, *entries: str | tuple[str, dict[str, Any]], **config_overrides: Any
) -> AppConfig:
    """Config plus media rows. An entry is a path or (path, seed_media keyword arguments).

    A `thumbnail_names` keyword automatically gets thumbnails_dir=config.thumbnails_dir.
    """
    config = make_config(base, **config_overrides)
    with open_db(config) as db:
        seed_identity(db)
        for entry in entries:
            path, kwargs = (entry, {}) if isinstance(entry, str) else entry
            options = dict(kwargs)
            if "thumbnail_names" in options:
                options.setdefault("thumbnails_dir", config.thumbnails_dir)
            seed_media(db, Path(path), **options)
    return config


def numbered(prefix: str, count: int, suffix: str = ".jpg") -> list[str]:
    """Stable paths like /seeded/p000.jpg ..."""
    return [f"{prefix}{index:03d}{suffix}" for index in range(count)]
