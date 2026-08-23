"""File operations. Heavy work runs in a background thread; completion is
reported back on the main loop via GLib.idle_add."""

import os
import shlex
import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib


def unique_target(dest_dir, name):
    """Return a path in dest_dir that does not exist yet, Nautilus-style."""
    target = os.path.join(dest_dir, name)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(name)
    if os.path.isdir(target):
        stem, ext = name, ""
    n = 1
    while True:
        suffix = " (copy)" if n == 1 else f" (copy {n})"
        candidate = os.path.join(dest_dir, f"{stem}{suffix}{ext}")
        if not os.path.exists(candidate):
            return candidate
        n += 1


def transfer(files, dest_dir, move, on_done):
    """Copy or move a list of Gio.File into dest_dir (a path string).

    on_done(errors: list[str]) is called on the main loop.
    """
    paths = [f.get_path() for f in files if f.get_path()]

    def worker():
        errors = []
        for src in paths:
            try:
                base = os.path.basename(src)
                dest_real = os.path.realpath(dest_dir)
                src_real = os.path.realpath(src)
                if os.path.isdir(src_real) and (
                    dest_real == src_real
                    or dest_real.startswith(src_real + os.sep)
                ):
                    errors.append(f"Cannot copy '{base}' into itself")
                    continue
                if move:
                    if os.path.dirname(src_real) == dest_real:
                        continue  # moving to same place is a no-op
                    target = os.path.join(dest_dir, base)
                    if os.path.exists(target):
                        target = unique_target(dest_dir, base)
                    shutil.move(src, target)
                else:
                    target = unique_target(dest_dir, base)
                    if os.path.isdir(src) and not os.path.islink(src):
                        shutil.copytree(src, target, symlinks=True)
                    else:
                        shutil.copy2(src, target, follow_symlinks=False)
            except OSError as e:
                errors.append(str(e))
        GLib.idle_add(on_done, errors)

    threading.Thread(target=worker, daemon=True).start()


def delete(files, on_done):
    """Permanently delete files/directories in a background thread."""
    paths = [f.get_path() for f in files if f.get_path()]

    def worker():
        errors = []
        for path in paths:
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except OSError as e:
                errors.append(str(e))
        GLib.idle_add(on_done, errors)

    threading.Thread(target=worker, daemon=True).start()


def trash(files):
    """Move files to trash. Returns a list of error strings."""
    errors = []
    for f in files:
        try:
            f.trash(None)
        except GLib.Error as e:
            errors.append(e.message)
    return errors


def rename(gfile, new_name):
    """Rename a single file. Returns error string or None."""
    try:
        gfile.set_display_name(new_name, None)
        return None
    except GLib.Error as e:
        return e.message


def make_directory(parent_dir, name):
    try:
        Gio.File.new_for_path(os.path.join(parent_dir, name)).make_directory(None)
        return None
    except GLib.Error as e:
        return e.message


def make_file(parent_dir, name):
    try:
        Gio.File.new_for_path(os.path.join(parent_dir, name)).create(
            Gio.FileCreateFlags.NONE, None
        )
        return None
    except GLib.Error as e:
        return e.message


def open_terminal(command, cwd):
    try:
        subprocess.Popen(
            shlex.split(command), cwd=cwd, start_new_session=True
        )
        return None
    except OSError as e:
        return str(e)


def run_custom_action(command, files, cwd):
    """Run a custom action command. Placeholders: %f first file, %F all
    files, %d current directory."""
    paths = [f.get_path() for f in files if f.get_path()]
    argv = []
    for token in shlex.split(command):
        if token == "%f":
            if paths:
                argv.append(paths[0])
        elif token == "%F":
            argv.extend(paths)
        elif token == "%d":
            argv.append(cwd)
        else:
            argv.append(token)
    try:
        subprocess.Popen(argv, cwd=cwd, start_new_session=True)
        return None
    except OSError as e:
        return str(e)
