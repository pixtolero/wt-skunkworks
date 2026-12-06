"""Feeds, parsing, state and Discord posting (no GUI dependency).

Discord embeds are always in English. The GUI translates its own labels.
"""

from __future__ import annotations

import json
import os
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

try:
    import fcntl
except ImportError:   # not available on Windows: no cross-process lock there
    fcntl = None

from . import __version__

USER_AGENT = f"WTSkunkWorks/{__version__}"
BOT_USERNAME = "WT-SkunkWorks"

# Discord limits
DISCORD_TOTAL_EMBED_SIZE = 6000   # sum of all embed sizes in ONE message
DESCRIPTION_LIMIT = 1500          # keep summaries compact and readable
TITLE_LIMIT = 256
FOOTER_LIMIT = 2048
MAX_IMAGES_PER_EMBED = 2
REPORT_DESCRIPTION_LIMIT = 3500   # monthly reports: embed descriptions allow up to 4096


@dataclass(frozen=True)
class Feed:
    key: str            # stable id, also used by the GUI and translations
    url: str
    tag: str            # English label used in Discord embeds
    color: int
    vote_button: bool = False
    title_pattern: str = ""   # keep only entries whose title matches this regex (case-insensitive)


FEEDS: list[Feed] = [
    Feed("new", "https://forum.warthunder.com/c/suggestions/31.rss",
         "New Suggestion", 0x6D4AFF, vote_button=True),
    Feed("passed", "https://forum.warthunder.com/c/suggestions-devs/passed/46.rss",
         "Passed To Consideration", 0xF0B232),
    Feed("implemented", "https://forum.warthunder.com/c/suggestions-devs/implemented/47.rss",
         "Implemented To The Game", 0x23A559),
    Feed("report", "https://forum.warthunder.com/c/suggestions-news/44.rss",
         "Monthly Report", 0x3584E4, title_pattern=r"passed to (?:the )?dev"),
]

VOTE_BUTTON_LABEL = "Vote for this Suggestion"
VOTE_BUTTON_EMOJI = "🗳️"


@dataclass
class PollOption:
    label: str
    votes: int | None      # None when the forum hides results until the poll closes


@dataclass
class Poll:
    title: str
    status: str            # "open" or "closed"
    kind: str              # "regular", "multiple" or "number"
    voters: int
    options: list[PollOption]

    @property
    def closed(self) -> bool:
        return self.status == "closed"

    def percent(self, option: PollOption) -> float | None:
        """Share of one option, or None when results are hidden."""
        if option.votes is None:
            return None
        total = self.voters if self.kind == "multiple" else sum(o.votes or 0 for o in self.options)
        return 100.0 * option.votes / total if total else 0.0

    def summary(self) -> str:
        """Compact text for a Discord embed field."""
        lines = []
        for o in self.options:
            if o.votes is None:
                lines.append(truncate(o.label, 100))
            else:
                lines.append(f"{truncate(o.label, 100)}: {o.votes} ({self.percent(o):.0f}%)")
        state = "closed" if self.closed else "in progress"
        lines.append(f"{self.voters} voters · {state}")
        return "\n".join(lines)


@dataclass
class Entry:
    id: str
    title: str
    link: str
    author: str
    published: str
    summary: str
    images: list[str] = field(default_factory=list)
    full_text: str = ""          # complete first post, plain text (loaded on demand)
    full_markup: str = ""        # same as Pango markup with clickable links (GUI)
    full_markdown: str = ""      # same as Discord markdown (embeds)
    polls: list = field(default_factory=list)   # list[Poll]
    detail_loaded: bool = False


# ---------------------------------------------------------------------------
# State (already-posted topics)
# ---------------------------------------------------------------------------

def load_state(path: Path) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("seen"), dict):
                return data
        except (json.JSONDecodeError, OSError):
            print("[WARN] Could not read state file, starting fresh.")
    return {"seen": {}}


def save_state(path: Path, state: dict) -> None:
    """Write atomically: a crash must not leave a truncated file (it would be read as
    "nothing seen" and everything would be posted again)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def state_lock(path: Path):
    """Exclusive lock for the whole load -> post -> save sequence.

    The GUI and a cron job (or two cron runs) share the same state file: without
    this, both can see an entry as new and post it twice.
    """
    if fcntl is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def mark_seen(state: dict, entry_ids: list[str]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    for entry_id in entry_ids:
        state["seen"][entry_id] = now


# ---------------------------------------------------------------------------
# Feed parsing
# ---------------------------------------------------------------------------

_BLOCK_TAGS = {"p", "div", "ul", "ol", "blockquote", "pre", "table", "tr",
               "h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP_TAGS = {"img", "script", "style", "svg", "noscript"}


def _convert(html: str, mode: str, base: str = "") -> str:
    """HTML -> 'text', Pango 'markup' (clickable links, GUI) or Discord 'markdown'."""
    from html import escape
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup, Comment, NavigableString, Tag

    marks = {  # mode -> (open, close)
        "bold": {"markup": ("<b>", "</b>"), "markdown": ("**", "**")},
        "italic": {"markup": ("<i>", "</i>"), "markdown": ("*", "*")},
        "code": {"markup": ("<tt>", "</tt>"), "markdown": ("`", "`")},
    }

    def style(kind: str, inner: str) -> str:
        pair = marks[kind].get(mode)
        if not pair or not inner.strip():
            return inner
        lead = inner[: len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()):]
        return f"{lead}{pair[0]}{inner.strip()}{pair[1]}{trail}"

    def walk(node) -> str:
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            text = str(node)
            return escape(text, quote=False) if mode == "markup" else text
        if not isinstance(node, Tag) or node.name in _SKIP_TAGS:
            return ""
        classes = node.get("class") or []
        if "meta" in classes or any(c == "poll" or c.startswith("poll-") for c in classes):
            return ""  # lightbox captions, and the poll's own markup (polls are shown separately)
        if node.name == "br":
            return "\n"
        inner = "".join(walk(child) for child in node.children)
        name = node.name
        if name == "a":
            href = urljoin(base, node.get("href") or "")
            if not href.startswith(("http://", "https://")) or not inner.strip():
                return inner
            if mode == "markup":
                return f'<a href="{escape(href, quote=True)}">{inner}</a>'
            if mode == "markdown" and inner.strip() != href:
                return f"[{inner.strip()}]({href})"
            return inner
        if name in ("b", "strong"):
            return style("bold", inner)
        if name in ("em", "i"):
            return style("italic", inner)
        if name == "code":
            return style("code", inner)
        if name == "li":
            return "• " + inner.strip() + "\n"
        if name in _BLOCK_TAGS:
            if len(name) == 2 and name[0] == "h":
                inner = style("bold", inner)
            return inner + "\n\n"
        return inner

    root = BeautifulSoup(html or "", "html.parser")
    text = "".join(walk(child) for child in root.children).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_text(html: str, base: str = "") -> str:
    """Plain text, paragraphs kept."""
    return _convert(html, "text", base)


def html_to_markup(html: str, base: str = "") -> str:
    """Pango markup with clickable links (for GTK labels)."""
    return _convert(html, "markup", base)


def html_to_markdown(html: str, base: str = "") -> str:
    """Discord markdown (links, bold, italic, code)."""
    return _convert(html, "markdown", base)


def strip_html(text: str) -> str:
    return html_to_text(text)


def extract_images(entry) -> list[str]:
    """Collect up to MAX_IMAGES_PER_EMBED image URLs from a feedparser entry."""
    urls: list[str] = []
    seen: set[str] = set()

    def add(url):
        if url and url.startswith("http") and url not in seen:
            seen.add(url)
            urls.append(url)

    for thumb in entry.get("media_thumbnail", []) or []:
        add(thumb.get("url"))

    for enc in entry.get("links", []) or []:
        if enc.get("rel") == "enclosure" and str(enc.get("type", "")).startswith("image"):
            add(enc.get("href"))

    raw_content = entry.get("content", [{}])[0].get("value", "") if entry.get("content") else ""
    html = raw_content or entry.get("description", "")
    for src in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html):
        add(src)

    return urls[:MAX_IMAGES_PER_EMBED]


def entry_from_feedparser(e) -> Entry:
    summary = strip_html(e.get("description", "")) or "(no summary available)"
    return Entry(
        id=e.get("id") or e.get("link", ""),
        title=e.get("title", "Untitled"),
        link=e.get("link", ""),
        author=e.get("author", "") or "Unknown",
        published=e.get("published", ""),
        summary=summary,
        images=extract_images(e),
    )


def fetch_feed(feed: Feed, limit: int, timeout: int = 30) -> list[Entry]:
    """Download and parse one feed. Raises on network or parsing errors."""
    import feedparser
    import requests

    resp = requests.get(feed.url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Could not parse {feed.url}: {parsed.bozo_exception}")
    entries = list(parsed.entries)
    if feed.title_pattern:  # e.g. the News category also holds recruiting or announcement posts
        pattern = re.compile(feed.title_pattern, re.IGNORECASE)
        entries = [e for e in entries if pattern.search(e.get("title", ""))]
    return [entry_from_feedparser(e) for e in entries[:limit]]


_TOPIC_ID_RE = re.compile(r"/t/(?:[^/?#]+/)?(\d+)")


def _cooked_images(cooked: str) -> list[str]:
    from bs4 import BeautifulSoup

    urls: list[str] = []
    for img in BeautifulSoup(cooked or "", "html.parser").find_all("img"):
        classes = " ".join(img.get("class") or [])
        src = img.get("src") or ""
        if "emoji" in classes or "avatar" in classes or not src.startswith("http"):
            continue
        if src not in urls:
            urls.append(src)
    return urls[:MAX_IMAGES_PER_EMBED]


def _parse_polls(raw) -> list[Poll]:
    polls: list[Poll] = []
    for p in raw or []:
        if not isinstance(p, dict):
            continue
        options = []
        for o in p.get("options") or []:
            if not isinstance(o, dict):
                continue
            votes = o.get("votes")
            options.append(PollOption(
                label=html_to_text(o.get("html") or "") or "?",
                votes=int(votes) if isinstance(votes, (int, float)) else None))
        if not options:
            continue
        voters = p.get("voters")
        polls.append(Poll(
            title=html_to_text(p.get("title") or ""),
            status=str(p.get("status") or "open"),
            kind=str(p.get("type") or "regular"),
            voters=int(voters) if isinstance(voters, (int, float)) else 0,
            options=options))
    return polls


def fetch_topic(entry: Entry, timeout: int = 20) -> None:
    """Load the complete first post and its polls from the topic's Discourse JSON.

    Raises on network errors. Fields the forum does not provide stay untouched.
    """
    from urllib.parse import urlparse

    import requests

    parts = urlparse(entry.link)
    match = _TOPIC_ID_RE.search(parts.path)
    if not match or not (parts.hostname or "").endswith("warthunder.com"):
        raise ValueError("not a War Thunder forum topic link")
    url = f"{parts.scheme}://{parts.netloc}/t/{match.group(1)}.json"
    resp = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                        timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    posts = (data.get("post_stream") or {}).get("posts") or []
    if posts:
        first = posts[0]
        cooked = first.get("cooked") or ""
        text = html_to_text(cooked, entry.link)
        if text:
            entry.full_text = text
            entry.full_markup = html_to_markup(cooked, entry.link)
            entry.full_markdown = html_to_markdown(cooked, entry.link)
        if not entry.images:
            entry.images = _cooked_images(cooked)
        entry.polls = _parse_polls(first.get("polls"))
    entry.detail_loaded = True


def copy_detail(src: Entry, dst: Entry) -> None:
    """Carry already loaded details over to a freshly parsed copy of the same entry."""
    for name in ("full_text", "full_markup", "full_markdown", "polls", "detail_loaded"):
        setattr(dst, name, getattr(src, name))
    if src.images and not dst.images:
        dst.images = list(src.images)


def format_date(published: str) -> str:
    """RSS date -> local 'YYYY-MM-DD HH:MM' (falls back to the raw text)."""
    try:
        return parsedate_to_datetime(published).astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return published


# ---------------------------------------------------------------------------
# Discord embeds
# ---------------------------------------------------------------------------

def truncate(text: str, limit: int) -> str:
    """Trim text to fit Discord limits, cutting on a word boundary."""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


def embed_size(embed: dict) -> int:
    size = len(embed.get("title", "")) + len(embed.get("description", ""))
    for fld in embed.get("fields", []):
        size += len(fld.get("name", "")) + len(fld.get("value", ""))
    size += len(embed.get("footer", {}).get("text", ""))
    size += len(embed.get("author", {}).get("name", ""))
    return size


def _safe_markdown_cut(text: str) -> str:
    """Drop a trailing half-cut markdown link such as '[label](https://exa…'."""
    idx = text.rfind("[")
    if idx != -1 and idx > text.rfind(")"):
        return text[:idx].rstrip() + "…"
    return text


def build_embed(entry: Entry, feed: Feed) -> dict:
    limit = REPORT_DESCRIPTION_LIMIT if feed.key == "report" else DESCRIPTION_LIMIT
    fields = [{"name": "Status", "value": feed.tag, "inline": True}]
    for poll in entry.polls[:3]:
        fields.append({"name": truncate(poll.title or "Vote", 256),
                       "value": truncate(poll.summary(), 1024), "inline": False})
    embed = {
        "title": truncate(entry.title, TITLE_LIMIT),
        "url": entry.link,
        "description": _safe_markdown_cut(
            truncate(entry.full_markdown or entry.full_text or entry.summary, limit)),
        "color": feed.color,
        "fields": fields,
        "footer": {"text": truncate(f"By {entry.author} • {entry.published}", FOOTER_LIMIT)},
    }
    if entry.images:
        embed["image"] = {"url": entry.images[0]}
    if len(entry.images) > 1:
        embed["thumbnail"] = {"url": entry.images[1]}
    return embed


def pack_messages(embeds: list[dict]) -> list[list[dict]]:
    """Group embeds so each message stays under the 6000-char embed budget."""
    messages: list[list[dict]] = []
    current: list[dict] = []
    current_size = 0
    for emb in embeds:
        size = embed_size(emb)
        if current and current_size + size > DISCORD_TOTAL_EMBED_SIZE:
            messages.append(current)
            current, current_size = [], 0
        if size > DISCORD_TOTAL_EMBED_SIZE:
            emb["description"] = truncate(emb["description"], DISCORD_TOTAL_EMBED_SIZE - 300)
            size = embed_size(emb)
        current.append(emb)
        current_size += size
    if current:
        messages.append(current)
    return messages


def vote_button_row(url: str) -> list[dict]:
    """One action row holding a single link button (style 5 = link)."""
    return [{
        "type": 1,
        "components": [{
            "type": 2,
            "style": 5,
            "label": VOTE_BUTTON_LABEL,
            "emoji": {"name": VOTE_BUTTON_EMOJI},
            "url": url,
        }],
    }]


def build_message_groups(items: list[dict]) -> list[tuple[dict, list[str]]]:
    """
    items: [{"id": str, "embed": dict, "vote_url": str | None}, ...] in feed order.
    Returns [(message, ids of the entries it carries), ...].
    Embeds without a button are packed together; an embed with a vote button
    goes alone in its message (a button belongs to the message, not an embed).
    """
    groups: list[tuple[dict, list[str]]] = []
    plain: list[dict] = []
    plain_ids: list[str] = []

    def flush_plain():
        nonlocal plain, plain_ids
        pos = 0
        for batch in pack_messages(plain):   # keeps the order, each embed once
            groups.append(({"embeds": batch}, plain_ids[pos:pos + len(batch)]))
            pos += len(batch)
        plain, plain_ids = [], []

    for item in items:
        if item.get("vote_url"):
            flush_plain()
            groups.append(({
                "embeds": [item["embed"]],
                "components": vote_button_row(item["vote_url"]),
            }, [item.get("id", "")]))
        else:
            plain.append(item["embed"])
            plain_ids.append(item.get("id", ""))
    flush_plain()
    return groups


def build_messages(items: list[dict]) -> list[dict]:
    return [message for message, _ids in build_message_groups(items)]


def new_items(entries_by_feed: dict[str, list[Entry]], state: dict,
              limit: int) -> tuple[list[dict], list[str]]:
    """Unseen entries (max `limit` per feed) as Discord items + their ids."""
    items: list[dict] = []
    ids: list[str] = []
    queued: set[str] = set()   # the same topic must not go out twice in one run
    for feed in FEEDS:
        for entry in entries_by_feed.get(feed.key, [])[:limit]:
            if not entry.id or entry.id in state["seen"] or entry.id in queued:
                continue
            queued.add(entry.id)
            if feed.key in ("new", "report") and not entry.detail_loaded:
                try:
                    fetch_topic(entry)
                except Exception:
                    pass  # keep the RSS summary
            vote_url = entry.link if (feed.vote_button and entry.link.startswith("http")) else None
            items.append({"id": entry.id, "embed": build_embed(entry, feed), "vote_url": vote_url})
            ids.append(entry.id)
    return items, ids


def _with_components(url: str) -> str:
    """Non-application webhooks must opt in to send (link-button) components."""
    return url + ("&" if "?" in url else "?") + "with_components=true"


def _post(url: str, payload: dict):
    import requests

    resp = requests.post(url, json=payload, timeout=30)
    if resp.status_code == 429:  # rate limited: wait once, then retry
        try:
            wait = float(resp.json().get("retry_after", 1))
        except (ValueError, TypeError, AttributeError):
            wait = 1.0
        time.sleep(min(wait, 10))
        resp = requests.post(url, json=payload, timeout=30)
    return resp


def post_to_discord(webhook_url: str, items: list[dict], log=print, on_sent=None) -> bool:
    """Post the items; True when every message went through.

    ``on_sent(ids)`` is called right after each message that Discord accepted, so
    the caller can record those entries at once: when a later message fails, only
    the failed ones are retried next time instead of the whole batch.
    """
    ok = True
    components_ok = True  # flips to False if Discord rejects buttons
    for msg, ids in build_message_groups(items):
        payload = {"username": BOT_USERNAME, "embeds": msg["embeds"]}
        if "components" in msg and components_ok:
            payload["components"] = msg["components"]
            resp = _post(_with_components(webhook_url), payload)
            if resp.status_code == 400:
                log(f"[WARN] Discord rejected the vote button ({resp.text[:200]}). "
                    "Sending without buttons from now on.")
                components_ok = False
                payload.pop("components")
                resp = _post(webhook_url, payload)
        else:
            resp = _post(webhook_url, payload)
        if resp.status_code in (200, 204):
            if on_sent:
                on_sent([i for i in ids if i])
        else:
            log(f"[ERROR] Discord webhook returned {resp.status_code}: {resp.text[:300]}")
            ok = False
    return ok


def post_test_message(webhook_url: str) -> tuple[bool, str]:
    """Send a short test message. Returns (ok, status/exception text)."""
    try:
        resp = _post(webhook_url, {"username": BOT_USERNAME,
                                   "content": "WT-SkunkWorks: webhook test OK."})
    except Exception as exc:  # network errors
        return False, str(exc)
    return resp.status_code in (200, 204), str(resp.status_code)
