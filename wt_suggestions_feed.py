#!/usr/bin/env python3
"""Compatibility shim for existing cron/systemd jobs.

Behaves like the former standalone script: posts new entries to Discord.
Keeps using suggestions_seen.json next to this file if it already exists,
so already-posted topics are not reposted.
"""

import sys
from pathlib import Path

from wt_skunkworks.cli import main

if __name__ == "__main__":
    legacy_state = Path(__file__).parent / "suggestions_seen.json"
    extra = ["--state-file", str(legacy_state)] if legacy_state.exists() else []
    sys.exit(main(["--post", *extra, *sys.argv[1:]]))
