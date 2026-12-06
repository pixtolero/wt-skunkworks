"""Command line entry point.

    wt-skunkworks                 open the GUI
    wt-skunkworks --post          post new entries to Discord (cron friendly)
    wt-skunkworks --post --dry-run
    wt-skunkworks --version | --check-update
    wt-skunkworks --background    open hidden in the system tray (see Preferences)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, config, core, updates


def run_post(args: argparse.Namespace) -> int:
    settings = config.load_settings()
    state_file = Path(args.state_file) if args.state_file else config.state_path()
    limit = args.limit or settings.discord_limit

    if args.reset:
        with core.state_lock(state_file):
            core.save_state(state_file, {"seen": {}})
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

    # The state is read, used and saved under one lock: the GUI or another run must
    # not post the same entries in between.
    with core.state_lock(state_file):
        state = core.load_state(state_file)
        items, _ids = core.new_items(entries_by_feed, state, limit)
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

        sent: list[str] = []

        def record(ids: list[str]) -> None:   # saved after every accepted message
            sent.extend(ids)
            core.mark_seen(state, ids)
            core.save_state(state_file, state)

        ok = core.post_to_discord(webhook, items, on_sent=record)
    if ok:
        print(f"[OK] Posted {len(items)} embed(s) to Discord.")
        return 0
    print(f"[ERROR] {len(sent)} of {len(items)} embed(s) posted; the others will be retried next run.")
    return 1


def run_check_update() -> int:
    try:
        res = updates.check_for_update()
    except RuntimeError as exc:
        print(f"Update check failed: {exc}", file=sys.stderr)
        return 1
    if res["newer"]:
        print(f"New version available: {res['latest']} (installed: {res['current']})\n{res['url']}")
    else:
        print(f"Up to date ({res['current']}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wt-skunkworks",
                                     description="War Thunder suggestion feeds: GUI and Discord poster")
    parser.add_argument("--version", action="version", version=f"wt-skunkworks {__version__}")
    parser.add_argument("--check-update", action="store_true",
                        help="check GitHub for a newer release and exit (only runs on request)")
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
