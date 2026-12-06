"""Start the application at login through an XDG autostart entry (no GUI dependency).

The entry lives in ``~/.config/autostart`` (or ``$XDG_CONFIG_HOME/autostart``)
and starts the app with ``--background``: the window stays hidden in the tray
when the tray is available.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_ID = "io.github.pixtolero.WTSkunkWorks"
APP_TITLE = "WT SkunkWorks"


def autostart_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart" / f"{APP_ID}.desktop"


def _quote(arg: str) -> str:
    """Quote one argument of an Exec= line (Desktop Entry spec, then key-file escaping)."""
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`%'):
        return arg
    arg = arg.replace("%", "%%")
    for char in '\\"`$':
        arg = arg.replace(char, "\\" + char)
    quoted = f'"{arg}"'
    return quoted.replace("\\", "\\\\")   # backslashes are escaped again in the file itself


def exec_command() -> list[str]:
    """Command line that starts this very installation of the app in the background."""
    package_parent = Path(__file__).resolve().parent.parent
    command = [sys.executable or "python3", "-m", "wt_skunkworks", "--background"]
    in_site_packages = any(part in ("site-packages", "dist-packages") for part in package_parent.parts)
    if in_site_packages:
        return command
    # Installed by install.sh or run from a checkout: the package is not on the default path.
    return ["env", f"PYTHONPATH={package_parent}"] + command


def entry_text() -> str:
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_TITLE}",
        "Comment=Start WT SkunkWorks in the system tray",
        "Exec=" + " ".join(_quote(a) for a in exec_command()),
        f"Icon={APP_ID}",
        "Terminal=false",
        "X-GNOME-Autostart-enabled=true",
        "",
    ])


def is_enabled() -> bool:
    return autostart_path().is_file()


def set_enabled(enabled: bool) -> None:
    path = autostart_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(entry_text(), encoding="utf-8")
        os.replace(tmp, path)
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
