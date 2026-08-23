"""Dialogs: text prompts, batch rename, properties, shortcuts overview."""

import os
import re
import stat

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango

from . import config, ops


def prompt_text(parent, heading, initial, accept_label, callback):
    """Ask for a single line of text; callback(text) on accept."""
    dialog = Adw.AlertDialog(heading=heading)
    entry = Gtk.Entry(text=initial)
    entry.set_activates_default(True)
    dialog.set_extra_child(entry)
    dialog.add_response("cancel", "Cancel")
    dialog.add_response("accept", accept_label)
    dialog.set_response_appearance("accept", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("accept")
    dialog.set_close_response("cancel")

    def on_response(_d, response):
        text = entry.get_text().strip()
        if response == "accept" and text:
            callback(text)

    dialog.connect("response", on_response)
    dialog.present(parent)
    entry.grab_focus()


def confirm(parent, heading, body, accept_label, callback):
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("cancel", "Cancel")
    dialog.add_response("accept", accept_label)
    dialog.set_response_appearance("accept", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    dialog.connect(
        "response", lambda _d, r: callback() if r == "accept" else None
    )
    dialog.present(parent)


def apply_rename_pattern(pattern, names):
    """Compute new names from a Dolphin-style pattern.

    '#' runs become zero-padded counters, '{name}' inserts the original
    name without extension. Extensions are always preserved.
    """
    results = []
    for i, name in enumerate(names, start=1):
        stem, ext = os.path.splitext(name)
        if name.startswith(".") and not stem:
            stem, ext = name, ""
        new = pattern.replace("{name}", stem)
        if "#" in new:
            new = re.sub(r"#+", lambda m: str(i).zfill(len(m.group())), new)
        elif len(names) > 1:
            new = f"{new} {i}"
        results.append(new + ext)
    return results


def batch_rename(parent_window, files):
    """Dolphin-style batch rename with live preview."""
    names = [f.get_basename() for f in files]

    dialog = Adw.Dialog(title="Batch Rename", content_width=520, content_height=480)
    toolbar = Adw.ToolbarView()
    header = Adw.HeaderBar()
    rename_btn = Gtk.Button(label="Rename")
    rename_btn.add_css_class("suggested-action")
    header.pack_end(rename_btn)
    toolbar.add_top_bar(header)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    for m in ("set_margin_top", "set_margin_bottom", "set_margin_start", "set_margin_end"):
        getattr(box, m)(14)

    entry = Gtk.Entry(text="{name}")
    box.append(entry)
    hint = Gtk.Label(
        label="# = counter (## pads to 2 digits), {name} = original name. "
        "Extensions are kept.",
        xalign=0,
    )
    hint.add_css_class("dim-label")
    hint.add_css_class("caption")
    hint.set_wrap(True)
    box.append(hint)

    preview = Gtk.ListBox()
    preview.set_selection_mode(Gtk.SelectionMode.NONE)
    preview.add_css_class("boxed-list")
    scroll = Gtk.ScrolledWindow(child=preview, vexpand=True)
    box.append(scroll)

    def rebuild_preview(*_a):
        while (row := preview.get_first_child()) is not None:
            preview.remove(row)
        for old, new in zip(names, apply_rename_pattern(entry.get_text(), names)):
            label = Gtk.Label(label=f"{old}   →   {new}", xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.set_margin_start(8)
            preview.append(Gtk.ListBoxRow(child=label, activatable=False))

    entry.connect("changed", rebuild_preview)
    rebuild_preview()

    def do_rename(*_a):
        new_names = apply_rename_pattern(entry.get_text(), names)
        errors = []
        for gfile, new_name in zip(files, new_names):
            if new_name != gfile.get_basename():
                err = ops.rename(gfile, new_name)
                if err:
                    errors.append(err)
        dialog.close()
        if errors:
            parent_window.toast(errors[0])
        else:
            parent_window.toast(f"Renamed {len(files)} files")

    rename_btn.connect("clicked", do_rename)
    entry.connect("activate", do_rename)

    toolbar.set_content(box)
    dialog.set_child(toolbar)
    dialog.present(parent_window)
    entry.grab_focus()


def properties(parent_window, gfile):
    try:
        info = gfile.query_info(
            "standard::*,time::modified,owner::user,unix::mode",
            Gio.FileQueryInfoFlags.NONE,
            None,
        )
    except GLib.Error as e:
        parent_window.toast(e.message)
        return

    dialog = Adw.Dialog(title="Properties", content_width=420)
    toolbar = Adw.ToolbarView()
    toolbar.add_top_bar(Adw.HeaderBar())

    page = Adw.PreferencesPage()
    group = Adw.PreferencesGroup()
    page.add(group)

    is_dir = info.get_file_type() == Gio.FileType.DIRECTORY
    content_type = info.get_content_type() or ""
    rows = [
        ("Name", info.get_display_name()),
        ("Type", Gio.content_type_get_description(content_type) if content_type else "Unknown"),
        ("Location", os.path.dirname(gfile.get_path() or "")),
    ]
    if not is_dir:
        rows.append(("Size", GLib.format_size(info.get_size())))
    dt = info.get_modification_date_time()
    if dt:
        rows.append(("Modified", dt.format("%c")))
    mode = info.get_attribute_uint32("unix::mode")
    if mode:
        rows.append(("Permissions", f"{stat.filemode(mode)}  ({mode & 0o7777:o})"))
    owner = info.get_attribute_string("owner::user")
    if owner:
        rows.append(("Owner", owner))

    for title, value in rows:
        row = Adw.ActionRow(title=title, subtitle=str(value))
        row.add_css_class("property")
        group.add(row)

    toolbar.set_content(page)
    dialog.set_child(toolbar)
    dialog.present(parent_window)


def shortcuts(parent_window):
    """Show the configured keybindings (reflects the user's config)."""
    dialog = Adw.Dialog(title="Keyboard Shortcuts", content_width=440, content_height=560)
    toolbar = Adw.ToolbarView()
    toolbar.add_top_bar(Adw.HeaderBar())

    page = Adw.PreferencesPage()
    group = Adw.PreferencesGroup(
        description="Edit these in ~/.config/hyprfm/config.toml under [keybindings]"
    )
    page.add(group)

    for action, accel in sorted(config.get()["keybindings"].items()):
        row = Adw.ActionRow(title=action.replace("-", " ").title())
        label = Gtk.Label(label=accel)
        label.add_css_class("dim-label")
        label.add_css_class("numeric")
        row.add_suffix(label)
        group.add(row)

    toolbar.set_content(page)
    dialog.set_child(toolbar)
    dialog.present(parent_window)
