# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- System tray icon (monochrome version of the app icon) with a menu, an
  option to keep running in the background when the window is closed and an
  option to start at login (hidden in the tray), both in Preferences;
  `--background` on the command line.
- Update check: looks for a newer GitHub release at startup (can be disabled in
  Preferences) and from the menu ("Check for updates"); `--check-update` and
  `--version` on the command line.

## [0.1.0] - 2026-12-04

First public version.

### Added

- GTK4 / libadwaita app with a feed rail, an entry list with search and a
  reading pane.
- Feeds: new suggestions, passed to consideration, implemented, and monthly
  reports (only the "Suggestions Passed to the Developers" posts of the News
  category).
- Full first post with clickable links and its image, and Discourse poll
  results: question, votes per option, number of voters, vote in progress or
  closed.
- Discord posting through a webhook: all new entries or only the selected one,
  with the poll results, the full text of the monthly reports, a vote button
  for new suggestions, and a test message.
- Preferences: Discord webhook, language (English, French, Russian, Spanish,
  German, Italian), number of entries shown and posted.
- Command line mode for cron jobs (`--post`, `--dry-run`, `--limit`,
  `--reset`); `wt_suggestions_feed.py` still works as before.
- About window with the developer, links, license, disclaimer and debug
  information for bug reports.
- `install.sh` for Linux (apt, dnf, pacman, zypper; for the current user or
  all users; `--uninstall`), desktop entry "WT SkunkWorks" and application
  icons.
- Release and CI workflows (see `RELEASING.md`).

[Unreleased]: https://github.com/pixtolero/wt-skunkworks/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pixtolero/wt-skunkworks/releases/tag/v0.1.0
