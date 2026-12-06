"""User settings (webhook, language, limits) and standard file locations."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR_NAME = "wt-skunkworks"
WEBHOOK_ENV_VAR = "WT_SUGGESTIONS_WEBHOOK_URL"
SUPPORTED_LANGUAGES = ["en", "fr", "ru", "es", "de", "it"]

_WEBHOOK_RE = re.compile(
    r"^https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+(?:\?.*)?$"
)


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_DIR_NAME


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_DIR_NAME


def settings_path() -> Path:
    return config_dir() / "settings.json"


def state_path() -> Path:
    return data_dir() / "seen.json"


def read_state_path() -> Path:
    return data_dir() / "read.json"


def is_discord_webhook(url: str) -> bool:
    return bool(_WEBHOOK_RE.match((url or "").strip()))


def detect_language() -> str:
    lang = (os.environ.get("LC_ALL") or os.environ.get("LANG") or "en")[:2].lower()
    return lang if lang in SUPPORTED_LANGUAGES else "en"


@dataclass
class Settings:
    webhook_url: str = ""
    language: str = ""
    display_limit: int = 20   # entries shown per feed in the GUI
    discord_limit: int = 5    # max entries posted per feed and run
    run_in_background: bool = False  # tray icon, closing the window keeps the app running
    notifications: bool = True       # desktop notification when new entries appear
    refresh_minutes: int = 30        # automatic refresh interval, 0 = off


def _clamp(value, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def load_settings() -> Settings:
    settings = Settings()
    path = settings_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
        if isinstance(data, dict):
            if isinstance(data.get("webhook_url"), str):
                settings.webhook_url = data["webhook_url"].strip()
            if isinstance(data.get("language"), str):
                settings.language = data["language"]
            settings.display_limit = _clamp(data.get("display_limit"), 5, 50, settings.display_limit)
            settings.discord_limit = _clamp(data.get("discord_limit"), 1, 10, settings.discord_limit)
            if isinstance(data.get("run_in_background"), bool):
                settings.run_in_background = data["run_in_background"]
            if isinstance(data.get("notifications"), bool):
                settings.notifications = data["notifications"]
            settings.refresh_minutes = _clamp(data.get("refresh_minutes"), 0, 240, settings.refresh_minutes)
    if settings.language not in SUPPORTED_LANGUAGES:
        settings.language = detect_language()
    return settings


def save_settings(settings: Settings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # The webhook URL is a secret: keep the file private to the user.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(asdict(settings), fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def resolve_webhook(settings: Settings) -> str:
    """Webhook URL from the environment, then the settings, then a local .env.

    Returns an empty string when nothing valid is configured.
    """
    candidates = [os.environ.get(WEBHOOK_ENV_VAR, ""), settings.webhook_url]
    env_file = Path.cwd() / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith(WEBHOOK_ENV_VAR + "="):
                    candidates.append(line.split("=", 1)[1].strip().strip('"').strip("'"))
        except OSError:
            pass
    for url in candidates:
        url = (url or "").strip()
        if is_discord_webhook(url):
            return url
    return ""
