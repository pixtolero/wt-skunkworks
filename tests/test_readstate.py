"""Read / unread state and the decision of which entries to announce."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wt_skunkworks import config, readstate  # noqa: E402

KEYS = ["new", "passed", "implemented", "report"]


def e(entry_id):
    return SimpleNamespace(id=entry_id, title="t" + entry_id)


class ReadStateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sub" / "read.json"

    def test_read_unread_and_persistence(self):
        s = readstate.ReadState(self.path)
        self.assertFalse(s.is_read("1"))
        self.assertTrue(s.mark_read(["1", "2", ""]))
        self.assertFalse(s.mark_read(["1"]))            # nothing changed
        s.save()
        again = readstate.ReadState(self.path)
        self.assertTrue(again.is_read("1") and again.is_read("2"))
        self.assertTrue(again.mark_unread(["1"]))
        self.assertFalse(again.mark_unread(["1", "nope"]))
        again.save()
        self.assertFalse(readstate.ReadState(self.path).is_read("1"))

    def test_unreadable_files_start_empty(self):
        self.path.parent.mkdir(parents=True)
        for text in ("not json", "[]", '{"read": 3, "notified": "x"}'):
            self.path.write_text(text)
            s = readstate.ReadState(self.path)
            self.assertEqual((s.read, s.notified, s.baselined), ({}, {}, set()))

    def test_old_entries_are_forgotten(self):
        old = (datetime.now(timezone.utc) - timedelta(days=readstate.KEEP_DAYS + 5)).isoformat()
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"read": {"old": old, "new": readstate._now()},
                                         "notified": {"old": old}}))
        s = readstate.ReadState(self.path)
        self.assertEqual(list(s.read), ["new"])
        self.assertEqual(s.notified, {})

    def test_save_failure_is_not_fatal(self):
        self.path.parent.mkdir(parents=True)
        self.path.parent.chmod(0o500)
        self.addCleanup(self.path.parent.chmod, 0o700)
        readstate.ReadState(self.path).save()           # must not raise


class PlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = readstate.ReadState(Path(tmp.name) / "read.json")

    def plan(self, feeds, **kw):
        options = {"enabled": True, "quiet": False, **kw}
        return readstate.plan_notifications(feeds, KEYS, self.state, **options)

    def test_first_load_of_a_feed_is_silent(self):
        feeds = {"new": [e("1"), e("2")]}
        self.assertEqual(self.plan(feeds), [])
        self.assertEqual(self.plan(feeds), [])          # and still nothing afterwards
        feeds["new"].insert(0, e("3"))
        self.assertEqual([x.id for _k, x in self.plan(feeds)], ["3"])
        self.assertEqual(self.plan(feeds), [])          # announced only once

    def test_a_feed_that_failed_is_baselined_when_it_finally_loads(self):
        self.assertEqual(self.plan({"new": [e("1")], "passed": []}), [])
        self.assertEqual(self.plan({"new": [e("1")], "passed": [e("9"), e("8")]}), [])
        self.assertEqual(self.state.baselined, {"new", "passed"})
        self.assertEqual(self.plan({}), [])             # all feeds failed: nothing happens

    def test_read_entries_are_not_announced(self):
        self.plan({"new": [e("1")]})
        self.state.mark_read(["2"])
        self.assertEqual(self.plan({"new": [e("2"), e("1")]}), [])

    def test_disabled_or_quiet_never_announces_later(self):
        self.plan({"new": [e("1")]})
        self.assertEqual(self.plan({"new": [e("2"), e("1")]}, enabled=False), [])
        self.assertEqual(self.plan({"new": [e("3"), e("2"), e("1")]}, quiet=True), [])
        self.assertEqual(self.plan({"new": [e("3"), e("2"), e("1")]}), [])
        self.assertEqual({"1", "2", "3"} - set(self.state.notified), set())

    def test_order_follows_the_feeds_and_duplicates_collapse(self):
        self.plan({"new": [e("0")], "passed": [e("0")], "report": [e("0")]})
        picks = self.plan({"report": [e("r")], "new": [e("a"), e("0")],
                           "passed": [e("a"), e("p"), e("0")]})
        self.assertEqual([(k, x.id) for k, x in picks], [("new", "a"), ("passed", "p"), ("report", "r")])

    def test_state_round_trip_keeps_the_baseline(self):
        self.plan({"new": [e("1")]})
        self.state.save()
        again = readstate.ReadState(self.state.path)
        self.assertEqual([x.id for _k, x in readstate.plan_notifications(
            {"new": [e("2"), e("1")]}, KEYS, again, enabled=True, quiet=False)], ["2"])


class SettingsTests(unittest.TestCase):
    def test_new_settings_load_and_are_clamped(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("XDG_CONFIG_HOME")
            os.environ["XDG_CONFIG_HOME"] = tmp
            try:
                s = config.load_settings()
                self.assertEqual((s.notifications, s.refresh_minutes), (True, 30))
                config.settings_path().parent.mkdir(parents=True, exist_ok=True)
                config.settings_path().write_text(json.dumps(
                    {"notifications": False, "refresh_minutes": 9999}))
                s = config.load_settings()
                self.assertEqual((s.notifications, s.refresh_minutes), (False, 240))
                config.settings_path().write_text(json.dumps(
                    {"notifications": "no", "refresh_minutes": "x"}))
                s = config.load_settings()
                self.assertEqual((s.notifications, s.refresh_minutes), (True, 30))
            finally:
                if old is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = old


if __name__ == "__main__":
    unittest.main()
