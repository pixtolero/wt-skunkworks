# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Read / unread: unread entries have a dot and a bold title, the feed badges and
  the list subtitle count the unread ones, opening an entry marks it as read,
  "Mark as unread" in the reading pane and "Mark all as read" in the menu.
- Automatic refresh (every 30 minutes by default, configurable, 0 = off) and
  desktop notifications for new entries (one per entry, or a summary when there
  are more than three; a click opens the entry). The tray tooltip shows the
  number of unread entries.

### Changed

- A refresh that finds the same list no longer rebuilds it, so the reading
  position is kept.

## [0.2.0] - 2026-12-06

### Added

- Update check: `--check-update` on the command line and a "Check for
  updates" entry in the main menu (asks GitHub for the latest release on
  request only; nothing is sent automatically).
- System tray icon (monochrome version of the app icon) with a menu, an
  option to keep running in the background when the window is closed and an
  option to start at login (hidden in the tray), both in Preferences;
  `--background` on the command line.
- `--version` flag; `install.sh` prints the installed version.
- `scripts/release.py` (`version`, `check`, `notes`, `prepare X.Y.Z`) and unit
  tests; CI and Release workflows run them.
- The CI and Release workflows can be started by hand from the Actions tab
  (`workflow_dispatch`; the Release workflow asks for an existing tag).

### Changed

- The release workflow also checks that the tagged commit is on `main` and
  runs the tests; the User-Agent now carries the real version.

### Fixed

- Entries could be posted to Discord twice. When one message of a batch failed,
  the messages already accepted were sent again on the next run: each accepted
  message is now recorded at once, so only the failed ones are retried. The
  GUI and a cron job (or two runs) can no longer post the same entry at the
  same time (the state file is locked), the same topic found in two feeds goes
  out once, the state file is written atomically, and "Send this entry" refuses
  an entry that was already sent (and a double click).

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

[Unreleased]: https://github.com/pixtolero/wt-skunkworks/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/pixtolero/wt-skunkworks/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/pixtolero/wt-skunkworks/releases/tag/v0.1.0
