"""HTML for the web viewer. Every filesystem or database value is escaped (BR-004)."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from photos_finder.web.paging import MEDIA_TYPES, PER_PAGE_CHOICES, SORTS, ViewerParams

SORT_LABELS = {"similarity": "Best match", "newest": "Newest file", "path": "Path"}
TYPE_LABELS = {"all": "All types", "image": "Photos", "video": "Videos"}

STYLE = """
body{background:#0d1117;color:#e6edf3;font-family:-apple-system,BlinkMacSystemFont,sans-serif;margin:0}
header{position:sticky;top:0;z-index:1;background:#161b22;padding:16px}
form.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input,select,button{padding:10px;background:#0d1117;color:#e6edf3;border:1px solid #30363d;
border-radius:8px}
label{display:flex;gap:6px;align-items:center}
main{padding:16px}
.grid,.group-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}
.group{grid-column:1/-1;border:1px dashed #58a6ff;border-radius:12px;padding:12px;margin:16px 0}
.group-label{color:#58a6ff;margin-bottom:8px;font-weight:600}
.card{display:flex;flex-direction:column;gap:8px;background:#161b22;border:1px solid #30363d;
border-radius:12px;padding:12px}
.card img{width:100%;height:180px;object-fit:cover}
.card button{align-self:flex-start;cursor:pointer;font-size:18px;line-height:1}
.card button[data-bookmarked=true]{color:#e3b341}
a{color:#58a6ff}small{color:#8b949e;word-break:break-word}
nav.pagination{display:flex;gap:16px;justify-content:center;padding:16px}
.disabled{color:#8b949e}.empty{padding:32px;text-align:center}
.error{background:#5a1e1e;border-radius:8px;padding:8px;margin-top:8px}
"""

SCRIPT = """
(function(){
var form=document.querySelector('form.filters');
form.addEventListener('change',function(e){if(e.target.name!=='q'){form.submit();}});
var countEl=document.getElementById('bookmark-count');
var errorEl=null;
function showError(message){
  if(!errorEl){
    errorEl=document.createElement('div');
    errorEl.setAttribute('role','alert');
    errorEl.className='error';
    document.querySelector('header').appendChild(errorEl);
  }
  errorEl.textContent=message;
}
function clearError(){if(errorEl){errorEl.remove();errorEl=null;}}
function bump(delta){
  var now=parseInt(countEl.textContent,10)+delta;
  countEl.textContent=String(Math.max(0,now));
}
function glyph(button,on){button.textContent=on?'\\u2605':'\\u2606';}
function confirm(button,on){
  button.dataset.bookmarked=on?'true':'false';
  button.setAttribute('aria-pressed',on?'true':'false');
  glyph(button,on);
}
function flush(button){
  var state=button._state;
  if(state.busy||state.desired===state.confirmed){return;}
  var want=state.desired;
  state.busy=true;
  var id=button.closest('.card').dataset.mediaId;
  fetch('/api/media/'+encodeURIComponent(id)+'/bookmark',{
    method:want?'PUT':'DELETE',headers:{'Content-Type':'application/json'}
  }).then(function(response){
    if(!response.ok){throw new Error('HTTP '+response.status);}
    state.busy=false;state.confirmed=want;
    confirm(button,want);bump(want?1:-1);clearError();
    flush(button);
  }).catch(function(){
    state.busy=false;state.desired=state.confirmed;
    glyph(button,state.confirmed);
    showError('Could not save the bookmark. Try again.');
  });
}
document.addEventListener('click',function(e){
  var button=e.target.closest('button[data-bookmarked]');
  if(!button){return;}
  if(!button._state){
    var now=button.dataset.bookmarked==='true';
    button._state={confirmed:now,desired:now,busy:false,timer:null};
  }
  var state=button._state;
  state.desired=!state.desired;
  glyph(button,state.desired);
  clearTimeout(state.timer);
  state.timer=setTimeout(function(){flush(button);},200);
});
})();
"""


@dataclass(frozen=True)
class CardData:
    """One card: the file's representative match and where it sits."""

    media_id: int
    path: str
    media_type: str
    similarity: float
    timestamp: float | None
    thumbnail_path: str | None
    bookmarked: bool
    group: str


def clock(seconds: float) -> str:
    """Whole-second m:ss label."""
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def render_card(card: CardData) -> str:
    """One card, escaped in every text and attribute position."""
    thumb = ""
    if card.thumbnail_path:
        name = quote(Path(card.thumbnail_path).name)
        thumb = f'<img src="/thumbnails/{escape(name)}" alt="thumbnail">'
    stamp = ""
    if card.media_type == "video" and card.timestamp is not None:
        stamp = f'<span class="ts">{clock(card.timestamp)}</span>'
    path_text = escape(card.path)
    state = "true" if card.bookmarked else "false"
    star = "\u2605" if card.bookmarked else "\u2606"
    return (
        f'<article class="card" data-path="{escape(card.path.lower())}"'
        f' data-type="{escape(card.media_type)}" data-media-id="{card.media_id}"'
        f' data-group="{escape(card.group)}">{thumb}'
        f"<div><b>{card.similarity:.4f}</b> {stamp}</div>"
        f'<a href="file://{path_text}">{escape(Path(card.path).name)}</a>'
        f"<small>{path_text}</small>"
        f'<button type="button" data-bookmarked="{state}" aria-pressed="{state}"'
        f' title="Bookmark">{star}</button></article>'
    )


def render_groups(groups: list[list[CardData]]) -> str:
    """Single cards sit in the grid, copy groups under a shared label."""
    parts = []
    for group in groups:
        if len(group) == 1:
            parts.append(render_card(group[0]))
            continue
        label = f"Same photo \u00b7 {len(group)} copies"
        cards = "".join(render_card(card) for card in group)
        parts.append(
            f'<section class="group"><div class="group-label">{label}</div>'
            f'<div class="group-cards">{cards}</div></section>'
        )
    return "".join(parts)


def page_url(params: ViewerParams, page: int | None = None) -> str:
    """Viewer URL that reproduces the parameters (and optionally a page)."""
    query: dict[str, Any] = {}
    if params.q:
        query["q"] = params.q
    query["type"] = params.media_type
    query["sort"] = params.sort
    query["per_page"] = params.per_page
    if params.bookmarked:
        query["bookmarked"] = "1"
    if page is not None:
        query["page"] = page
    return "/?" + urlencode(query)


def _options(values: tuple[Any, ...], labels: dict[Any, str] | None, chosen: Any) -> str:
    return "".join(
        f'<option value="{escape(str(value))}"{" selected" if value == chosen else ""}>'
        f"{escape(labels[value] if labels else str(value))}</option>"
        for value in values
    )


def render_form(params: ViewerParams) -> str:
    """The GET form that carries every filter; it never sets a page."""
    checked = " checked" if params.bookmarked else ""
    return (
        '<form class="filters" method="get" action="/">'
        f'<input id="q" name="q" type="search" placeholder="Search path"'
        f' value="{escape(params.q)}">'
        f'<select id="t" name="type" aria-label="Type">'
        f"{_options(MEDIA_TYPES, TYPE_LABELS, params.media_type)}</select>"
        f'<label><input type="checkbox" name="bookmarked" value="1"{checked}> Bookmarked only'
        "</label>"
        f'<select name="sort" aria-label="Sort">{_options(SORTS, SORT_LABELS, params.sort)}'
        "</select>"
        f'<select name="per_page" aria-label="Per page">'
        f"{_options(PER_PAGE_CHOICES, None, params.per_page)}</select>"
        '<button type="submit">Search</button></form>'
    )


def render_nav(params: ViewerParams, page: int, pages: int) -> str:
    """Previous/next navigation; empty when everything fits on one page."""
    if pages <= 1:
        return ""
    if page > 1:
        prev = f'<a rel="prev" href="{escape(page_url(params, page - 1))}">Previous</a>'
    else:
        prev = '<span class="disabled">Previous</span>'
    if page < pages:
        nxt = f'<a rel="next" href="{escape(page_url(params, page + 1))}">Next</a>'
    else:
        nxt = '<span class="disabled">Next</span>'
    return (
        f'<nav class="pagination" aria-label="Pages">{prev}'
        f"<span>Page {page} of {pages}</span>{nxt}</nav>"
    )


def render_page(
    *,
    stats: dict[str, Any],
    bookmark_count: int,
    params: ViewerParams,
    groups: list[list[CardData]],
    page: int,
    pages: int,
    total: int,
    has_any: bool,
) -> str:
    """The whole viewer page."""
    if groups:
        body = (
            f'<p id="result-summary" data-total="{total}" data-page="{page}"'
            f' data-pages="{pages}">{total} files \u00b7 page {page} of {pages}</p>'
            f'<div class="grid">{render_groups(groups)}</div>{render_nav(params, page, pages)}'
        )
    elif not has_any:
        body = '<p class="empty">No matches yet \u2014 run a scan</p>'
    else:
        clear = "/?" + urlencode({"sort": params.sort, "per_page": params.per_page})
        body = (
            '<p class="empty">No results for these filters. '
            f'<a href="{escape(clear)}">Clear filters</a></p>'
        )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><title>Photos Finder</title>"
        f"<style>{STYLE}</style></head><body><header><h1>Photos Finder</h1>"
        f"<p>Media {stats['media_total']} \u00b7 Matches {stats['matches_total']}"
        f" \u00b7 Errors {stats['errors_total']} \u00b7 Bookmarked"
        f' <span id="bookmark-count">{bookmark_count}</span></p>'
        f"{render_form(params)}</header><main>{body}</main><script>{SCRIPT}</script>"
        "</body></html>"
    )
