"""System tray icon through the StatusNotifierItem D-Bus protocol (no GTK needed).

GTK 4 has no tray API, so the icon is exported directly on the session bus:
``org.kde.StatusNotifierItem`` for the icon and ``com.canonical.dbusmenu`` for
its context menu. KDE Plasma, Xfce, Cinnamon, MATE, LXQt, Budgie and the other
desktops with a StatusNotifier host show it; GNOME needs the "AppIndicator and
KStatusNotifierItem Support" extension. ``Tray.available`` tells whether a host
is listening, so the application can fall back to quitting when the window is
closed instead of disappearing without a way back.
"""

from __future__ import annotations

import itertools
import os
from dataclasses import dataclass
from typing import Callable, Optional

from gi.repository import Gio, GLib

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"

_SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="u" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <method name="ContextMenu"><arg type="i" name="x" direction="in"/><arg type="i" name="y" direction="in"/></method>
    <method name="Activate"><arg type="i" name="x" direction="in"/><arg type="i" name="y" direction="in"/></method>
    <method name="SecondaryActivate"><arg type="i" name="x" direction="in"/><arg type="i" name="y" direction="in"/></method>
    <method name="Scroll"><arg type="i" name="delta" direction="in"/><arg type="s" name="orientation" direction="in"/></method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewAttentionIcon"/>
    <signal name="NewOverlayIcon"/>
    <signal name="NewToolTip"/>
    <signal name="NewStatus"><arg type="s" name="status"/></signal>
  </interface>
</node>
"""

_MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/>
      <arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/>
      <arg type="(ia{sv}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{sv})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="name" direction="in"/>
      <arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" name="events" direction="in"/>
      <arg type="ai" name="idsNotFound" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/>
      <arg type="b" name="needUpdate" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="ai" name="updatesNeeded" direction="out"/>
      <arg type="ai" name="idsNotFound" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
    <signal name="LayoutUpdated"><arg type="u" name="revision"/><arg type="i" name="parent"/></signal>
    <signal name="ItemActivationRequested"><arg type="i" name="id"/><arg type="u" name="timestamp"/></signal>
  </interface>
</node>
"""

_counter = itertools.count(1)


@dataclass(frozen=True)
class TrayItem:
    """One entry of the context menu. ``callback=None`` makes a separator."""
    label: str = ""
    callback: Optional[Callable[[], None]] = None


class Tray:
    def __init__(self, *, app_id: str, title: str, icon_name: str, items: list[TrayItem],
                 on_activate: Callable[[], None], icon_theme_path: str = "",
                 on_availability_changed: Optional[Callable[[bool], None]] = None):
        self.app_id = app_id
        self.title = title
        self.icon_name = icon_name
        self.icon_theme_path = icon_theme_path
        self.items = items
        self.on_activate = on_activate
        self.on_availability_changed = on_availability_changed
        self.available = False        # a StatusNotifier host is listening
        self.tooltip = ""             # second line of the hover tooltip
        self._conn: Optional[Gio.DBusConnection] = None
        self._service = ""
        self._reg_ids: list[int] = []
        self._name_id = 0
        self._watch_id = 0
        self._sub_id = 0
        self._name_acquired = False
        self._watcher_present = False

    # -- life cycle -----------------------------------------------------------------
    def start(self) -> bool:
        """Export the icon on the session bus. Returns False when there is no bus."""
        if self._conn is not None:
            return True
        try:
            conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return False
        self._conn = conn
        self._service = f"org.kde.StatusNotifierItem-{os.getpid()}-{next(_counter)}"
        try:
            self._reg_ids.append(conn.register_object(
                ITEM_PATH, Gio.DBusNodeInfo.new_for_xml(_SNI_XML).interfaces[0],
                self._sni_call, self._sni_get, None))
            self._reg_ids.append(conn.register_object(
                MENU_PATH, Gio.DBusNodeInfo.new_for_xml(_MENU_XML).interfaces[0],
                self._menu_call, self._menu_get, None))
        except GLib.Error:
            self.stop()
            return False
        self._name_id = Gio.bus_own_name_on_connection(
            conn, self._service, Gio.BusNameOwnerFlags.NONE, self._name_acquired_cb, None)
        self._watch_id = Gio.bus_watch_name_on_connection(
            conn, WATCHER_NAME, Gio.BusNameWatcherFlags.NONE,
            self._watcher_appeared, self._watcher_vanished)
        self._sub_id = conn.signal_subscribe(
            WATCHER_NAME, WATCHER_NAME, "StatusNotifierHostRegistered", WATCHER_PATH,
            None, Gio.DBusSignalFlags.NONE, lambda *_: self._refresh_available())
        return True

    def stop(self) -> None:
        conn, self._conn = self._conn, None
        if conn is None:
            return
        if self._sub_id:
            conn.signal_unsubscribe(self._sub_id)
        if self._watch_id:
            Gio.bus_unwatch_name(self._watch_id)
        if self._name_id:
            Gio.bus_unown_name(self._name_id)
        for reg_id in self._reg_ids:
            conn.unregister_object(reg_id)
        self._reg_ids.clear()
        self._sub_id = self._watch_id = self._name_id = 0
        self._name_acquired = self._watcher_present = False
        self._set_available(False)

    # -- registration with the watcher ---------------------------------------------------
    def _name_acquired_cb(self, _conn, _name) -> None:
        self._name_acquired = True
        self._register()

    def _watcher_appeared(self, _conn, _name, _owner) -> None:
        self._watcher_present = True
        self._register()
        self._refresh_available()

    def _watcher_vanished(self, _conn, _name) -> None:
        self._watcher_present = False
        self._set_available(False)

    def _register(self) -> None:
        # The watcher reads the item from its bus name, which must be ours already.
        if self._conn is None or not (self._name_acquired and self._watcher_present):
            return
        self._conn.call(WATCHER_NAME, WATCHER_PATH, WATCHER_NAME, "RegisterStatusNotifierItem",
                        GLib.Variant("(s)", (self._service,)), None,
                        Gio.DBusCallFlags.NONE, 2000, None, self._register_done)

    def _register_done(self, conn, result) -> None:
        try:
            conn.call_finish(result)
        except GLib.Error:
            self._set_available(False)
            return
        self._refresh_available()

    def _refresh_available(self) -> None:
        if self._conn is None or not self._watcher_present:
            self._set_available(False)
            return
        self._conn.call(WATCHER_NAME, WATCHER_PATH, "org.freedesktop.DBus.Properties", "Get",
                        GLib.Variant("(ss)", (WATCHER_NAME, "IsStatusNotifierHostRegistered")),
                        GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 2000, None,
                        self._host_done)

    def _host_done(self, conn, result) -> None:
        try:
            value = conn.call_finish(result).get_child_value(0).get_variant()
            self._set_available(bool(value.get_boolean()))
        except GLib.Error:
            self._set_available(False)

    def _set_available(self, value: bool) -> None:
        if value != self.available:
            self.available = value
            if self.on_availability_changed:
                self.on_availability_changed(value)

    def set_tooltip(self, text: str) -> None:
        """Change the hover tooltip (e.g. the number of unread entries)."""
        if text == self.tooltip:
            return
        self.tooltip = text
        if self._conn is not None:
            try:
                self._conn.emit_signal(None, ITEM_PATH, "org.kde.StatusNotifierItem",
                                       "NewToolTip", None)
            except GLib.Error:
                pass

    # -- StatusNotifierItem ---------------------------------------------------------------
    def _sni_get(self, _conn, _sender, _path, _iface, name):
        v = GLib.Variant
        props = {
            "Category": lambda: v("s", "ApplicationStatus"),
            "Id": lambda: v("s", self.app_id),
            "Title": lambda: v("s", self.title),
            "Status": lambda: v("s", "Active"),
            "WindowId": lambda: v("u", 0),
            "IconName": lambda: v("s", self.icon_name),
            "IconPixmap": lambda: v("a(iiay)", []),
            "OverlayIconName": lambda: v("s", ""),
            "OverlayIconPixmap": lambda: v("a(iiay)", []),
            "AttentionIconName": lambda: v("s", ""),
            "AttentionIconPixmap": lambda: v("a(iiay)", []),
            "AttentionMovieName": lambda: v("s", ""),
            "ToolTip": lambda: v("(sa(iiay)ss)", ("", [], self.title, self.tooltip)),
            "ItemIsMenu": lambda: v("b", False),
            "Menu": lambda: v("o", MENU_PATH),
            "IconThemePath": lambda: v("s", self.icon_theme_path),
        }
        return props[name]() if name in props else None

    def _sni_call(self, _conn, _sender, _path, _iface, method, _params, invocation) -> None:
        if method == "Activate":
            self._later(self.on_activate)
        # ContextMenu, SecondaryActivate and Scroll: nothing to do (the host draws the menu).
        invocation.return_value(None)

    # -- dbusmenu -------------------------------------------------------------------------
    @staticmethod
    def _escape(label: str) -> str:
        return label.replace("_", "__")   # "_" marks a mnemonic in dbusmenu labels

    def _item_props(self, index: int) -> dict:
        item = self.items[index]
        if item.callback is None:
            return {"type": GLib.Variant("s", "separator"), "visible": GLib.Variant("b", True)}
        return {"label": GLib.Variant("s", self._escape(item.label)),
                "enabled": GLib.Variant("b", True), "visible": GLib.Variant("b", True)}

    def _node_tuple(self, item_id: int, depth: int) -> tuple:
        """(id, properties, children) of a menu node; depth 0 leaves the children out."""
        if item_id == 0:
            children = []
            if depth != 0:
                children = [GLib.Variant("(ia{sv}av)", self._node_tuple(i + 1, 0))
                            for i in range(len(self.items))]
            return (0, {"children-display": GLib.Variant("s", "submenu")}, children)
        return (item_id, self._item_props(item_id - 1), [])

    def _valid(self, item_id: int) -> bool:
        return 0 <= item_id <= len(self.items)

    def _activate_item(self, item_id: int) -> bool:
        if 1 <= item_id <= len(self.items) and self.items[item_id - 1].callback:
            self._later(self.items[item_id - 1].callback)
            return True
        return False

    def _menu_get(self, _conn, _sender, _path, _iface, name):
        v = GLib.Variant
        return {"Version": v("u", 3), "TextDirection": v("s", "ltr"),
                "Status": v("s", "normal"), "IconThemePath": v("as", [])}.get(name)

    def _menu_call(self, _conn, _sender, _path, _iface, method, params, invocation) -> None:
        v = GLib.Variant
        args = params.unpack()
        if method == "GetLayout":
            parent, depth, _names = args
            if not self._valid(parent):
                invocation.return_dbus_error("com.canonical.dbusmenu.Error", "unknown item")
                return
            invocation.return_value(v("(u(ia{sv}av))", (1, self._node_tuple(parent, depth))))
        elif method == "GetGroupProperties":
            ids = [i for i in args[0] if self._valid(i)] or list(range(len(self.items) + 1))
            out = [(i, {"children-display": v("s", "submenu")} if i == 0 else self._item_props(i - 1))
                   for i in ids]
            invocation.return_value(v("(a(ia{sv}))", (out,)))
        elif method == "GetProperty":
            item_id, name = args
            props = ({"children-display": v("s", "submenu")} if item_id == 0
                     else self._item_props(item_id - 1)) if self._valid(item_id) else {}
            if name not in props:
                invocation.return_dbus_error("com.canonical.dbusmenu.Error", "unknown property")
                return
            invocation.return_value(v("(v)", (props[name],)))
        elif method == "Event":
            item_id, event, _data, _time = args
            if event == "clicked":
                self._activate_item(item_id)
            invocation.return_value(None)
        elif method == "EventGroup":
            missing = []
            for item_id, event, _data, _time in args[0]:
                if not self._valid(item_id):
                    missing.append(item_id)
                elif event == "clicked":
                    self._activate_item(item_id)
            invocation.return_value(v("(ai)", (missing,)))
        elif method == "AboutToShow":
            invocation.return_value(v("(b)", (False,)))
        elif method == "AboutToShowGroup":
            invocation.return_value(v("(aiai)", ([], [i for i in args[0] if not self._valid(i)])))
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    @staticmethod
    def _later(callback: Callable[[], None]) -> None:
        """Run a menu action after the D-Bus reply was sent (a Quit would cut it short)."""
        def run() -> bool:
            try:
                callback()
            except Exception as exc:   # never let a menu action kill the main loop
                print(f"[ERROR] Tray action failed: {exc}")
            return False
        GLib.idle_add(run)
