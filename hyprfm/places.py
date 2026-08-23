"""Sidebar with places, user bookmarks and mounted devices."""

import os

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango

from . import config

_SPECIAL_DIRS = [
    (GLib.UserDirectory.DIRECTORY_DOCUMENTS, "folder-documents-symbolic"),
    (GLib.UserDirectory.DIRECTORY_DOWNLOAD, "folder-download-symbolic"),
    (GLib.UserDirectory.DIRECTORY_MUSIC, "folder-music-symbolic"),
    (GLib.UserDirectory.DIRECTORY_PICTURES, "folder-pictures-symbolic"),
    (GLib.UserDirectory.DIRECTORY_VIDEOS, "folder-videos-symbolic"),
    (GLib.UserDirectory.DIRECTORY_DESKTOP, "user-desktop-symbolic"),
]


class Places(Gtk.ScrolledWindow):
    def __init__(self, win):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.win = win
        self.listbox = Gtk.ListBox()
        self.listbox.add_css_class("navigation-sidebar")
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.connect("row-activated", self._on_row_activated)
        self.set_child(self.listbox)

        self.monitor = Gio.VolumeMonitor.get()
        for signal in ("mount-added", "mount-removed", "mount-changed"):
            self.monitor.connect(signal, lambda *a: self.refresh())

        self.refresh()

    def refresh(self):
        while (row := self.listbox.get_first_child()) is not None:
            self.listbox.remove(row)

        self._add_header("Places")
        self._add_row("Home", "user-home-symbolic", os.path.expanduser("~"))
        for special, icon in _SPECIAL_DIRS:
            path = GLib.get_user_special_dir(special)
            if path and os.path.isdir(path) and path != os.path.expanduser("~"):
                self._add_row(os.path.basename(path), icon, path)

        bookmarks = config.get().get("bookmarks", [])
        if bookmarks:
            self._add_header("Bookmarks")
            for bm in bookmarks:
                path = os.path.expanduser(bm.get("path", ""))
                name = bm.get("name") or os.path.basename(path) or path
                icon = bm.get("icon", "folder-symbolic")
                if path:
                    self._add_row(name, icon, path)

        self._add_header("Devices")
        self._add_row("File System", "drive-harddisk-system-symbolic", "/")
        for mount in self.monitor.get_mounts():
            root = mount.get_root()
            path = root.get_path()
            if path and path != "/":
                self._add_row(
                    mount.get_name(), "drive-removable-media-symbolic", path
                )

    def _add_header(self, title):
        label = Gtk.Label(label=title, xalign=0)
        label.add_css_class("hyprfm-sidebar-heading")
        row = Gtk.ListBoxRow(child=label)
        row.set_activatable(False)
        row.set_selectable(False)
        self.listbox.append(row)

    def _add_row(self, name, icon, path):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.append(Gtk.Image.new_from_icon_name(icon))
        label = Gtk.Label(label=name, xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(label)
        row = Gtk.ListBoxRow(child=box)
        row._path = path
        row.set_tooltip_text(path)
        self.listbox.append(row)

    def _on_row_activated(self, _lb, row):
        if getattr(row, "_path", None):
            self.win.navigate_active(row._path)
