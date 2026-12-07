"""Which entries were read, and which were already announced by a notification.

No GUI dependency. The state lives in ``read.json`` next to the history of posted
entries; it is only used by the GUI (the Discord history in ``seen.json`` is a
separate thing).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

KEEP_DAYS = 400   # entries older than this have left the feeds long ago


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ReadState:
    def __init__(self, path: Path):
        self.path = path
        self.read: dict[str, str] = {}
        self.notified: dict[str, str] = {}
        # Feeds whose first load is done: the entries that exist at that moment are not
        # announced (a fresh install must not produce a burst of notifications).
        self.baselined: set[str] = set()
        self._load()

    # -- persistence -------------------------------------------------------------------
    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for name in ("read", "notified"):
            value = data.get(name)
            if isinstance(value, dict):
                setattr(self, name, {str(k): str(v) for k, v in value.items()})
        baselined = data.get("baselined")
        if isinstance(baselined, list):
            self.baselined = {str(k) for k in baselined}
        cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
        for name in ("read", "notified"):
            mapping = getattr(self, name)
            setattr(self, name, {k: v for k, v in mapping.items() if v >= cutoff})

    def save(self) -> None:
        """Atomic write; a failure is reported but never raised (it is only a convenience)."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps({"read": self.read, "notified": self.notified,
                                       "baselined": sorted(self.baselined)}, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            print(f"[WARN] Could not save {self.path}: {exc}")

    # -- read / unread --------------------------------------------------------------------
    def is_read(self, entry_id: str) -> bool:
        return entry_id in self.read

    def mark_read(self, ids) -> bool:
        """Returns True when something changed."""
        now, changed = _now(), False
        for entry_id in ids:
            if entry_id and entry_id not in self.read:
                self.read[entry_id] = now
                changed = True
        return changed

    def mark_unread(self, ids) -> bool:
        changed = False
        for entry_id in ids:
            if self.read.pop(entry_id, None) is not None:
                changed = True
        return changed

    # -- notifications ----------------------------------------------------------------------
    def is_notified(self, entry_id: str) -> bool:
        return entry_id in self.notified

    def mark_notified(self, ids) -> None:
        now = _now()
        for entry_id in ids:
            if entry_id:
                self.notified.setdefault(entry_id, now)


def plan_notifications(entries_by_feed: dict, feed_keys: list[str], state: ReadState, *,
                       enabled: bool, quiet: bool) -> list[tuple[str, object]]:
    """Entries to announce now, as [(feed key, entry), ...].

    Every unread entry that was not announced yet is recorded as announced, even when
    nothing is shown (first load of a feed, notifications off, or ``quiet``: the user is
    looking at the window), so it is never announced later. A feed that failed to load
    is left alone until it loads. The caller saves the state.
    """
    pending: list[tuple[str, object]] = []
    queued: set[str] = set()
    for key in feed_keys:
        entries = entries_by_feed.get(key)
        if not entries:
            continue
        first_load = key not in state.baselined
        state.baselined.add(key)
        for entry in entries:
            if (not entry.id or entry.id in queued or state.is_read(entry.id)
                    or state.is_notified(entry.id)):
                continue
            queued.add(entry.id)
            state.mark_notified([entry.id])
            if enabled and not quiet and not first_load:
                pending.append((key, entry))
    return pending
