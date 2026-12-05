"""Check whether a newer release of the application is published (no GUI dependency).

The latest published release is read from the GitHub API. Drafts and
pre-releases are ignored by that endpoint. Nothing is downloaded or installed:
the user is pointed to the release page.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import requests

from . import __version__

REPO = "pixtolero/wt-skunkworks"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
USER_AGENT = f"WTSkunkWorks/{__version__}"

_VERSION_RE = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$")


@dataclass(frozen=True)
class Release:
    version: str   # without the leading "v"
    url: str       # release page
    notes: str = ""


def parse_version(text: str) -> tuple | None:
    """Sortable key for "1.2.3", "v1.2" or "1.2.3-rc1"; None when not a version.

    A pre-release ("-rc1") sorts before the final version, as in semver.
    """
    match = _VERSION_RE.match((text or "").strip())
    if not match:
        return None
    major, minor, patch, pre = match.groups()
    numbers = (int(major), int(minor or 0), int(patch or 0))
    if pre is None:
        return numbers + (1,)
    # Numeric identifiers compare as numbers and sort before text identifiers.
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
    return numbers + (0, parts)


def is_newer(candidate: str, current: str = __version__) -> bool:
    new, old = parse_version(candidate), parse_version(current)
    return new is not None and old is not None and new > old


def check_for_update(current: str = __version__, timeout: int = 10) -> Release | None:
    """Return the latest release if it is newer than ``current``, else None.

    Raises ``requests.RequestException`` when GitHub cannot be reached. A
    repository without any published release counts as "no update".
    """
    resp = requests.get(LATEST_URL, timeout=timeout, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    })
    if resp.status_code == 404:   # no release published yet
        return None
    resp.raise_for_status()
    data = resp.json()
    tag = str(data.get("tag_name") or "")
    if not is_newer(tag, current):
        return None
    url = str(data.get("html_url") or f"https://github.com/{REPO}/releases")
    if not url.startswith("https://"):
        url = f"https://github.com/{REPO}/releases"
    return Release(version=tag.lstrip("v"), url=url, notes=str(data.get("body") or ""))
