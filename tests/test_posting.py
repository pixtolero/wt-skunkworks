"""Entries must never be posted to Discord twice."""

import argparse
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wt_skunkworks import cli, core  # noqa: E402

WEBHOOK = "https://discord.com/api/webhooks/123/abc"


def entry(entry_id, feed_title="t"):
    return core.Entry(id=entry_id, title=feed_title + entry_id, link=f"https://forum.example/t/{entry_id}",
                      author="a", published="", summary="s", detail_loaded=True)


class Discord:
    """Stands in for requests.post: records the posted titles, answers with a script of codes."""

    def __init__(self, codes=None, delay=0.0):
        self.codes = list(codes or [])
        self.delay = delay
        self.posted = []          # titles of the accepted messages
        self.lock = threading.Lock()

    def __call__(self, url, payload):
        time.sleep(self.delay)
        with self.lock:
            code = self.codes.pop(0) if self.codes else 204
            if code in (200, 204):
                self.posted += [e["title"] for e in payload["embeds"]]
        return SimpleNamespace(status_code=code, text="", json=lambda: {})


class PostingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state_file = Path(tmp.name) / "seen.json"
        self.feeds = {}
        self.discord = Discord()
        # Patched once here, not inside run_post: that one runs in several threads at once.
        for target, name, value in (
                (core, "_post", lambda url, payload: self.discord(url, payload)),
                (core, "fetch_feed", lambda feed, limit: self.feeds.get(feed.key, [])),
                (cli.config, "resolve_webhook", lambda s: WEBHOOK),
                (cli.config, "load_settings", lambda: cli.config.Settings())):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_post(self, feeds, discord, **overrides):
        self.feeds, self.discord = feeds, discord
        options = {"state_file": str(self.state_file), "limit": 10, "reset": False, "dry_run": False}
        return cli.run_post(argparse.Namespace(**{**options, **overrides}))

    def test_second_run_posts_nothing(self):
        feeds = {"passed": [entry("1"), entry("2")]}
        first, second = Discord(), Discord()
        self.assertEqual(self.run_post(feeds, first), 0)
        self.assertEqual(len(first.posted), 2)
        self.assertEqual(self.run_post(feeds, second), 0)
        self.assertEqual(second.posted, [])

    def test_failed_message_does_not_repost_the_others(self):
        # Three separate messages (vote buttons): the second one fails.
        feeds = {"new": [entry("1"), entry("2"), entry("3")]}
        first = Discord(codes=[204, 500, 204])
        self.assertEqual(self.run_post(feeds, first), 1)
        self.assertEqual(first.posted, ["t1", "t3"])
        retry = Discord()
        self.assertEqual(self.run_post(feeds, retry), 0)
        self.assertEqual(retry.posted, ["t2"])      # only the one that failed
        self.assertEqual(core.load_state(self.state_file)["seen"].keys(), {"1", "2", "3"})

    def test_failed_batch_of_plain_embeds_is_retried_whole(self):
        feeds = {"passed": [entry("1"), entry("2")]}        # packed in one message
        self.assertEqual(self.run_post(feeds, Discord(codes=[500])), 1)
        retry = Discord()
        self.assertEqual(self.run_post(feeds, retry), 0)
        self.assertEqual(retry.posted, ["t1", "t2"])

    def test_same_topic_in_two_feeds_goes_out_once(self):
        items, ids = core.new_items({"new": [entry("7")], "passed": [entry("7")]},
                                    {"seen": {}}, 10)
        self.assertEqual((len(items), ids), (1, ["7"]))

    def test_message_groups_carry_their_ids(self):
        embeds = [{"title": str(i), "description": "d"} for i in range(4)]
        items = [{"id": "a", "embed": embeds[0]},
                 {"id": "b", "embed": embeds[1], "vote_url": "https://x/b"},
                 {"id": "c", "embed": embeds[2]}, {"id": "d", "embed": embeds[3]}]
        groups = core.build_message_groups(items)
        self.assertEqual([ids for _m, ids in groups], [["a"], ["b"], ["c", "d"]])
        self.assertEqual(core.build_messages(items), [m for m, _ in groups])

    def test_two_runs_at_once_post_once(self):
        feeds = {"passed": [entry("1")]}
        discord = Discord(delay=0.3)
        results = []

        def run():
            results.append(self.run_post(feeds, discord))
        threads = [threading.Thread(target=run) for _ in range(3)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(results, [0, 0, 0])
        self.assertEqual(discord.posted, ["t1"])

    def test_state_is_written_atomically(self):
        core.save_state(self.state_file, {"seen": {"1": "x"}})
        with mock.patch.object(Path, "write_text", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                core.save_state(self.state_file, {"seen": {"1": "x", "2": "y"}})
        self.assertEqual(core.load_state(self.state_file), {"seen": {"1": "x"}})   # untouched
        core.save_state(self.state_file, {"seen": {"1": "x", "2": "y"}})
        self.assertEqual([p.name for p in self.state_file.parent.iterdir() if p.suffix == ".tmp"], [])

    def test_dry_run_marks_nothing(self):
        feeds = {"passed": [entry("1")]}
        dry = Discord()
        self.assertEqual(self.run_post(feeds, dry, dry_run=True), 0)
        self.assertEqual(dry.posted, [])
        real = Discord()
        self.assertEqual(self.run_post(feeds, real), 0)
        self.assertEqual(real.posted, ["t1"])


if __name__ == "__main__":
    unittest.main()
