import subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wt_skunkworks import __version__, updates  # noqa: E402


def fake(tag):
    return lambda url: {"tag_name": tag, "html_url": "https://example/release"}


class UpdateTests(unittest.TestCase):
    def test_newer(self):
        r = updates.check_for_update("0.1.0", fake("v0.1.1"))
        self.assertTrue(r["newer"])
        self.assertEqual((r["latest"], r["url"]), ("0.1.1", "https://example/release"))

    def test_same_or_older(self):
        self.assertFalse(updates.check_for_update("0.1.0", fake("v0.1.0"))["newer"])
        self.assertFalse(updates.check_for_update("1.2.0", fake("v1.1.9"))["newer"])

    def test_numeric_not_lexical(self):
        self.assertTrue(updates.check_for_update("1.9.0", fake("v1.10.0"))["newer"])

    def test_prerelease(self):
        self.assertTrue(updates.check_for_update("1.0.0-rc.1", fake("v1.0.0"))["newer"])
        self.assertFalse(updates.check_for_update("1.0.0", fake("v1.0.0-rc.1"))["newer"])

    def test_errors_become_runtimeerror(self):
        with self.assertRaises(RuntimeError):
            updates.check_for_update("0.1.0", lambda u: {})
        def boom(u):
            raise OSError("offline")
        with self.assertRaises(RuntimeError):
            updates.check_for_update("0.1.0", boom)

    def test_cli_version(self):
        out = subprocess.run([sys.executable, "-m", "wt_skunkworks", "--version"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), f"wt-skunkworks {__version__}")


if __name__ == "__main__":
    unittest.main()
