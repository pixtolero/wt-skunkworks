"""Check GitHub for a newer release (no GUI dependency, standard library only).

Only runs when the user asks for it (--check-update or the menu entry).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Callable

from . import __version__

RELEASES_API = "https://api.github.com/repos/pixtolero/wt-skunkworks/releases/latest"
RELEASES_PAGE = "https://github.com/pixtolero/wt-skunkworks/releases"

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")


def version_key(version: str) -> tuple:
    """Sort key for 'X.Y.Z[-pre]' (a leading 'v' is accepted); a release sorts after its pre-releases."""
    m = _VERSION_RE.match(str(version).strip())
    if not m:
        raise ValueError(f"invalid version: {version!r}")
    pre = m.group(4)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 1 if pre is None else 0, pre or "")


def _fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={
        "User-Agent": f"WTSkunkWorks/{__version__}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_for_update(current: str | None = None,
                     fetch: Callable[[str], dict] | None = None) -> dict:
    """Return {"current", "latest", "url", "newer"} for the latest GitHub release.

    Raises RuntimeError when the check cannot be completed (offline, rate limit,
    no release yet, unexpected answer). `fetch` (url -> dict) is injectable for tests.
    """
    current = current or __version__
    try:
        data = (fetch or _fetch)(RELEASES_API)
        latest = str(data["tag_name"]).lstrip("v")
        newer = version_key(latest) > version_key(current)
        url = data.get("html_url") or RELEASES_PAGE
    except urllib.error.HTTPError as exc:
        raise RuntimeError("no published release found" if exc.code == 404 else str(exc)) from exc
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc
    return {"current": current, "latest": latest, "url": url, "newer": newer}
