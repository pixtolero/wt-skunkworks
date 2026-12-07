# WT-SkunkWorks

> [!WARNING]
> **This project is discontinued.**
>
> On 7 December 2026 Gaijin Entertainment announced the
> [closure of the War Thunder forum](https://warthunder.com/en/news/10366-the-war-thunder-forum-closure-en):
> it goes **read-only on 28 December 2026** and is **removed after 8 February 2027**,
> with all its content deleted. WT-SkunkWorks only reads the suggestion feeds of
> that forum, so once it is closed there is nothing left for it to show or to
> post, and development stops. Gaijin says that discussions move to a new
> Discord server.
>
> The code stays here under the MIT license, as it is, with no further updates
> or support. Until the forum disappears the app keeps working as before.

Licensed under the [MIT License](LICENSE).

A GTK4 / libadwaita reader for the War Thunder forum suggestion feeds, with
optional posting of new entries to a Discord channel.

The window has three panes: a rail with one tab per feed (with entry counts),
the list of entries (with search), and a reading pane with the full post, its
image, its poll results, "Open on the forum" and, for new suggestions, "Vote
for this suggestion".

## Screenshots

![New suggestions, with the poll results of the selected topic](docs/screenshots/new-suggestions.png)

| Passed to consideration | Implemented |
|---|---|
| ![Passed to consideration](docs/screenshots/passed-to-consideration.png) | ![Implemented](docs/screenshots/implemented.png) |
| **Monthly reports** | **Preferences** |
| ![Monthly reports](docs/screenshots/monthly-reports.png) | ![Preferences](docs/screenshots/preferences.png) |

| Feed | Source category |
|------|-----------------|
| New suggestions | `c/suggestions/31` |
| Passed to consideration | `c/suggestions-devs/passed/46` |
| Implemented | `c/suggestions-devs/implemented/47` |
| Monthly reports | `c/suggestions-news/44` (only the "Suggestions Passed to the Developers" posts) |

The interface is in English by default; French, Russian, Spanish, German and
Italian can be chosen in **Preferences** (applied after a restart). Discord
embeds are always in English. Non-English translations are a first draft,
corrections are welcome (`wt_skunkworks/i18n.py`).

## Install

### Quick install (Linux)

```bash
git clone https://github.com/pixtolero/wt-skunkworks
cd wt-skunkworks
./install.sh
```

The script:

1. checks the dependencies and, if some are missing, installs them with your
   package manager (`apt`, `dnf`, `pacman` or `zypper`, through `sudo`);
2. copies the application to `~/.local/lib/wt-skunkworks` and creates the
   `wt-skunkworks` command in `~/.local/bin`;
3. installs the menu entry (`.desktop` file) and the icons, so WT-SkunkWorks
   shows up in your applications menu.

| Option | Effect |
|--------|--------|
| `--system` | install for all users in `/usr/local` (uses `sudo`) |
| `--prefix DIR` | install under `DIR` instead of `~/.local` |
| `--no-deps` | do not touch the package manager |
| `-y`, `--yes` | do not ask for confirmation when installing packages |
| `--uninstall` | remove the application (add `--system` or `--prefix` if you used them); your settings and history are kept |

Requirements: Python 3.10+, GTK 4 and **libadwaita 1.4+**. That means for
example Ubuntu 23.10 or later, Debian 13 or later, Fedora 39 or later,
openSUSE Tumbleweed, Arch. Older releases (Ubuntu 22.04, Debian 12) ship an
older libadwaita and are not supported.

Running `./install.sh` again updates an existing installation.

### Manual install

Install the dependencies yourself:

```bash
# Debian / Ubuntu
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-feedparser python3-requests python3-bs4
# Fedora
sudo dnf install python3-gobject gtk4 libadwaita python3-feedparser python3-requests python3-beautifulsoup4
# Arch
sudo pacman -S python-gobject gtk4 libadwaita python-feedparser python-requests python-beautifulsoup4
# openSUSE
sudo zypper install python3-gobject typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1 python3-feedparser python3-requests python3-beautifulsoup4
```

Then run it straight from the repository, without installing anything:

```bash
python3 -m wt_skunkworks          # open the GUI (finds the icon in ./data/icons)
```

or use `pip install .` to get the `wt-skunkworks` command (in a virtual
environment, add `--system-site-packages` so it can see the distribution's
PyGObject). The menu entry is `data/io.github.pixtolero.WTSkunkWorks.desktop`
and the icons are in `data/icons/hicolor`: copy them to
`~/.local/share/applications/` and `~/.local/share/icons/hicolor/`.

## Read and unread

Entries you have not opened yet are shown with a dot and a bold title; the
badge on each feed tab and the subtitle of the list show how many are unread.
Opening an entry marks it as read. The button at the bottom of the reading pane
marks it as unread again, and **Mark all as read** is in the main menu. The state is kept in
`~/.local/share/wt-skunkworks/read.json`, separate from the Discord history.

## Notifications and automatic refresh

In **Preferences → Notifications** the app refreshes the feeds every 30 minutes
by default (0 turns it off) and shows a desktop notification when new entries
appear: one per entry, or a single summary when there are more than three.
Clicking it opens the entry. Nothing is announced for what already existed when a feed was
first loaded, nor while the window is open and in front of you. Together with
the tray icon below, the app can stay in the background and tell you what
is new.

## System tray and background mode

In **Preferences → Background**:

- **Keep running in the system tray** shows a monochrome icon in the tray.
  Closing the window then only hides it. A click on the icon shows or hides the
  window; its menu has Show window, Refresh, Check for updates, Preferences and
  Quit. The window refreshes itself when it comes back after more than ten
  minutes.
- **Start at login** adds an autostart entry
  (`~/.config/autostart/io.github.pixtolero.WTSkunkWorks.desktop`) that starts
  the app with `--background`: hidden in the tray when the option above is on,
  as a normal window otherwise.

The icon uses the StatusNotifierItem protocol, which KDE Plasma, Xfce,
Cinnamon, MATE, LXQt and Budgie support. **GNOME** needs the
[AppIndicator and KStatusNotifierItem Support](https://extensions.gnome.org/extension/615/appindicator-support/)
extension. Without any tray the app behaves as before: closing the window quits
it, and `--background` opens the window.

## Full post and polls

When you select an entry, the app loads the topic's JSON from the forum
(`/t/<id>.json`) to show the complete first post (paragraphs and clickable
links kept) and its polls: question, result per option, number of voters and
whether the vote is still in progress. The same data goes into Discord embeds
(links as markdown, one "poll" field per question, full text of monthly
reports up to Discord's limit).

## Discord

Open **Preferences** and paste the webhook URL (a **Send** button posts a test
message). The paper-plane button in the rail posts the entries you have not
sent yet; the one in the reading pane footer sends only the selected entry.
The webhook is stored in `~/.config/wt-skunkworks/settings.json` (mode 600).

Headless / cron mode, no GTK needed:

```bash
wt-skunkworks --post              # post new entries
wt-skunkworks --post --dry-run    # print the embeds
wt-skunkworks --post --limit 3 --reset
```

(From a checkout without installing: `python3 -m wt_skunkworks --post`.)

The webhook is read from, in order: the `WT_SUGGESTIONS_WEBHOOK_URL`
environment variable, the settings file, a `.env` file in the current
directory. Already-posted topics are tracked in
`~/.local/share/wt-skunkworks/seen.json`: an entry is never sent twice, whether
it went out from the app or from a cron job (the file is locked while posting).
The app's "Send this entry" button tells you when an entry was already sent;
use `--post --reset` to forget the history and send everything again.

`wt_suggestions_feed.py` is kept as a drop-in replacement for the former
script (it keeps using `suggestions_seen.json` next to it if present).

## Updates

Releases are listed on the [Releases page](https://github.com/pixtolero/wt-skunkworks/releases) and follow [Semantic Versioning](https://semver.org/) (see [CHANGELOG.md](CHANGELOG.md)). Check your version with `wt-skunkworks --version`. To look for a newer one, use **Check for updates** in the main menu or `wt-skunkworks --check-update`. The check only runs when you ask for it and contacts `api.github.com`. Maintainers: see [RELEASING.md](RELEASING.md).

## Disclaimer

Unofficial fan project, not affiliated with or endorsed by Gaijin
Entertainment or Lockheed Martin. War Thunder and Skunk Works are the property
of their respective owners.
