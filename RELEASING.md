# Releasing

A release is published by pushing a version tag; GitHub Actions does the rest
(`.github/workflows/release.yml`).

1. Set the new version in **both** `wt_skunkworks/__init__.py` (`__version__`)
   and `pyproject.toml` (`version`). The workflow refuses to release if they
   differ from the tag.
2. In `CHANGELOG.md`, rename the `## [Unreleased]` entries to
   `## [<version>] - <date>`, add a fresh empty `## [Unreleased]` above, and
   update the links at the bottom. The release notes are taken from this
   section, and the workflow refuses to release if it is missing.
3. Commit and merge to `main`.
4. Tag and push:

   ```bash
   git checkout main && git pull
   git tag v0.2.0
   git push origin v0.2.0
   ```

The workflow then:

- checks that the tag, `__init__.py` and `pyproject.toml` versions match and
  that `CHANGELOG.md` has an entry for the version;
- compiles the code and checks `install.sh`;
- builds the wheel and the sdist, a source archive
  (`wt-skunkworks-<version>.tar.gz`, with `install.sh`, the desktop entry and
  the icons) and a `SHA256SUMS` file;
- creates a release named "WT SkunkWorks <version>" with these files and the
  changelog entry as notes. A tag with a hyphen
  (`v0.2.0-rc1`) is published as a pre-release.

If a release fails, delete the tag (`git push --delete origin v0.2.0` and
`git tag -d v0.2.0`), fix the problem and tag again.

The `CI` workflow (`.github/workflows/ci.yml`) runs on every pull request and
push to `main`: it compiles the code, checks `install.sh` with `shellcheck`
and validates the desktop entry.
