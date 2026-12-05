"""Command line entry point.

    wt-skunkworks                 open the GUI
    wt-skunkworks --post          post new entries to Discord (cron friendly)
    wt-skunkworks --post --dry-run
    wt-skunkworks --check-update  look for a newer release
    wt-skunkworks --background    open hidden in the system tray (see Preferences)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__, config, core, update


def run_post(args: argparse.Namespace) -> int:
    settings = config.load_settings()
    state_file = Path(args.state_file) if args.state_file else config.state_path()
    limit = args.limit or settings.discord_limit

    state = core.load_state(state_file)
    if args.reset:
        state = {"seen": {}}
        core.save_state(state_file, state)
        print("[INFO] State reset.")

    webhook = config.resolve_webhook(settings)
    if not webhook and not args.dry_run:
        print(f"[ERROR] No valid Discord webhook. Set {config.WEBHOOK_ENV_VAR}, "
              "or enter it in the app's preferences.")
        return 2

    entries_by_feed: dict[str, list[core.Entry]] = {}
    for feed in core.FEEDS:
        print(f"[INFO] Fetching feed ({feed.tag}): {feed.url}")
        try:
            entries_by_feed[feed.key] = core.fetch_feed(feed, limit)
        except Exception as exc:
            print(f"[ERROR] Failed to fetch {feed.url}: {exc}")

    items, ids = core.new_items(entries_by_feed, state, limit)
    if not items:
        print("[INFO] Nothing new to post.")
        return 0

    if args.dry_run:
        for i, msg in enumerate(core.build_messages(items), 1):
            batch = msg["embeds"]
            size = sum(core.embed_size(e) for e in batch)
            print(f"--- Message {i}: {len(batch)} embed(s), ~{size} chars ---")
            for emb in batch:
                print(json.dumps(emb, indent=2, ensure_ascii=False))
            if "components" in msg:
                print("[button] " + json.dumps(msg["components"], indent=2, ensure_ascii=False))
        return 0

    if core.post_to_discord(webhook, items):
        core.mark_seen(state, ids)
        core.save_state(state_file, state)
        print(f"[OK] Posted {len(items)} embed(s) to Discord.")
        return 0
    return 1


def run_check_update() -> int:
    """Exit status: 0 up to date, 10 update available, 1 check failed."""
    try:
        release = update.check_for_update()
    except Exception as exc:
        print(f"[ERROR] Could not check for updates: {exc}")
        return 1
    if release is None:
        print(f"[OK] WT-SkunkWorks {__version__} is up to date.")
        return 0
    print(f"[UPDATE] Version {release.version} is available (you have {__version__}): {release.url}")
    return 10


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wt-skunkworks",
                                     description="War Thunder suggestion feeds: GUI and Discord poster")
    parser.add_argument("--post", action="store_true",
                        help="post new entries to Discord instead of opening the GUI")
    parser.add_argument("--dry-run", action="store_true",
                        help="with --post: print the embeds instead of sending them")
    parser.add_argument("--limit", type=int, default=0,
                        help="max new entries per feed per run (default: from settings, 5)")
    parser.add_argument("--reset", action="store_true",
                        help="with --post: forget seen topics (repost everything)")
    parser.add_argument("--background", action="store_true",
                        help="start hidden in the system tray when it is available and enabled in the preferences")
    parser.add_argument("--check-update", action="store_true",
                        help="check whether a newer release is published (exit status 10 if so)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--state-file", help="path of the seen-topics JSON file")
    args = parser.parse_args(argv)

    if args.check_update:
        return run_check_update()
    if args.post or args.dry_run or args.reset:
        return run_post(args)

    try:
        from .gui import run
    except (ImportError, ValueError) as exc:
        print(f"[ERROR] GTK4/libadwaita Python bindings not available: {exc}\n"
              "Install PyGObject, GTK 4 and libadwaita (see README), "
              "or use --post for the Discord mode.")
        return 1
    return run(background=args.background)
