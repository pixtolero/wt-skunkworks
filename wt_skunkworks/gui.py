"""GTK4 / libadwaita (>= 1.4) interface.

Layout: feed rail | entry list | reading pane.
"""

from __future__ import annotations

import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import __version__, autostart, config, core, readstate, updates  # noqa: E402
from .tray import Tray, TrayItem  # noqa: E402
from .i18n import LANGUAGES, set_language, t  # noqa: E402

APP_ID = "io.github.pixtolero.WTSkunkWorks"
APP_NAME = "WT-SkunkWorks"
DEVELOPER = "pixtolero"
DEVELOPER_URL = "https://github.com/pixtolero"
REPO_URL = "https://github.com/pixtolero/wt-skunkworks"
FORUM_URL = "https://forum.warthunder.com/c/suggestions/31"

FEED_ICONS = {
    "new": "starred-symbolic",
    "passed": "document-open-recent-symbolic",
    "implemented": "emblem-ok-symbolic",
    "report": "x-office-calendar-symbolic",
}

CSS = """
.pill { border-radius: 999px; padding: 2px 10px; font-weight: bold; font-size: 0.85em; }
.pill-new { background: alpha(#6d4aff, 0.22); }
.pill-passed { background: alpha(#f0b232, 0.30); }
.pill-implemented { background: alpha(#23a559, 0.25); }
.pill-report { background: alpha(#3584e4, 0.25); }
.pill-votes { background: alpha(currentColor, 0.12); }

.rail { background: alpha(currentColor, 0.05); }
.rail-tab { padding: 4px 0; min-height: 52px; border-radius: 0;
            border-left: 3px solid transparent; }
.rail-tab-new:checked { border-left-color: #6d4aff; background: alpha(#6d4aff, 0.16); }
.rail-tab-passed:checked { border-left-color: #f0b232; background: alpha(#f0b232, 0.20); }
.rail-tab-implemented:checked { border-left-color: #23a559; background: alpha(#23a559, 0.18); }
.rail-tab-report:checked { border-left-color: #3584e4; background: alpha(#3584e4, 0.18); }
.tab-icon { border-radius: 7px; padding: 8px; color: white; }
.tab-icon-new { background: #6d4aff; }
.tab-icon-passed { background: #c47f00; }
.tab-icon-implemented { background: #1f8f4e; }
.tab-icon-report { background: #1c71d8; }
.rail-badge { background: #241f31; color: white; border-radius: 999px;
              padding: 0 5px; min-width: 16px; font-size: 0.75em; font-weight: bold; }

.entry-image { border-radius: 10px; background: alpha(currentColor, 0.08); }
"""


def _clear(box: Gtk.Box) -> None:
    child = box.get_first_child()
    while child is not None:
        box.remove(child)
        child = box.get_first_child()


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------

class PreferencesWindow(Adw.PreferencesWindow):
    def __init__(self, parent: "MainWindow", settings: config.Settings):
        super().__init__(transient_for=parent, modal=True)
        self.settings = settings
        self.parent_window = parent
        self.set_title(t("preferences"))
        self.set_default_size(560, 560)
        self._initial_language = settings.language

        page = Adw.PreferencesPage()
        self.add(page)

        # --- Discord -------------------------------------------------------
        group = Adw.PreferencesGroup(title=t("prefs_discord"),
                                     description=t("prefs_discord_desc"))
        page.add(group)

        self.webhook_row = Adw.PasswordEntryRow(title=t("webhook"))
        self.webhook_row.set_text(settings.webhook_url)
        self.webhook_row.connect("changed", self._on_webhook_changed)
        group.add(self.webhook_row)
        self._validate_webhook()

        test_row = Adw.ActionRow(title=t("test_webhook"))
        test_btn = Gtk.Button(label=t("test_button"), valign=Gtk.Align.CENTER)
        test_btn.connect("clicked", self._on_test_clicked)
        test_row.add_suffix(test_btn)
        group.add(test_row)

        # --- General -------------------------------------------------------
        general = Adw.PreferencesGroup(title=t("prefs_general"))
        page.add(general)

        self._codes = list(LANGUAGES)
        self.lang_row = Adw.ComboRow(title=t("language"), subtitle=t("language_desc"))
        self.lang_row.set_model(Gtk.StringList.new([LANGUAGES[c] for c in self._codes]))
        self.lang_row.set_selected(self._codes.index(settings.language))
        self.lang_row.connect("notify::selected", self._on_language_changed)
        general.add(self.lang_row)

        self.display_row = Adw.SpinRow.new_with_range(5, 50, 5)
        self.display_row.set_title(t("display_limit"))
        self.display_row.set_value(settings.display_limit)
        self.display_row.connect("notify::value", self._on_display_changed)
        general.add(self.display_row)

        self.discord_row = Adw.SpinRow.new_with_range(1, 10, 1)
        self.discord_row.set_title(t("discord_limit"))
        self.discord_row.set_subtitle(t("discord_limit_desc"))
        self.discord_row.set_value(settings.discord_limit)
        self.discord_row.connect("notify::value", self._on_discord_changed)
        general.add(self.discord_row)

        # --- Notifications -------------------------------------------------
        notify = Adw.PreferencesGroup(title=t("prefs_notifications"))
        page.add(notify)

        self.notify_row = Adw.SwitchRow(title=t("pref_notify"), subtitle=t("pref_notify_desc"))
        self.notify_row.set_active(settings.notifications)
        self.notify_row.connect("notify::active", self._on_notify_changed)
        notify.add(self.notify_row)

        self.refresh_row = Adw.SpinRow.new_with_range(0, 240, 5)
        self.refresh_row.set_title(t("pref_refresh"))
        self.refresh_row.set_subtitle(t("pref_refresh_desc"))
        self.refresh_row.set_value(settings.refresh_minutes)
        self.refresh_row.connect("notify::value", self._on_refresh_minutes_changed)
        notify.add(self.refresh_row)

        # --- Background ------------------------------------------------------
        background = Adw.PreferencesGroup(title=t("prefs_background"))
        page.add(background)

        self.tray_row = Adw.SwitchRow(title=t("pref_tray"), subtitle=t("pref_tray_desc"))
        self.tray_row.set_active(settings.run_in_background)
        self.tray_row.connect("notify::active", self._on_tray_changed)
        background.add(self.tray_row)

        self._autostart = autostart.is_enabled()
        self._autostart_initial = self._autostart
        self.autostart_row = Adw.SwitchRow(title=t("pref_autostart"), subtitle=t("pref_autostart_desc"))
        self.autostart_row.set_active(self._autostart)
        self.autostart_row.connect("notify::active", self._on_autostart_changed)
        background.add(self.autostart_row)

        self.connect("close-request", self._on_close)

    def _on_notify_changed(self, row, _pspec) -> None:
        self.settings.notifications = row.get_active()

    def _on_refresh_minutes_changed(self, row, _pspec) -> None:
        self.settings.refresh_minutes = int(row.get_value())

    def _on_tray_changed(self, row, _pspec) -> None:
        self.settings.run_in_background = row.get_active()

    def _on_autostart_changed(self, row, _pspec) -> None:
        self._autostart = row.get_active()

    def _validate_webhook(self) -> None:
        text = self.webhook_row.get_text().strip()
        if text and not config.is_discord_webhook(text):
            self.webhook_row.add_css_class("error")
        else:
            self.webhook_row.remove_css_class("error")

    def _on_webhook_changed(self, row) -> None:
        self.settings.webhook_url = row.get_text().strip()
        self._validate_webhook()

    def _on_language_changed(self, row, _pspec) -> None:
        self.settings.language = self._codes[row.get_selected()]

    def _on_display_changed(self, row, _pspec) -> None:
        self.settings.display_limit = int(row.get_value())

    def _on_discord_changed(self, row, _pspec) -> None:
        self.settings.discord_limit = int(row.get_value())

    def _on_test_clicked(self, _btn) -> None:
        url = self.settings.webhook_url.strip()
        if not config.is_discord_webhook(url):
            self.add_toast(Adw.Toast.new(t("webhook_missing")))
            return

        def work() -> None:
            ok, info = core.post_test_message(url)
            msg = t("test_ok") if ok else t("test_fail", info=info)
            GLib.idle_add(lambda: self.add_toast(Adw.Toast.new(msg)) and False)

        threading.Thread(target=work, daemon=True).start()

    def _on_close(self, _win) -> bool:
        config.save_settings(self.settings)
        if self._autostart != self._autostart_initial:
            try:
                autostart.set_enabled(self._autostart)
            except OSError as exc:
                self.parent_window.toast(t("autostart_fail", info=str(exc)[:120]))
        app = self.parent_window.get_application()
        if app is not None:
            app.apply_settings()
        if self.settings.language != self._initial_language:
            self.parent_window.toast(t("restart_needed"))
        return False


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, settings: config.Settings):
        super().__init__(application=app)
        self.settings = settings
        self.entries: dict[str, list[core.Entry]] = {}
        self.errors: dict[str, str] = {}
        self.image_cache: dict[str, bytes] = {}
        self.selected_id: dict[str, str] = {}      # feed key -> selected entry id
        self.visible_entries: list[core.Entry] = []
        self.current = 0
        self.current_entry: tuple[core.Entry, core.Feed] | None = None
        self.refreshing = False
        self._sending: set[str] = set()   # entries being sent to Discord right now
        self.last_refresh = 0.0       # time.monotonic() of the last finished refresh
        self.read = readstate.ReadState(config.read_state_path())
        self.row_widgets: dict[str, tuple[Gtk.Label, Gtk.Label]] = {}   # entry id -> (title, dot)
        self._auto_refresh = False    # the running refresh was started by the timer
        self._auto_source = 0
        self._populating = False
        self._state_lock = threading.Lock()
        self.nav_counts: dict[str, Gtk.Label] = {}
        self.rail_buttons: list[Gtk.ToggleButton] = []

        self.set_title(APP_NAME)
        self.set_default_size(1100, 700)
        self.set_size_request(360, 420)

        self._build_actions()
        self._build_ui()
        self.connect("close-request", self._on_close_request)
        self.search_bar.set_key_capture_widget(self)
        self.set_feed(0)
        GLib.idle_add(self._initial_refresh)
        self.restart_auto_refresh()

    # -- actions ----------------------------------------------------------------
    def _build_actions(self) -> None:
        for name, cb in (
            ("refresh", self.refresh),
            ("send-discord", self.send_to_discord),
            ("preferences", self.show_preferences),
            ("check-update", self.check_update),
            ("about", self.show_about),
            ("open-entry", self.open_current),
            ("copy-link", self.copy_link),
            ("send-entry", self.send_current_entry),
            ("mark-all-read", self.mark_all_read),
            ("toggle-read", self.toggle_read_current),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", cb)
            self.add_action(action)
        self._set_entry_actions(False)

    def _set_entry_actions(self, enabled: bool) -> None:
        for name in ("open-entry", "copy-link", "send-entry", "toggle-read"):
            self.lookup_action(name).set_enabled(enabled)

    # -- construction -------------------------------------------------------------
    @staticmethod
    def _feed_title(feed: core.Feed) -> str:
        return t(f"feed_{feed.key}")

    def _build_ui(self) -> None:
        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)

        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.toasts.set_child(outer)
        outer.append(self._build_rail())
        outer.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        self.split = Adw.OverlaySplitView(hexpand=True)
        self.split.set_min_sidebar_width(250)
        self.split.set_max_sidebar_width(380)
        self.split.set_sidebar_width_fraction(0.28)
        self.split.set_sidebar(self._build_list_pane())
        self.split.set_content(self._build_reader_pane())
        outer.append(self.split)

        self.toggle_list.bind_property(
            "active", self.split, "show-sidebar",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        self.search_btn.bind_property(
            "active", self.search_bar, "search-mode-enabled",
            GObject.BindingFlags.BIDIRECTIONAL)

        # Narrow windows: the list becomes an overlay over the reading pane.
        breakpoint_ = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 760sp"))
        breakpoint_.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(breakpoint_)

    def _build_rail(self) -> Gtk.Widget:
        view = Adw.ToolbarView()
        view.add_css_class("rail")

        header = Adw.HeaderBar(show_end_title_buttons=False)
        header.set_show_title(False)
        menu = Gio.Menu()
        menu.append(t("refresh"), "win.refresh")
        menu.append(t("mark_all_read"), "win.mark-all-read")
        menu.append(t("preferences"), "win.preferences")
        menu.append(t("check_update"), "win.check-update")
        menu.append(t("about"), "win.about")
        menu.append(t("quit"), "app.quit")
        header.pack_start(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                         tooltip_text=t("main_menu")))
        view.add_top_bar(header)

        tabs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=6)
        group: Gtk.ToggleButton | None = None
        for index, feed in enumerate(core.FEEDS):
            button = Gtk.ToggleButton(tooltip_text=self._feed_title(feed))
            button.add_css_class("flat")
            button.add_css_class("rail-tab")
            button.add_css_class(f"rail-tab-{feed.key}")

            overlay = Gtk.Overlay()
            icon = Gtk.Image(icon_name=FEED_ICONS[feed.key], pixel_size=16,
                             margin_top=6, margin_end=6, halign=Gtk.Align.CENTER)
            icon.add_css_class("tab-icon")
            icon.add_css_class(f"tab-icon-{feed.key}")
            overlay.set_child(icon)
            badge = Gtk.Label(label="–", halign=Gtk.Align.END, valign=Gtk.Align.START)
            badge.add_css_class("rail-badge")
            overlay.add_overlay(badge)
            button.set_child(overlay)

            if group is None:
                group = button
            else:
                button.set_group(group)
            button.connect("toggled", self._on_tab_toggled, index)
            tabs.append(button)
            self.rail_buttons.append(button)
            self.nav_counts[feed.key] = badge
        self.rail_buttons[0].set_active(True)

        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                         margin_bottom=8, halign=Gtk.Align.CENTER, vexpand=True,
                         valign=Gtk.Align.END)
        for icon_name, action, tip in (
            ("mail-send-symbolic", "win.send-discord", t("send_discord")),
            ("preferences-system-symbolic", "win.preferences", t("preferences")),
        ):
            bottom.append(Gtk.Button(icon_name=icon_name, action_name=action,
                                     tooltip_text=tip, css_classes=["flat"]))

        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=64)
        column.append(tabs)
        column.append(bottom)
        view.set_content(column)
        return view

    def _build_list_pane(self) -> Gtk.Widget:
        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)

        self.refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic",
                                      tooltip_text=t("refresh"), action_name="win.refresh")
        header.pack_start(self.refresh_btn)
        self.search_btn = Gtk.ToggleButton(icon_name="system-search-symbolic",
                                           tooltip_text=t("search"))
        header.pack_end(self.search_btn)
        self.list_title = Adw.WindowTitle(title="", subtitle="")
        header.set_title_widget(self.list_title)
        view.add_top_bar(header)

        self.search_entry = Gtk.SearchEntry(placeholder_text=t("search_placeholder"), hexpand=True)
        self.search_entry.connect("search-changed", lambda _e: self.list_box.invalidate_filter())
        self.search_bar = Gtk.SearchBar()
        self.search_bar.set_child(self.search_entry)
        self.search_bar.connect_entry(self.search_entry)
        view.add_top_bar(self.search_bar)

        self.list_box = Gtk.ListBox()
        self.list_box.add_css_class("navigation-sidebar")
        self.list_box.set_filter_func(self._filter_row)
        self.list_box.connect("row-selected", self._on_row_selected)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(self.list_box)
        view.set_content(scroller)
        return view

    def _build_reader_pane(self) -> Gtk.Widget:
        view = Adw.ToolbarView()
        header = Adw.HeaderBar(show_start_title_buttons=False)
        self.toggle_list = Gtk.ToggleButton(icon_name="sidebar-show-symbolic",
                                            tooltip_text=t("show_list"), active=True)
        header.pack_start(self.toggle_list)
        self.reader_title = Adw.WindowTitle(title="", subtitle="")
        header.set_title_widget(self.reader_title)
        view.add_top_bar(header)

        # Entry view -------------------------------------------------------------
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                      margin_top=18, margin_bottom=24, margin_start=28, margin_end=28)

        meta_row = Gtk.Box(spacing=10)
        self.pill = Gtk.Label(valign=Gtk.Align.CENTER)
        self.pill.add_css_class("pill")
        self.meta_label = Gtk.Label(xalign=0, hexpand=True, wrap=True)
        self.meta_label.add_css_class("dim-label")
        self.votes_pill = Gtk.Label(valign=Gtk.Align.CENTER, visible=False)
        self.votes_pill.add_css_class("pill")
        self.votes_pill.add_css_class("pill-votes")
        meta_row.append(self.pill)
        meta_row.append(self.votes_pill)
        meta_row.append(self.meta_label)
        box.append(meta_row)

        self.title_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.title_label.add_css_class("title-1")
        box.append(self.title_label)

        self.image_frame = Gtk.Box(height_request=200, visible=False)
        self.image_frame.add_css_class("entry-image")
        self.image_frame.set_overflow(Gtk.Overflow.HIDDEN)
        self.picture = Gtk.Picture(hexpand=True, vexpand=True)
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        self.picture.set_can_shrink(True)
        self.image_frame.append(self.picture)
        box.append(self.image_frame)

        self.poll_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, visible=False)
        box.append(self.poll_box)

        self.summary_label = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True)
        box.append(self.summary_label)
        self.post_status = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.post_status.add_css_class("dim-label")
        self.post_status.add_css_class("caption")
        box.append(self.post_status)

        actions = Gtk.Box(spacing=8, margin_top=4)
        self.open_btn = Gtk.Button(label=t("open_forum"), action_name="win.open-entry")
        actions.append(self.open_btn)
        self.vote_btn = Gtk.Button(label=t("vote"), action_name="win.open-entry")
        self.vote_btn.add_css_class("suggested-action")
        actions.append(self.vote_btn)
        box.append(actions)

        clamp = Adw.Clamp(maximum_size=760)
        clamp.set_child(box)
        self.entry_scroller = Gtk.ScrolledWindow(vexpand=True,
                                                 hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.entry_scroller.set_child(clamp)

        # Status view (loading / empty / error) --------------------------------------
        self.spinner = Gtk.Spinner(spinning=True, width_request=32, height_request=32)
        self.status = Adw.StatusPage()

        self.stack = Gtk.Stack()
        self.stack.add_named(self.entry_scroller, "entry")
        self.stack.add_named(self.status, "status")
        view.set_content(self.stack)

        # Footer -------------------------------------------------------------------
        bar = Gtk.ActionBar()
        self.last_refresh_label = Gtk.Label(label=t("not_refreshed"))
        self.last_refresh_label.add_css_class("dim-label")
        self.last_refresh_label.add_css_class("caption")
        bar.pack_start(self.last_refresh_label)
        for icon_name, action, tip in (
            ("web-browser-symbolic", "win.open-entry", t("open_browser")),
            ("mail-send-symbolic", "win.send-entry", t("send_entry")),
            ("edit-copy-symbolic", "win.copy-link", t("copy_link")),
        ):
            bar.pack_end(Gtk.Button(icon_name=icon_name, action_name=action,
                                    tooltip_text=tip, css_classes=["flat"]))
        self.read_btn = Gtk.Button(icon_name="mail-unread-symbolic", action_name="win.toggle-read",
                                   tooltip_text=t("mark_unread"), css_classes=["flat"])
        bar.pack_end(self.read_btn)
        view.add_bottom_bar(bar)
        return view

    # -- navigation -----------------------------------------------------------------
    def _on_tab_toggled(self, button: Gtk.ToggleButton, index: int) -> None:
        if button.get_active() and index != self.current:
            self.set_feed(index)

    def set_feed(self, index: int) -> None:
        self.current = index
        self.populate_list()
        self._update_unread()

    def _filter_row(self, row: Gtk.ListBoxRow) -> bool:
        query = self.search_entry.get_text().strip().lower()
        if not query:
            return True
        index = row.get_index()
        if index >= len(self.visible_entries):
            return True
        e = self.visible_entries[index]
        return query in f"{e.title} {e.summary} {e.author}".lower()

    def _entry_row(self, entry: core.Entry) -> Gtk.ListBoxRow:
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                        margin_top=8, margin_bottom=8, margin_start=4, margin_end=4)
        dot = Gtk.Label(label="●", valign=Gtk.Align.CENTER)   # unread marker
        dot.add_css_class("accent")
        outer.append(dot)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        title = Gtk.Label(label=entry.title, xalign=0, wrap=True, lines=2,
                          ellipsize=Pango.EllipsizeMode.END)
        box.append(title)
        meta = Gtk.Label(label=f"{core.format_date(entry.published)} · {entry.author}",
                         xalign=0, ellipsize=Pango.EllipsizeMode.END)
        meta.add_css_class("dim-label")
        meta.add_css_class("caption")
        box.append(meta)
        outer.append(box)
        row = Gtk.ListBoxRow()
        row.set_child(outer)
        self.row_widgets[entry.id] = (title, dot)
        self._style_row(entry.id)
        return row

    def _style_row(self, entry_id: str) -> None:
        """Unread: bold title and a dot. Read: normal, dimmed title."""
        widgets = self.row_widgets.get(entry_id)
        if widgets is None:
            return
        title, dot = widgets
        unread = not self.read.is_read(entry_id)
        if unread:
            title.remove_css_class("dim-label")
            title.add_css_class("heading")
        else:
            title.remove_css_class("heading")
            title.add_css_class("dim-label")
        dot.set_opacity(1.0 if unread else 0.0)   # keeps the titles aligned

    def populate_list(self) -> None:
        feed = core.FEEDS[self.current]
        self.list_title.set_title(self._feed_title(feed))
        entries = self.entries.get(feed.key)

        self._populating = True
        self.row_widgets = {}
        child = self.list_box.get_first_child()
        while child is not None:
            self.list_box.remove(child)
            child = self.list_box.get_first_child()
        self.visible_entries = list(entries or [])
        for entry in self.visible_entries:
            self.list_box.append(self._entry_row(entry))
        self._populating = False

        if self.visible_entries:
            wanted = self.selected_id.get(feed.key)
            index = next((i for i, e in enumerate(self.visible_entries) if e.id == wanted), 0)
            self.list_box.select_row(self.list_box.get_row_at_index(index))
        else:
            self.current_entry = None
            self._set_entry_actions(False)
            self.reader_title.set_title(self._feed_title(feed))
            if entries is None and self.refreshing:
                self._show_status("", t("loading"), spinner=True)
            elif feed.key in self.errors:
                self._show_status("network-error-symbolic", t("error_title"),
                                  self.errors[feed.key])
            else:
                self._show_status("folder-symbolic", t("empty_title"), t("empty_desc"))

    def _on_row_selected(self, _box, row: Gtk.ListBoxRow | None) -> None:
        if self._populating or row is None:
            return
        index = row.get_index()
        if index >= len(self.visible_entries):
            return
        feed = core.FEEDS[self.current]
        entry = self.visible_entries[index]
        self.selected_id[feed.key] = entry.id
        self.show_entry(entry, feed)
        if self.get_visible():   # not while the window is hidden in the tray
            self.mark_read([entry.id])
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    def _show_status(self, icon: str, title: str, desc: str = "", spinner: bool = False) -> None:
        self.status.set_icon_name(None if spinner else icon)
        self.status.set_title(title)
        self.status.set_description(desc)
        self.status.set_child(self.spinner if spinner else None)
        self.stack.set_visible_child_name("status")

    def show_entry(self, entry: core.Entry, feed: core.Feed) -> None:
        self.current_entry = (entry, feed)
        self._set_entry_actions(bool(entry.link.startswith("http")))
        status = t(f"status_{feed.key}")
        self.reader_title.set_title(status)
        for cls in ("pill-new", "pill-passed", "pill-implemented", "pill-report"):
            self.pill.remove_css_class(cls)
        self.pill.add_css_class(f"pill-{feed.key}")
        self.pill.set_label(status)
        self.meta_label.set_label(
            f"{t('by', author=entry.author)} · {core.format_date(entry.published)}")
        self.title_label.set_label(entry.title)
        self.vote_btn.set_visible(feed.vote_button)
        self.post_status.set_visible(False)
        self._apply_detail(entry)
        if not entry.detail_loaded and entry.link.startswith("http"):
            self.post_status.set_label(t("loading_post"))
            self.post_status.set_visible(True)
            self._load_detail(entry)

        self.image_frame.set_visible(False)
        self.picture.set_paintable(None)
        if entry.images:
            self._load_image(entry.images[0], entry.id)

        self.stack.set_visible_child_name("entry")
        self.entry_scroller.get_vadjustment().set_value(0)
        self._update_read_button()

    def _load_image(self, url: str, entry_id: str) -> None:
        def apply(data: bytes) -> bool:
            # Ignore the result if another entry was selected in the meantime.
            if self.current_entry is None or self.current_entry[0].id != entry_id:
                return False
            try:
                texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
            except GLib.Error:
                return False
            self.picture.set_paintable(texture)
            self.image_frame.set_visible(True)
            return False

        def work() -> None:
            data = self.image_cache.get(url)
            if data is None:
                try:
                    import requests

                    resp = requests.get(url, headers={"User-Agent": core.USER_AGENT}, timeout=20)
                    resp.raise_for_status()
                    data = resp.content
                except Exception:
                    return
                self.image_cache[url] = data
            GLib.idle_add(apply, data)

        threading.Thread(target=work, daemon=True).start()

    # -- entry actions ---------------------------------------------------------------
    def _apply_detail(self, entry: core.Entry) -> None:
        markup = entry.full_markup or GLib.markup_escape_text(entry.summary)
        try:
            Pango.parse_markup(markup, -1, "\0")
        except GLib.Error:
            markup = GLib.markup_escape_text(entry.full_text or entry.summary)
        self.summary_label.set_markup(markup)

        _clear(self.poll_box)
        for poll in entry.polls:
            self.poll_box.append(self._poll_widget(poll))
        self.poll_box.set_visible(bool(entry.polls))

        if not entry.polls:
            self.votes_pill.set_visible(False)
            return
        self.votes_pill.set_label(self._poll_state(entry.polls[0]))
        self.votes_pill.set_visible(True)

    @staticmethod
    def _poll_state(poll: core.Poll) -> str:
        state = t("vote_closed") if poll.closed else t("vote_open")
        return f"{t('voters_n', n=poll.voters)} · {state}"

    def _poll_widget(self, poll: core.Poll) -> Gtk.Widget:
        card = Gtk.Box()
        card.add_css_class("card")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True,
                        margin_top=14, margin_bottom=14, margin_start=14, margin_end=14)
        card.append(inner)
        if poll.title:
            title = Gtk.Label(label=poll.title, xalign=0, wrap=True, selectable=True)
            title.add_css_class("heading")
            inner.append(title)
        for option in poll.options:
            percent = poll.percent(option)
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            head = Gtk.Box(spacing=8)
            head.append(Gtk.Label(label=option.label, xalign=0, hexpand=True, wrap=True))
            if percent is not None:
                count = Gtk.Label(label=f"{option.votes} · {percent:.0f}%")
                count.add_css_class("dim-label")
                head.append(count)
            row.append(head)
            if percent is not None:
                row.append(Gtk.ProgressBar(fraction=percent / 100.0))
            inner.append(row)
        foot = Gtk.Label(label=self._poll_state(poll), xalign=0)
        foot.add_css_class("dim-label")
        foot.add_css_class("caption")
        inner.append(foot)
        return card

    def _load_detail(self, entry: core.Entry) -> None:
        """Fetch the full post and vote count in the background."""
        def done(ok: bool) -> bool:
            if self.current_entry is None or self.current_entry[0] is not entry:
                return False  # another entry was selected meanwhile
            if ok:
                self.post_status.set_visible(False)
                self._apply_detail(entry)
                if entry.images and not self.image_frame.get_visible():
                    self._load_image(entry.images[0], entry.id)
            else:
                self.post_status.set_label(t("post_failed"))
            return False

        def work() -> None:
            try:
                core.fetch_topic(entry)
                ok = True
            except Exception:
                ok = False
            GLib.idle_add(done, ok)

        threading.Thread(target=work, daemon=True).start()

    def open_current(self, *_args) -> None:
        if self.current_entry and self.current_entry[0].link.startswith("http"):
            Gio.AppInfo.launch_default_for_uri(self.current_entry[0].link, None)

    def copy_link(self, *_args) -> None:
        if self.current_entry:
            self.get_clipboard().set_text(self.current_entry[0].link)
            self.toast(t("link_copied"))

    def send_current_entry(self, *_args) -> None:
        if not self.current_entry:
            return
        webhook = config.resolve_webhook(self.settings)
        if not webhook:
            self.toast(t("webhook_missing"))
            return
        entry, feed = self.current_entry
        if entry.id in self._sending:     # a second click while the first one is in flight
            return
        self._sending.add(entry.id)
        vote_url = entry.link if (feed.vote_button and entry.link.startswith("http")) else None
        item = {"id": entry.id, "embed": core.build_embed(entry, feed), "vote_url": vote_url}

        def work() -> None:
            message = t("send_failed")
            try:
                with self._state_lock:
                    path = config.state_path()
                    with core.state_lock(path):
                        state = core.load_state(path)
                        if entry.id in state["seen"]:   # sent before, by the app or a cron job
                            message = t("already_sent")
                        else:
                            def record(ids: list[str]) -> None:
                                core.mark_seen(state, ids)
                                core.save_state(path, state)
                            ok = core.post_to_discord(webhook, [item], log=lambda _m: None,
                                                      on_sent=record)
                            message = t("sent_one") if ok else t("send_failed")
            finally:
                GLib.idle_add(self._done_sending, entry.id, message)

        threading.Thread(target=work, daemon=True).start()

    def _done_sending(self, entry_id: str, message: str) -> bool:
        self._sending.discard(entry_id)
        return self.toast(message)

    # -- refresh -----------------------------------------------------------------------
    def _initial_refresh(self) -> bool:
        self.refresh()
        return False

    def refresh(self, *_args, auto: bool = False) -> None:
        if self.refreshing:
            return
        self.refreshing = True
        self._auto_refresh = auto
        self.refresh_btn.set_sensitive(False)
        if not self.visible_entries:
            self.populate_list()
        limit = self.settings.display_limit

        def work() -> None:
            results: dict[str, list[core.Entry]] = {}
            errors: dict[str, str] = {}
            for feed in core.FEEDS:
                try:
                    results[feed.key] = core.fetch_feed(feed, limit)
                except Exception as exc:
                    errors[feed.key] = str(exc)
            GLib.idle_add(self._on_refreshed, results, errors)

        threading.Thread(target=work, daemon=True).start()

    def _on_refreshed(self, results, errors) -> bool:
        auto, self._auto_refresh = self._auto_refresh, False
        self.refreshing = False
        self.last_refresh = time.monotonic()
        self.refresh_btn.set_sensitive(True)
        for key, fresh in results.items():
            loaded = {e.id: e for e in self.entries.get(key, []) if e.detail_loaded}
            for e in fresh:
                if e.id in loaded:
                    core.copy_detail(loaded[e.id], e)
        feed = core.FEEDS[self.current]
        old_ids = [e.id for e in self.visible_entries]
        self.entries.update(results)  # keep older data for feeds that failed
        self.errors = errors
        self.last_refresh_label.set_label(
            t("last_refresh", time=datetime.now().strftime("%H:%M")))
        if errors and not auto:
            self.toast(t("refresh_failed"))
        new_entries = self.entries.get(feed.key) or []
        if old_ids and old_ids == [e.id for e in new_entries] and feed.key not in errors:
            # Same list as before: keep the rows and the reading position.
            self.visible_entries = list(new_entries)
            if self.current_entry is not None:
                fresh_by_id = {e.id: e for e in new_entries}
                current, current_feed = self.current_entry
                self.current_entry = (fresh_by_id.get(current.id, current), current_feed)
        else:
            self.populate_list()
        self._update_unread()
        self._notify_new()
        return False

    # -- automatic refresh and notifications ---------------------------------------------
    def restart_auto_refresh(self) -> None:
        if self._auto_source:
            GLib.source_remove(self._auto_source)
            self._auto_source = 0
        minutes = self.settings.refresh_minutes
        if minutes > 0:
            self._auto_source = GLib.timeout_add_seconds(minutes * 60, self._auto_tick)

    def _auto_tick(self) -> bool:
        self.refresh(auto=True)
        return True   # keep the timer

    def _notify_new(self) -> None:
        quiet = self.get_visible() and self.is_active()   # the user is looking at the list
        picks = readstate.plan_notifications(
            self.entries, [f.key for f in core.FEEDS], self.read,
            enabled=self.settings.notifications, quiet=quiet)
        self.read.save()
        app = self.get_application()
        if picks and app is not None:
            app.notify_entries(picks)

    # -- read / unread ------------------------------------------------------------------------
    def mark_read(self, ids: list[str]) -> None:
        if self.read.mark_read(ids):
            self.read.save()
            for entry_id in ids:
                self._style_row(entry_id)
            self._update_unread()
            self._update_read_button()

    def mark_unread(self, ids: list[str]) -> None:
        if self.read.mark_unread(ids):
            self.read.save()
            for entry_id in ids:
                self._style_row(entry_id)
            self._update_unread()
            self._update_read_button()

    def mark_current_read(self) -> None:
        """The window is shown again: the entry on screen counts as seen."""
        if self.current_entry is not None:
            self.mark_read([self.current_entry[0].id])

    def toggle_read_current(self, *_args) -> None:
        if self.current_entry is None:
            return
        entry_id = self.current_entry[0].id
        if self.read.is_read(entry_id):
            self.mark_unread([entry_id])
        else:
            self.mark_read([entry_id])

    def mark_all_read(self, *_args) -> None:
        ids = [e.id for items in self.entries.values() for e in items]
        self.mark_read(ids)
        self.toast(t("all_read"))

    def _update_read_button(self) -> None:
        if self.current_entry is None:
            return
        read = self.read.is_read(self.current_entry[0].id)
        self.read_btn.set_icon_name("mail-unread-symbolic" if read else "mail-read-symbolic")
        self.read_btn.set_tooltip_text(t("mark_unread") if read else t("mark_read"))

    def _update_unread(self) -> None:
        """Rail badges, list subtitle and tray tooltip show the unread counts."""
        total = 0
        self.list_title.set_subtitle("")
        for index, feed in enumerate(core.FEEDS):
            items = self.entries.get(feed.key)
            if items is None:
                continue
            count = sum(1 for e in items if not self.read.is_read(e.id))
            total += count
            badge = self.nav_counts[feed.key]
            badge.set_label(str(count))
            badge.set_visible(count > 0)
            if index == self.current:
                self.list_title.set_subtitle(t("n_unread", n=count) if count else "")
        app = self.get_application()
        if app is not None:
            app.set_unread(total)

    def select_entry(self, feed_key: str, entry_id: str) -> None:
        """Show a given entry (clicked notification)."""
        index = next((i for i, f in enumerate(core.FEEDS) if f.key == feed_key), None)
        if index is None:
            return
        self.selected_id[feed_key] = entry_id
        if index == self.current:
            self.populate_list()
        else:
            self.rail_buttons[index].set_active(True)

    # -- discord (all new entries) -------------------------------------------------------
    def send_to_discord(self, *_args) -> None:
        webhook = config.resolve_webhook(self.settings)
        if not webhook:
            self.toast(t("webhook_missing"))
            return
        entries = {k: list(v) for k, v in self.entries.items()}
        limit = self.settings.discord_limit

        def work() -> None:
            with self._state_lock:
                path = config.state_path()
                with core.state_lock(path):
                    state = core.load_state(path)
                    items, _ids = core.new_items(entries, state, limit)
                    if not items:
                        GLib.idle_add(self.toast, t("nothing_new"))
                        return

                    def record(ids: list[str]) -> None:   # saved after every accepted message
                        core.mark_seen(state, ids)
                        core.save_state(path, state)
                    ok = core.post_to_discord(webhook, items, log=lambda _m: None, on_sent=record)
            GLib.idle_add(self.toast, t("sent_n", n=len(items)) if ok else t("send_failed"))

        threading.Thread(target=work, daemon=True).start()

    # -- background mode ------------------------------------------------------------------
    def _on_close_request(self, _win) -> bool:
        app = self.get_application()
        return bool(app and app.hide_to_tray())   # True: the window is only hidden

    def refresh_if_stale(self, max_age: float = 600.0) -> None:
        """Refresh when the window comes back after a long time in the tray."""
        if time.monotonic() - self.last_refresh > max_age:
            self.refresh()

    # -- misc ------------------------------------------------------------------------------
    def toast(self, message: str) -> bool:
        self.toasts.add_toast(Adw.Toast.new(message))
        return False

    def check_update(self, *_args) -> None:
        """Ask GitHub for the latest release (on request only) and report with a toast."""
        self.toast(t("update_checking"))

        def work() -> None:
            try:
                res = updates.check_for_update()
            except RuntimeError as exc:
                GLib.idle_add(self.toast, t("update_failed", e=exc))
            else:
                GLib.idle_add(self._show_update_result, res)

        threading.Thread(target=work, daemon=True).start()

    def _show_update_result(self, res: dict) -> bool:
        if not res["newer"]:
            return self.toast(t("update_none", v=res["current"]))
        toast = Adw.Toast.new(t("update_available", v=res["latest"]))
        toast.set_timeout(0)
        toast.set_button_label(t("update_download"))
        toast.connect("button-clicked",
                      lambda *_: Gio.AppInfo.launch_default_for_uri(res["url"], None))
        self.toasts.add_toast(toast)
        return False

    def show_preferences(self, *_args) -> None:
        PreferencesWindow(self, self.settings).present()

    def _debug_info(self) -> str:
        """Plain-text details to paste in a bug report (no webhook URL, home folder shortened)."""
        import platform

        def short(path: Path) -> str:
            return str(path).replace(str(Path.home()), "~")

        lines = [
            f"{APP_NAME} {__version__}",
            f"Python {platform.python_version()} on {platform.platform()}",
            f"GTK {Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}",
            f"libadwaita {Adw.get_major_version()}.{Adw.get_minor_version()}.{Adw.get_micro_version()}",
            f"Language: {self.settings.language}",
            "Discord webhook: " + ("configured" if config.resolve_webhook(self.settings) else "not configured"),
            f"Settings file: {short(config.settings_path())}",
            f"State file: {short(config.state_path())}",
        ]
        for feed in core.FEEDS:
            line = f"Feed {feed.key}: {len(self.entries.get(feed.key, []))} entries"
            if feed.key in self.errors:
                line += f" (last error: {self.errors[feed.key]})"
            lines.append(line)
        return "\n".join(lines)

    def show_about(self, *_args) -> None:
        if hasattr(Adw, "AboutDialog"):
            about = Adw.AboutDialog()
        else:  # libadwaita 1.4
            about = Adw.AboutWindow(transient_for=self, modal=True)
        about.set_application_name(APP_NAME)
        about.set_application_icon(APP_ID)
        about.set_developer_name(DEVELOPER)
        about.set_version(__version__)
        about.set_comments(t("about_comments"))
        about.set_website(REPO_URL)
        about.set_issue_url(REPO_URL + "/issues")
        about.set_copyright(f"\u00a9 2026 {DEVELOPER}")
        about.set_license_type(Gtk.License.MIT_X11)
        about.set_developers([f"{DEVELOPER} {DEVELOPER_URL}"])
        about.add_link(t("about_forum"), FORUM_URL)
        about.add_legal_section(t("about_legal_title"), None, Gtk.License.CUSTOM,
                                t("about_disclaimer"))
        about.set_debug_info(self._debug_info())
        about.set_debug_info_filename("wt-skunkworks-debug.txt")
        if isinstance(about, Adw.AboutDialog):
            about.present(self)
        else:
            about.present()


class BulletinApp(Adw.Application):
    def __init__(self, settings: config.Settings, background: bool = False):
        super().__init__(application_id=APP_ID)
        self.settings = settings
        self.window: MainWindow | None = None
        self.tray: Tray | None = None
        self._start_hidden = background   # --background: open in the tray, not as a window
        self._held = False
        self._unread = 0

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        show_action = Gio.SimpleAction.new("show-window", None)   # click on a notification
        show_action.connect("activate", lambda *_: self.show_window())
        self.add_action(show_action)
        entry_action = Gio.SimpleAction.new("show-entry", GLib.VariantType.new("s"))
        entry_action.connect("activate", self._on_show_entry)
        self.add_action(entry_action)
        self.set_accels_for_action("win.refresh", ["<primary>r", "F5"])
        self.set_accels_for_action("win.preferences", ["<primary>comma"])
        self.set_accels_for_action("app.quit", ["<primary>q"])

        display = Gdk.Display.get_default()
        provider = Gtk.CssProvider()
        if hasattr(provider, "load_from_string"):
            provider.load_from_string(CSS)
        else:
            provider.load_from_data(CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # Running from a source checkout: find the icon in ./data/icons.
        icons = Path(__file__).resolve().parent.parent / "data" / "icons"
        if icons.is_dir():
            Gtk.IconTheme.get_for_display(display).add_search_path(str(icons))
        Gtk.Window.set_default_icon_name(APP_ID)

    def do_activate(self) -> None:
        first = self.window is None
        if first:
            self.window = MainWindow(self, self.settings)
            self._sync_tray()
            if self._start_hidden and self.tray is not None:
                self._start_hidden = False
                self._hold()
                # The panel may start after us at login: give the tray a few seconds.
                self._wait_for_tray(10)
                return
        self.show_window()

    # -- background mode: tray icon, hiding instead of quitting ---------------------------
    def background_active(self) -> bool:
        return bool(self.settings.run_in_background and self.tray is not None and self.tray.available)

    def _hold(self) -> None:
        if not self._held:
            self._held = True
            self.hold()

    def _release(self) -> None:
        if self._held:
            self._held = False
            self.release()

    def _sync_tray(self) -> None:
        """Create or remove the tray icon to match the settings."""
        if self.settings.run_in_background and self.tray is None:
            icons = Path(__file__).resolve().parent.parent / "data" / "icons"
            tray = Tray(
                app_id=APP_ID, title="WT SkunkWorks", icon_name=APP_ID + "-symbolic",
                icon_theme_path=str(icons) if icons.is_dir() else "",
                items=[
                    TrayItem(t("tray_show"), self.show_window),
                    TrayItem(t("refresh"), lambda: self.window and self.window.refresh()),
                    TrayItem(t("check_update"), self._tray_check_update),
                    TrayItem(t("preferences"), self._tray_preferences),
                    TrayItem(),
                    TrayItem(t("quit"), self.quit),
                ],
                on_activate=self.toggle_window,
                on_availability_changed=self._tray_availability,
            )
            self.tray = tray if tray.start() else None
            self.set_unread(self._unread)
        elif not self.settings.run_in_background and self.tray is not None:
            self.tray.stop()
            self.tray = None
            self._release()
            self.show_window()   # never leave the app without any visible window

    def apply_settings(self) -> None:
        """Called when the preferences are closed."""
        self._sync_tray()
        if self.window is not None:
            self.window.restart_auto_refresh()

    def _wait_for_tray(self, attempts: int) -> None:
        def check() -> bool:
            if self.tray is not None and self.tray.available:
                return False                      # stay hidden in the tray
            if attempts <= 1 or self.tray is None:
                self.show_window()                # no tray after all: show the window
                return False
            self._wait_for_tray(attempts - 1)
            return False
        GLib.timeout_add_seconds(1, check)

    def _tray_availability(self, available: bool) -> None:
        # The tray host went away while the window is hidden: bring the window back.
        if not available and self.window is not None and not self.window.get_visible():
            self.show_window()

    # -- unread count and notifications --------------------------------------------------
    def set_unread(self, total: int) -> None:
        self._unread = total
        if self.tray is not None:
            self.tray.set_tooltip(t("n_unread", n=total) if total else "")

    def notify_entries(self, picks: list) -> None:
        """Desktop notifications for [(feed key, entry), ...]; a click opens the entry."""
        icon = Gio.ThemedIcon.new(APP_ID)
        if len(picks) <= 3:
            for key, entry in picks:
                note = Gio.Notification.new(entry.title)
                note.set_body(t(f"status_{key}"))
                note.set_icon(icon)
                note.set_default_action_and_target_value(
                    "app.show-entry", GLib.Variant("s", f"{key}\n{entry.id}"))
                self.send_notification(f"entry-{entry.id}", note)
        else:
            note = Gio.Notification.new(t("notify_many", n=len(picks)))
            note.set_body("\n".join(e.title for _key, e in picks[:3]) + "\n…")
            note.set_icon(icon)
            note.set_default_action("app.show-window")
            self.send_notification("new-entries", note)

    def _on_show_entry(self, _action, param) -> None:
        self.show_window()
        key, _sep, entry_id = param.get_string().partition("\n")
        if self.window is not None:
            self.window.select_entry(key, entry_id)

    def hide_to_tray(self) -> bool:
        """Close request of the window: hide it when the tray can bring it back."""
        if not self.background_active() or self.window is None:
            return False
        self._hold()
        self.window.set_visible(False)
        return True

    def show_window(self, *_args) -> None:
        if self.window is None:
            return
        self._release()
        self.window.present()
        self.window.mark_current_read()
        self.window.refresh_if_stale()

    def toggle_window(self) -> None:
        if self.window is not None and self.window.get_visible() and self.window.is_active() \
                and self.background_active():
            self.hide_to_tray()
        else:
            self.show_window()

    def _tray_check_update(self) -> None:
        self.show_window()
        if self.window is not None:
            self.window.check_update()

    def _tray_preferences(self) -> None:
        self.show_window()
        if self.window is not None:
            self.window.show_preferences()


def run(background: bool = False) -> int:
    settings = config.load_settings()
    set_language(settings.language)
    # Pass only argv[0]: our own CLI flags must not reach GApplication.
    return BulletinApp(settings, background).run(sys.argv[:1])
