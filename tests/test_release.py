import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import release as r  # noqa: E402

CL = """# Changelog

## [Unreleased]

### Added
- Thing

## [0.1.0] - 2026-12-04

### Added
- First

[Unreleased]: https://github.com/pixtolero/wt-skunkworks/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pixtolero/wt-skunkworks/releases/tag/v0.1.0
"""


class ReleaseTests(unittest.TestCase):
    def test_version_ordering(self):
        self.assertGreater(r.version_key("0.1.1"), r.version_key("0.1.0"))
        self.assertGreater(r.version_key("0.1.0"), r.version_key("0.1.0-rc.1"))
        self.assertGreater(r.version_key("1.10.0"), r.version_key("1.9.9"))
        with self.assertRaises(r.ReleaseError):
            r.parse("1.0")

    def test_set_read_version(self):
        t = 'x = 1\n__version__ = "0.1.0"\n'
        self.assertEqual(r.read_version(r.set_version(t, "1.2.3")), "1.2.3")

    def test_notes(self):
        n = r.notes_text(CL, "0.1.0")
        self.assertIn("- First", n)
        self.assertNotIn("](", n)
        self.assertNotIn("[0.1.0]:", n)
        with self.assertRaises(r.ReleaseError):
            r.extract_notes(CL, "9.9.9")

    def test_bump(self):
        out = r.bump_changelog(CL, "0.2.0", "2027-01-01")
        self.assertIn("## [0.2.0] - 2027-01-01", out)
        self.assertEqual(r.unreleased_body(out), "")
        self.assertIn("- Thing", r.extract_notes(out, "0.2.0"))
        self.assertIn("[Unreleased]: https://github.com/pixtolero/wt-skunkworks/compare/v0.2.0...HEAD", out)
        self.assertIn("[0.2.0]: https://github.com/pixtolero/wt-skunkworks/compare/v0.1.0...v0.2.0", out)
        self.assertLess(out.index("## [Unreleased]"), out.index("## [0.2.0]"))
        self.assertLess(out.index("## [0.2.0]"), out.index("## [0.1.0]"))
        r.check("0.2.0", out, "v0.2.0")

    def test_bump_empty(self):
        empty = CL.replace("### Added\n- Thing\n\n", "")
        with self.assertRaises(r.ReleaseError):
            r.bump_changelog(empty, "0.2.0", "2027-01-01")

    def test_check(self):
        r.check("0.1.0", CL, "v0.1.0")
        with self.assertRaises(r.ReleaseError):
            r.check("0.1.0", CL, "v0.1.1")
        with self.assertRaises(r.ReleaseError):
            r.check("0.2.0", CL)

    def test_pyproject_helpers(self):
        t = '[project]\nname = "x"\nversion = "0.1.0"\n'
        self.assertEqual(r.read_pyproject_version(r.set_pyproject_version(t, "0.2.0")), "0.2.0")
        with self.assertRaises(r.ReleaseError):
            r.check("0.1.0", CL, pyproject_version="0.2.0")

    def test_real_repo(self):
        src = r.SRC.read_text(encoding="utf-8")
        pp = r.read_pyproject_version(r.PYPROJECT.read_text(encoding="utf-8"))
        r.check(r.read_version(src), r.CHANGELOG.read_text(encoding="utf-8"), pyproject_version=pp)


if __name__ == "__main__":
    unittest.main()
