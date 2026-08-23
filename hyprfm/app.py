"""Application entry point: CSS/theme handling and keybinding setup."""

import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from . import APP_ID, config
from .window import Window


def _load_provider(css, priority):
    provider = Gtk.CssProvider()
    try:
        provider.load_from_string(css)
    except AttributeError:  # PyGObject < 3.46
        provider.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, priority
    )
    return provider


class HyprFM(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN
        )
        self.clip_files = []
        self.clip_cut = False
        self._theme_providers = []

    def do_startup(self):
        Adw.Application.do_startup(self)
        config.ensure_user_config()
        config.load()

        base_css = os.path.join(config.DATA_DIR, "style.css")
        with open(base_css, encoding="utf-8") as f:
            _load_provider(f.read(), Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.apply_theme()
        self.apply_accels()

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            win = Window(self)
        win.present()
        if config.load_error():
            win.toast(f"Config error, using defaults: {config.load_error()}")

    def do_open(self, files, _n, _hint):
        path = files[0].get_path() if files else None
        win = Window(self, path=path)
        win.present()

    def apply_theme(self):
        """(Re)apply config-driven CSS: accent color, font, inline css and
        the user's style.css."""
        display = Gdk.Display.get_default()
        for provider in self._theme_providers:
            Gtk.StyleContext.remove_provider_for_display(display, provider)
        self._theme_providers = []

        accent = config.appearance("accent")
        css = (
            f"@define-color accent_bg_color {accent};\n"
            f"@define-color accent_color {accent};\n"
        )
        font = config.appearance("font")
        if font:
            css += f'window.hyprfm {{ font-family: "{font}"; }}\n'
        css += config.appearance("css") or ""
        self._theme_providers.append(
            _load_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        )

        if os.path.exists(config.USER_CSS_FILE):
            with open(config.USER_CSS_FILE, encoding="utf-8") as f:
                self._theme_providers.append(
                    _load_provider(f.read(), Gtk.STYLE_PROVIDER_PRIORITY_USER)
                )

    def apply_accels(self):
        for name, accel in config.get()["keybindings"].items():
            if accel:
                self.set_accels_for_action(f"win.{name}", [accel])


def main():
    app = HyprFM()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
