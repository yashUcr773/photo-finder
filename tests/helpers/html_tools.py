"""Parse HTML with html.parser so tests assert on stable hooks, never on whole markup."""

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser


@dataclass
class Page:
    """Parsed document."""

    tags: list[tuple[str, dict[str, str | None]]] = field(default_factory=list)
    texts: list[tuple[str, str]] = field(default_factory=list)

    def by_tag(self, name: str) -> list[dict[str, str | None]]:
        return [attrs for tag, attrs in self.tags if tag == name]

    def cards(self) -> list[dict[str, str | None]]:
        return [a for _, a in self.tags if "card" in (a.get("class") or "").split()]

    def card_paths(self) -> list[str]:
        return [a.get("data-path") or "" for a in self.cards()]

    def attribute_names(self) -> set[str]:
        return {name for _, attrs in self.tags for name in attrs}

    def text_in(self, tag: str) -> list[str]:
        return [text.strip() for parent, text in self.texts if parent == tag]


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.page = Page()
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.page.tags.append((tag, dict(attrs)))
        if tag not in {"img", "input", "meta", "br", "link"}:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.page.texts.append((self.stack[-1] if self.stack else "", data))


def parse_page(markup: str) -> Page:
    """Parse markup into tags with unescaped attribute values and text nodes."""
    parser = _Parser()
    parser.feed(markup)
    parser.close()
    return parser.page


def squash(text: str) -> str:
    """Remove all whitespace so rich line wrapping cannot split a value."""
    return re.sub(r"\s+", "", text)


def counter_value(output: str, key: str) -> int:
    """Read a counter such as {'pruned': 1} from CLI output."""
    match = re.search(rf"['\"]?{re.escape(key)}['\"]?[:=](\d+)", squash(output))
    assert match is not None, f"counter {key!r} not found in output: {output!r}"
    return int(match.group(1))


def has_counter(output: str, key: str, value: int) -> bool:
    """True if the output shows the counter with the exact value."""
    found = re.search(rf"['\"]?{re.escape(key)}['\"]?[:=](\d+)", squash(output))
    return found is not None and int(found.group(1)) == value
