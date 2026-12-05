# Releasing

A release is published by pushing a version tag; GitHub Actions does the rest
(`.github/workflows/release.yml`).

The quickest way: on a clean `main`, run `python3 scripts/release.py prepare X.Y.Z`
(`--dry-run` to preview). It does steps 1 to 3 below for you (both version files,
the changelog section and links, a `Release vX.Y.Z` commit and an annotated tag);
then `git push origin main vX.Y.Z`. Fill `## [Unreleased]` first. Check the
state any time with `python3 scripts/release.py check`.

By hand:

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

The Release workflow can also be started by hand from the Actions tab
("Run workflow"), giving an existing tag, for instance to retry after a failure
once the cause is fixed (delete the failed release first if it was created).

If a release fails, delete the tag (`git push --delete origin v0.2.0` and
`git tag -d v0.2.0`), fix the problem and tag again.

The `CI` workflow (`.github/workflows/ci.yml`) runs on every pull request and
push to `main`: it compiles the code, runs the unit tests (`python -m unittest discover -s tests`),
checks that the version and the changelog agree, checks `install.sh` with `shellcheck`
and validates the desktop entry.
