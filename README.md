# WT-SkunkWorks

Licensed under the [MIT License](LICENSE).

A GTK4 / libadwaita reader for the War Thunder forum suggestion feeds, with
optional posting of new entries to a Discord channel. Unofficial fan project,
not affiliated with Gaijin Entertainment.

The window has three panes: a rail with one tab per feed (with entry counts),
the list of entries (with search), and a reading pane with the summary, image,
"Open on the forum" and, for new suggestions, "Vote for this suggestion".

| Feed | Source category |
|------|-----------------|
| New suggestions | `c/suggestions/31` |
| Passed to consideration | `c/suggestions-devs/passed/46` |
| Implemented | `c/suggestions-devs/implemented/47` |
| Monthly reports | `c/suggestions-news/44` |

The interface is in English by default; French, Russian, Spanish, German and
Italian can be chosen in **Preferences** (applied after a restart). Discord
embeds are always in English. Non-English translations are a first draft,
corrections are welcome (`wt_skunkworks/i18n.py`).

## Install

Requires Python 3.10+, GTK 4 and libadwaita 1.4+.

```bash
# Debian / Ubuntu
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-feedparser python3-requests python3-bs4
# Fedora
sudo dnf install python3-gobject gtk4 libadwaita python3-feedparser python3-requests python3-beautifulsoup4
# Arch
sudo pacman -S python-gobject gtk4 libadwaita python-feedparser python-requests python-beautifulsoup4
```

Then, from this directory:

```bash
python3 -m wt_skunkworks          # open the GUI (finds the icon in ./data/icons)
```

or `pip install .` to get the `wt-skunkworks` command (use
`--system-site-packages` in a venv so it can see the distro's PyGObject).
To get a launcher and icon in your menu, copy `data/*.desktop` to
`~/.local/share/applications/` and `data/icons/hicolor` to
`~/.local/share/icons/hicolor`.

## Full post and votes

When you select an entry, the app loads the topic's JSON from the forum
(`/t/<id>.json`) to show the complete first post (paragraphs kept) and, if the
forum exposes it, the current vote count (`vote_count`, with a note when the
topic is closed). If the forum does not provide the count, only the full post
is shown. The same data is added to Discord embeds (a "Votes" field, and the
full text of monthly reports up to Discord's limit).

## Discord

Open **Preferences** and paste the webhook URL (a **Send** button posts a test
message). The paper-plane button in the rail posts the entries you have not
sent yet; the one in the reading pane footer sends only the selected entry.
The webhook is stored in `~/.config/wt-skunkworks/settings.json` (mode 600).

Headless / cron mode, no GTK needed:

```bash
python3 -m wt_skunkworks --post              # post new entries
python3 -m wt_skunkworks --post --dry-run    # print the embeds
python3 -m wt_skunkworks --post --limit 3 --reset
```

The webhook is read from, in order: the `WT_SUGGESTIONS_WEBHOOK_URL`
environment variable, the settings file, a `.env` file in the current
directory. Already-posted topics are tracked in
`~/.local/share/wt-skunkworks/seen.json`.

`wt_suggestions_feed.py` is kept as a drop-in replacement for the former
script (it keeps using `suggestions_seen.json` next to it if present).

## Status

The GUI has not been run against the live feeds yet; the monthly-report feed
URL in particular still has to be confirmed.
