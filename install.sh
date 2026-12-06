#!/usr/bin/env bash
# WT-SkunkWorks installer for Linux.
#
# Supports Debian/Ubuntu (apt), Fedora/RHEL (dnf), Arch (pacman) and
# openSUSE (zypper), and their derivatives. Run it from a checkout of the repo.
#
#   ./install.sh                 install for the current user (~/.local)
#   sudo ./install.sh --system   install for all users (/usr/local)
#   ./install.sh --uninstall     remove what this script installed
#
# Run ./install.sh --help for all options.

set -euo pipefail

APP_ID="io.github.pixtolero.WTSkunkWorks"
APP_NAME="wt-skunkworks"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ORIG_ARGS=("$@")   # kept for the sudo re-exec below
MODE="install"
PREFIX="$HOME/.local"
INSTALL_DEPS=1
ASSUME_YES=0
SYSTEM=0

usage() {
    cat <<EOF
Usage: ./install.sh [options]

  --system        Install for all users in /usr/local (needs root; sudo is used if needed)
  --prefix DIR    Install under DIR instead of ~/.local (DIR/bin, DIR/lib, DIR/share)
  --no-deps       Do not try to install missing dependencies with the package manager
  -y, --yes       Do not ask for confirmation when installing dependencies
  --uninstall     Remove the application (your settings are kept)
  -h, --help      Show this help

The application needs Python 3.10+, GTK 4, libadwaita 1.4+ and the Python
modules feedparser, requests and beautifulsoup4.
EOF
}

die() { echo "Error: $*" >&2; exit 1; }
info() { echo "==> $*"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --system) SYSTEM=1; PREFIX="/usr/local" ;;
        --prefix) [ $# -ge 2 ] || die "--prefix needs a directory"; PREFIX="$2"; shift ;;
        --no-deps) INSTALL_DEPS=0 ;;
        -y|--yes) ASSUME_YES=1 ;;
        --uninstall) MODE="uninstall" ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown option: $1" ;;
    esac
    shift
done

BIN_DIR="$PREFIX/bin"
LIB_DIR="$PREFIX/lib/$APP_NAME"       # not share/: that name is used for the user's data
SHARE_DIR="$PREFIX/share"
DESKTOP_FILE="$SHARE_DIR/applications/$APP_ID.desktop"
LAUNCHER="$BIN_DIR/$APP_NAME"

# --- privileges -----------------------------------------------------------------
SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    if [ "$SYSTEM" -eq 1 ]; then
        command -v sudo >/dev/null 2>&1 || die "--system needs root: run this script as root or install sudo"
        info "Re-running with sudo for the system-wide install"
        exec sudo -E bash "$0" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"}
    fi
    command -v sudo >/dev/null 2>&1 && SUDO="sudo"
fi

# --- refresh desktop caches -----------------------------------------------------------
refresh_caches() {
    command -v update-desktop-database >/dev/null 2>&1 \
        && update-desktop-database -q "$SHARE_DIR/applications" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 \
        && gtk-update-icon-cache -q -t -f "$SHARE_DIR/icons/hicolor" 2>/dev/null || true
}

# --- uninstall ---------------------------------------------------------------------------
if [ "$MODE" = "uninstall" ]; then
    info "Removing WT-SkunkWorks from $PREFIX"
    rm -f "$LAUNCHER" "$DESKTOP_FILE"
    rm -rf "$LIB_DIR"
    rm -f "$SHARE_DIR"/icons/hicolor/*/apps/"$APP_ID".png \
          "$SHARE_DIR"/icons/hicolor/*/apps/"$APP_ID"-symbolic.svg
    # The "start at login" entry made by the app's preferences would point to nothing.
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$APP_ID.desktop"
    refresh_caches
    echo "Done. Your settings and history were kept:"
    echo "  ~/.config/$APP_NAME  ~/.local/share/$APP_NAME"
    exit 0
fi

# --- sanity check of the source tree -----------------------------------------------------
[ -f "$SRC_DIR/wt_skunkworks/__init__.py" ] \
    || die "run this script from the root of the repository (wt_skunkworks/ not found)"
[ -f "$SRC_DIR/data/$APP_ID.desktop" ] || die "data/$APP_ID.desktop not found"

# --- dependencies ----------------------------------------------------------------------------
deps_ok() {
    command -v python3 >/dev/null 2>&1 || return 1
    python3 - >/dev/null 2>&1 <<'PY'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw
import feedparser, requests, bs4
PY
}

adwaita_ok() {
    python3 - >/dev/null 2>&1 <<'PY'
import gi
gi.require_version("Adw", "1")
from gi.repository import Adw
raise SystemExit(0 if (Adw.get_major_version(), Adw.get_minor_version()) >= (1, 4) else 1)
PY
}

detect_package_manager() {
    PM=""
    # shellcheck disable=SC1091
    [ -r /etc/os-release ] && . /etc/os-release
    for id in ${ID:-} ${ID_LIKE:-}; do
        case "$id" in
            debian|ubuntu) PM="apt" ;;
            fedora|rhel|centos) PM="dnf" ;;
            arch) PM="pacman" ;;
            suse|opensuse*|sles) PM="zypper" ;;
        esac
        [ -n "$PM" ] && break
    done
    if [ -z "$PM" ]; then
        for candidate in apt-get dnf pacman zypper; do
            if command -v "$candidate" >/dev/null 2>&1; then
                PM="${candidate/apt-get/apt}"
                break
            fi
        done
    fi
}

install_dependencies() {
    detect_package_manager
    [ -n "$PM" ] || die "unsupported distribution: install Python 3.10+, GTK 4, libadwaita 1.4+, PyGObject, feedparser, requests and beautifulsoup4, then re-run with --no-deps"
    [ "$(id -u)" -eq 0 ] || [ -n "$SUDO" ] || die "root rights are needed to install packages: install sudo, or install the dependencies yourself and use --no-deps"

    local yes_flag=""
    case "$PM" in
        apt)
            [ "$ASSUME_YES" -eq 1 ] && yes_flag="-y"
            info "Installing dependencies with apt"
            $SUDO apt-get update
            # shellcheck disable=SC2086
            $SUDO apt-get install $yes_flag python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 \
                python3-feedparser python3-requests python3-bs4
            ;;
        dnf)
            [ "$ASSUME_YES" -eq 1 ] && yes_flag="-y"
            info "Installing dependencies with dnf"
            # shellcheck disable=SC2086
            $SUDO dnf install $yes_flag python3 python3-gobject gtk4 libadwaita \
                python3-feedparser python3-requests python3-beautifulsoup4
            ;;
        pacman)
            [ "$ASSUME_YES" -eq 1 ] && yes_flag="--noconfirm"
            info "Installing dependencies with pacman"
            # shellcheck disable=SC2086
            $SUDO pacman -S --needed $yes_flag python python-gobject gtk4 libadwaita \
                python-feedparser python-requests python-beautifulsoup4
            ;;
        zypper)
            [ "$ASSUME_YES" -eq 1 ] && yes_flag="-n"
            info "Installing dependencies with zypper"
            # shellcheck disable=SC2086
            $SUDO zypper $yes_flag install python3 python3-gobject typelib-1_0-Gtk-4_0 \
                typelib-1_0-Adw-1 python3-feedparser python3-requests python3-beautifulsoup4
            ;;
    esac
}

if [ "$INSTALL_DEPS" -eq 1 ]; then
    if deps_ok; then
        info "Dependencies already installed"
    else
        install_dependencies
    fi
fi

if deps_ok; then
    adwaita_ok || echo "Warning: libadwaita older than 1.4 detected. The app needs 1.4 or newer (Ubuntu 23.10+, Debian 13+, Fedora 39+, openSUSE Tumbleweed, Arch)." >&2
else
    echo "Warning: some dependencies are still missing; the app will not start until they are installed." >&2
fi

# --- install the application -------------------------------------------------------------------
info "Installing to $PREFIX"
mkdir -p "$BIN_DIR" "$SHARE_DIR/applications" "$SHARE_DIR/icons/hicolor"

rm -rf "$LIB_DIR"
mkdir -p "$LIB_DIR"
cp -r "$SRC_DIR/wt_skunkworks" "$LIB_DIR/"
find "$LIB_DIR" -name __pycache__ -prune -exec rm -rf {} +
[ -f "$SRC_DIR/LICENSE" ] && cp "$SRC_DIR/LICENSE" "$LIB_DIR/"

cat > "$LAUNCHER" <<EOF
#!/bin/sh
# Generated by install.sh
exec env PYTHONPATH="$LIB_DIR\${PYTHONPATH:+:\$PYTHONPATH}" python3 -m wt_skunkworks "\$@"
EOF
chmod 755 "$LAUNCHER"

if [ -d "$SRC_DIR/data/icons/hicolor" ]; then
    cp -r "$SRC_DIR/data/icons/hicolor/." "$SHARE_DIR/icons/hicolor/"
fi

# The launcher is referenced by absolute path so the menu entry works even if
# $PREFIX/bin is not in the session's PATH.
sed "s|^Exec=.*|Exec=\"$LAUNCHER\"|" "$SRC_DIR/data/$APP_ID.desktop" > "$DESKTOP_FILE"
chmod 644 "$DESKTOP_FILE"

refresh_caches

echo
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC_DIR/wt_skunkworks/__init__.py" | head -n 1)"
echo "WT-SkunkWorks ${VERSION:-} is installed."
echo "  Launch it from your applications menu, or run: $LAUNCHER"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo "  Note: $BIN_DIR is not in your PATH; add it to run 'wt-skunkworks' from a terminal." ;;
esac
echo "  Uninstall with: ./install.sh --uninstall$([ "$PREFIX" != "$HOME/.local" ] && echo " --prefix $PREFIX")"
