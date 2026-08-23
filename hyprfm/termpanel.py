"""Embedded terminal panel (F4, like Dolphin). Uses VTE when available and
falls back to a hint page when the gtk4 VTE bindings are not installed."""

import os
import shlex

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

VTE_AVAILABLE = False
try:
    gi.require_version("Vte", "3.91")
    from gi.repository import Vte

    VTE_AVAILABLE = True
except (ValueError, ImportError):
    Vte = None

from gi.repository import Adw, GLib, Gtk

from . import config


class TerminalPanel(Gtk.Box):
    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.add_css_class("hyprfm-terminal")
        self.terminal = None
        self._spawned = False

        if VTE_AVAILABLE:
            self.terminal = Vte.Terminal()
            self.terminal.set_vexpand(True)
            self.terminal.set_scrollback_lines(10000)
            self.terminal.connect("child-exited", self._on_child_exited)
            scroll = Gtk.ScrolledWindow(child=self.terminal)
            scroll.set_vexpand(True)
            self.append(scroll)
        else:
            page = Adw.StatusPage(
                title="Embedded terminal unavailable",
                description=(
                    "Install the GTK4 VTE bindings to enable it "
                    "(Arch: sudo pacman -S vte4). "
                    "Shift+F4 opens an external terminal here instead."
                ),
                icon_name="utilities-terminal-symbolic",
            )
            page.add_css_class("compact")
            page.set_vexpand(True)
            self.append(page)

    def ensure_spawned(self, cwd):
        if not VTE_AVAILABLE or self._spawned:
            return
        self._spawned = True
        shell = os.environ.get("SHELL", "/bin/sh")
        self.terminal.spawn_async(
            Vte.PtyFlags.DEFAULT,
            cwd,
            [shell],
            None,
            GLib.SpawnFlags.DEFAULT,
            None,
            None,
            -1,
            None,
            None,
        )

    def _on_child_exited(self, _term, _status):
        self._spawned = False
        self.win.hide_terminal_panel()

    def sync_directory(self, path):
        """cd the embedded shell to path (Dolphin-style location sync)."""
        if (
            VTE_AVAILABLE
            and self._spawned
            and self.get_visible()
            and config.general("terminal_sync")
            and path
        ):
            self.terminal.feed_child(
                f" cd {shlex.quote(path)}\n".encode()
            )

    def focus_terminal(self):
        if self.terminal is not None:
            self.terminal.grab_focus()
