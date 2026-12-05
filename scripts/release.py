#!/usr/bin/env python3
"""Release helper: version / check / notes / prepare. Stdlib only.

The version lives in wt_skunkworks/__init__.py (__version__) and pyproject.toml (version);
both are kept in sync and checked."""
import argparse, datetime, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "wt_skunkworks" / "__init__.py"
PYPROJECT = ROOT / "pyproject.toml"
CHANGELOG = ROOT / "CHANGELOG.md"
REPO_URL = "https://github.com/pixtolero/wt-skunkworks"
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")
VERSION_RE = re.compile(r'^__version__ = "([^"]+)"', re.M)
PYPROJECT_RE = re.compile(r'^version = "([^"]+)"', re.M)


class ReleaseError(Exception):
    pass


def parse(v):
    m = SEMVER.match(v)
    if not m:
        raise ReleaseError(f"invalid semantic version: {v!r}")
    return m


def version_key(v):
    m = parse(v)
    pre = m.group(4)
    # a release sorts after any of its pre-releases
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)),
            1 if pre is None else 0, pre or "")


def read_version(text):
    m = VERSION_RE.search(text)
    if not m:
        raise ReleaseError("__version__ not found")
    return m.group(1)


def set_version(text, new):
    parse(new)
    return VERSION_RE.sub(f'__version__ = "{new}"', text, count=1)


def read_pyproject_version(text):
    m = PYPROJECT_RE.search(text)
    if not m:
        raise ReleaseError("version not found in pyproject.toml")
    return m.group(1)


def set_pyproject_version(text, new):
    parse(new)
    return PYPROJECT_RE.sub(f'version = "{new}"', text, count=1)


def _section_re(version):
    return re.compile(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)",
                      re.M | re.S)


def extract_notes(changelog, version):
    m = _section_re(version).search(changelog)
    if not m:
        raise ReleaseError(f"no changelog section for {version}")
    notes = m.group(1).strip()
    if not notes:
        raise ReleaseError(f"changelog section for {version} is empty")
    return notes


def has_dated_heading(changelog, version):
    return re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}\s*$",
                     changelog, re.M) is not None


def unreleased_body(changelog):
    m = _section_re("Unreleased").search(changelog)
    return m.group(1).strip() if m else ""


def previous_version(changelog):
    m = re.search(r"^## \[(\d[^\]]*)\]", changelog, re.M)
    return m.group(1) if m else None


def bump_changelog(changelog, new, date):
    body = unreleased_body(changelog)
    if not body:
        raise ReleaseError("[Unreleased] section is empty")
    prev = previous_version(changelog)
    out = _section_re("Unreleased").sub(
        f"\n## [{new}] - {date}\n\n{body}\n\n", changelog, count=1)
    out = re.sub(r"^## \[%s\]" % re.escape(new), "## [Unreleased]\n\n## [%s]" % new,
                 out, count=1, flags=re.M)
    cmp_line = f"[Unreleased]: {REPO_URL}/compare/v{new}...HEAD"
    new_ref = (f"[{new}]: {REPO_URL}/compare/v{prev}...v{new}" if prev
               else f"[{new}]: {REPO_URL}/releases/tag/v{new}")
    if re.search(r"^\[Unreleased\]:.*$", out, re.M):
        out = re.sub(r"^\[Unreleased\]:.*$", lambda _: cmp_line + "\n" + new_ref, out,
                     count=1, flags=re.M)
    else:
        out = out.rstrip("\n") + f"\n\n{cmp_line}\n{new_ref}\n"
    return re.sub(r"\n{3,}", "\n\n", out)


def notes_text(changelog, version):
    notes = extract_notes(changelog, version)
    return "\n".join(l for l in notes.splitlines()
                     if not re.match(r"^\[[^\]]+\]: ", l)).strip() + "\n"


def check(version, changelog, tag=None, pyproject_version=None):
    parse(version)
    if pyproject_version is not None and pyproject_version != version:
        raise ReleaseError(f"pyproject.toml version ({pyproject_version}) differs from __version__ ({version})")
    if not has_dated_heading(changelog, version):
        raise ReleaseError(f"CHANGELOG.md lacks '## [{version}] - YYYY-MM-DD'")
    extract_notes(changelog, version)
    if tag is not None and tag != f"v{version}":
        raise ReleaseError(f"tag {tag} does not match version v{version}")


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        raise ReleaseError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def prepare(new, dry_run=False, today=None):
    parse(new)
    src = SRC.read_text(encoding="utf-8")
    cl = CHANGELOG.read_text(encoding="utf-8")
    cur = read_version(src)
    if version_key(new) <= version_key(cur):
        raise ReleaseError(f"{new} must be greater than current {cur}")
    if git("branch", "--show-current") != "main":
        raise ReleaseError("must be on branch main")
    if git("status", "--porcelain"):
        raise ReleaseError("working tree not clean")
    if git("tag", "-l", f"v{new}"):
        raise ReleaseError(f"tag v{new} already exists")
    date = today or datetime.date.today().isoformat()
    new_cl = bump_changelog(cl, new, date)
    if dry_run:
        print(f"[dry-run] {cur} -> {new} ({date})\n")
        print(notes_text(new_cl, new))
        return
    SRC.write_text(set_version(src, new), encoding="utf-8")
    PYPROJECT.write_text(set_pyproject_version(PYPROJECT.read_text(encoding="utf-8"), new),
                         encoding="utf-8")
    CHANGELOG.write_text(new_cl, encoding="utf-8")
    git("add", "wt_skunkworks/__init__.py", "pyproject.toml", "CHANGELOG.md")
    git("commit", "-m", f"Release v{new}")
    git("tag", "-a", f"v{new}", "-m", f"v{new}")
    print(f"Release v{new} committed and tagged. Publish with:\n  git push origin main v{new}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("version")
    c = sub.add_parser("check"); c.add_argument("--tag")
    n = sub.add_parser("notes"); n.add_argument("version")
    p = sub.add_parser("prepare"); p.add_argument("version"); p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        src = SRC.read_text(encoding="utf-8")
        if a.cmd == "version":
            print(read_version(src))
        elif a.cmd == "check":
            check(read_version(src), CHANGELOG.read_text(encoding="utf-8"), a.tag,
                  read_pyproject_version(PYPROJECT.read_text(encoding="utf-8")))
            print("OK")
        elif a.cmd == "notes":
            sys.stdout.write(notes_text(CHANGELOG.read_text(encoding="utf-8"), a.version))
        else:
            prepare(a.version, a.dry_run)
    except ReleaseError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
