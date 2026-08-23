"""Main window: header bar, tabs, split view, sidebar, terminal panel and
all window-level actions (which operate on the active pane)."""

import fnmatch
import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from . import __version__, config, dialogs, ops
from .pane import FilePane, info_file, info_is_dir
from .places import Places
from .termpanel import TerminalPanel


class TabContent(Gtk.Paned):
    """One tab: a single pane, or two panes in split view."""

    def __init__(self, win, path):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.win = win
        self.pane1 = self._new_pane(path)
        self.pane2 = None
        self.set_start_child(self.pane1)
        self.set_shrink_start_child(False)
        self.set_shrink_end_child(False)

    def _new_pane(self, path):
        pane = FilePane(self.win, path)
        pane.on_location_changed = self.win.on_pane_location_changed
        return pane

    @property
    def panes(self):
        return [p for p in (self.pane1, self.pane2) if p is not None]

    def toggle_split(self):
        if self.pane2 is None:
            self.pane2 = self._new_pane(self.pane1.current_dir)
            self.set_end_child(self.pane2)
            self.win.set_active_pane(self.pane2)
        else:
            if self.win.active_pane is self.pane2:
                self.win.set_active_pane(self.pane1)
            self.set_end_child(None)
            self.pane2 = None


class Window(Adw.ApplicationWindow):
    def __init__(self, app, path=None):
        cfg = config.get()
        super().__init__(
            application=app,
            title="hyprfm",
            default_width=cfg["window"]["width"],
            default_height=cfg["window"]["height"],
        )
        self.add_css_class("hyprfm")
        self.active_pane = None

        self._install_actions()

        # --- header bar
        header = Adw.HeaderBar()
        nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        nav_box.add_css_class("linked")
        for icon, action, tip in (
            ("go-previous-symbolic", "win.back", "Back"),
            ("go-next-symbolic", "win.forward", "Forward"),
            ("go-up-symbolic", "win.up", "Up"),
        ):
            btn = Gtk.Button(icon_name=icon)
            btn.set_action_name(action)
            btn.set_tooltip_text(tip)
            nav_box.append(btn)
        header.pack_start(nav_box)

        self.window_title = Adw.WindowTitle(title="hyprfm")
        header.set_title_widget(self.window_title)

        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_btn.set_menu_model(self._build_main_menu())
        header.pack_end(menu_btn)

        split_btn = Gtk.Button(icon_name="view-dual-symbolic")
        split_btn.set_action_name("win.split")
        split_btn.set_tooltip_text("Split view (F3)")
        header.pack_end(split_btn)

        tab_btn = Gtk.Button(icon_name="tab-new-symbolic")
        tab_btn.set_action_name("win.new-tab")
        tab_btn.set_tooltip_text("New tab (Ctrl+T)")
        header.pack_end(tab_btn)

        # --- tabs + terminal
        self.tab_view = Adw.TabView()
        self.tab_view.connect("close-page", self._on_close_page)
        self.tab_view.connect("notify::selected-page", self._on_tab_switched)
        tab_bar = Adw.TabBar(view=self.tab_view)

        self.term_panel = TerminalPanel(self)
        self.content_paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.content_paned.set_start_child(self.tab_view)
        self.content_paned.set_shrink_start_child(False)
        self.content_paned.set_shrink_end_child(False)
        self._terminal_visible = False

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.add_top_bar(tab_bar)
        toolbar_view.set_content(self.content_paned)

        # --- sidebar
        self.places = Places(self)
        split_view = Adw.OverlaySplitView(
            sidebar=self.places,
            content=toolbar_view,
            min_sidebar_width=cfg["window"]["sidebar_width"],
            max_sidebar_width=cfg["window"]["sidebar_width"] + 80,
        )

        self.toast_overlay = Adw.ToastOverlay(child=split_view)
        self.set_content(self.toast_overlay)

        self.open_new_tab(path or config.start_dir())

    # ------------------------------------------------------------- helpers

    @property
    def app(self):
        return self.get_application()

    def toast(self, message):
        self.toast_overlay.add_toast(Adw.Toast(title=message, timeout=3))

    def all_panes(self):
        panes = []
        for i in range(self.tab_view.get_n_pages()):
            panes.extend(self.tab_view.get_nth_page(i).get_child().panes)
        return panes

    def current_tab_content(self):
        page = self.tab_view.get_selected_page()
        return page.get_child() if page else None

    def set_active_pane(self, pane):
        if pane is self.active_pane:
            return
        if self.active_pane is not None:
            self.active_pane.remove_css_class("active-pane")
        self.active_pane = pane
        pane.add_css_class("active-pane")
        self._update_title(pane)

    def _update_title(self, pane):
        if pane.current_dir:
            path = pane.current_dir.get_path() or "/"
            name = os.path.basename(path) or "/"
            self.window_title.set_title(name)
            self.window_title.set_subtitle(
                path.replace(os.path.expanduser("~"), "~", 1)
            )

    def navigate_active(self, path):
        if self.active_pane:
            self.active_pane.navigate(path)

    def on_pane_location_changed(self, pane):
        # Update the tab title and window title.
        content = pane.get_ancestor(TabContent)
        if content is not None:
            page = self.tab_view.get_page(content)
            first = content.pane1
            if pane is first and page is not None:
                path = pane.current_dir.get_path() or "/"
                page.set_title(os.path.basename(path) or "/")
        if pane is self.active_pane:
            self._update_title(pane)
            self.term_panel.sync_directory(pane.current_dir.get_path())

    def launch_file(self, gfile):
        def done(_src, result):
            try:
                Gio.AppInfo.launch_default_for_uri_finish(result)
            except GLib.Error as e:
                self.toast(e.message)

        Gio.AppInfo.launch_default_for_uri_async(gfile.get_uri(), None, None, done)

    def on_ops_done(self, verb, count, errors):
        if errors:
            self.toast(errors[0])
        else:
            self.toast(f"{verb} {count} item{'s' if count != 1 else ''}")
        return False

    # ---------------------------------------------------------------- tabs

    def open_new_tab(self, path):
        content = TabContent(self, path)
        page = self.tab_view.append(content)
        p = content.pane1.current_dir.get_path() or "/"
        page.set_title(os.path.basename(p) or "/")
        self.tab_view.set_selected_page(page)
        self.set_active_pane(content.pane1)
        content.pane1.grab_view_focus()

    def _on_close_page(self, view, page):
        view.close_page_finish(page, True)
        if view.get_n_pages() == 0:
            self.close()
        return True

    def _on_tab_switched(self, *_a):
        content = self.current_tab_content()
        if content is not None:
            target = (
                self.active_pane
                if self.active_pane in content.panes
                else content.pane1
            )
            self.set_active_pane(target)

    # ------------------------------------------------------------ terminal

    def toggle_terminal_panel(self):
        if self._terminal_visible:
            self.hide_terminal_panel()
        else:
            self.content_paned.set_end_child(self.term_panel)
            self.content_paned.set_position(
                max(200, self.get_height() - 300)
            )
            self._terminal_visible = True
            cwd = self.active_pane.current_dir.get_path() if self.active_pane else None
            self.term_panel.ensure_spawned(cwd)
            self.term_panel.focus_terminal()

    def hide_terminal_panel(self):
        if self._terminal_visible:
            self.content_paned.set_end_child(None)
            self._terminal_visible = False
            if self.active_pane:
                self.active_pane.grab_view_focus()

    # -------------------------------------------------------------- actions

    def _add_action(self, name, callback, param_type=None):
        action = Gio.SimpleAction.new(name, param_type)
        action.connect("activate", callback)
        self.add_action(action)
        return action

    def _install_actions(self):
        pane = lambda: self.active_pane  # noqa: E731

        self._add_action("back", lambda *a: pane().go_back())
        self._add_action("forward", lambda *a: pane().go_forward())
        self._add_action("up", lambda *a: pane().go_up())
        self._add_action("home", lambda *a: pane().navigate(os.path.expanduser("~")))
        self._add_action("reload", lambda *a: pane().reload())

        self._add_action("new-tab", lambda *a: self.open_new_tab(
            pane().current_dir if pane() else config.start_dir()))
        self._add_action("close-tab", self._act_close_tab)
        self._add_action("split", lambda *a: self.current_tab_content().toggle_split())

        self._add_action("view-list", lambda *a: pane().set_view_mode("list"))
        self._add_action("view-grid", lambda *a: pane().set_view_mode("grid"))
        self._add_action("filter", lambda *a: pane().toggle_filter())
        self._add_action("edit-path", lambda *a: pane().edit_path())

        hidden = Gio.SimpleAction.new_stateful(
            "show-hidden", None,
            GLib.Variant.new_boolean(config.general("show_hidden")),
        )
        hidden.connect("activate", self._act_toggle_hidden)
        self.add_action(hidden)

        self._add_action("terminal-panel", lambda *a: self.toggle_terminal_panel())
        self._add_action("open-terminal", self._act_open_terminal)

        self._add_action("copy", lambda *a: self._clip(cut=False))
        self._add_action("cut", lambda *a: self._clip(cut=True))
        self._add_action("paste", self._act_paste)
        self._add_action("select-all", lambda *a: pane().select_all())
        self._add_action("invert-selection", lambda *a: pane().invert_selection())

        self._add_action("rename", self._act_rename)
        self._add_action("batch-rename", self._act_batch_rename)
        self._add_action("duplicate", self._act_duplicate)
        self._add_action("trash", self._act_trash)
        self._add_action("delete", self._act_delete)
        self._add_action("new-folder", self._act_new_folder)
        self._add_action("new-file", self._act_new_file)
        self._add_action("properties", self._act_properties)
        self._add_action("copy-path", self._act_copy_path)
        self._add_action("add-bookmark", self._act_add_bookmark)
        self._add_action("open-new-tab", self._act_open_selected_in_tab)

        self._add_action("open-with", self._act_open_with, GLib.VariantType.new("s"))
        self._add_action("run-custom", self._act_run_custom, GLib.VariantType.new("s"))

        self._add_action("open-config", self._act_open_config)
        self._add_action("reload-config", self._act_reload_config)
        self._add_action("shortcuts", lambda *a: dialogs.shortcuts(self))
        self._add_action("about", self._act_about)

    def _act_close_tab(self, *_a):
        page = self.tab_view.get_selected_page()
        if page is not None:
            self.tab_view.close_page(page)

    def _act_toggle_hidden(self, action, _p):
        new = not action.get_state().get_boolean()
        action.set_state(GLib.Variant.new_boolean(new))
        for p in self.all_panes():
            p.set_show_hidden(new)

    def _act_open_terminal(self, *_a):
        cwd = self.active_pane.current_dir.get_path() or "/"
        err = ops.open_terminal(config.terminal_command(), cwd)
        if err:
            self.toast(err)

    def _clip(self, cut):
        files = self.active_pane.selected_files()
        if files:
            self.app.clip_files = files
            self.app.clip_cut = cut
            verb = "Cut" if cut else "Copied"
            self.toast(f"{verb} {len(files)} item{'s' if len(files) != 1 else ''}")

    def _act_paste(self, *_a):
        files = self.app.clip_files
        if not files:
            return
        move = self.app.clip_cut
        dest = self.active_pane.current_dir.get_path()
        verb = "Moved" if move else "Copied"
        ops.transfer(
            files, dest, move,
            on_done=lambda errors: self.on_ops_done(verb, len(files), errors),
        )
        if move:
            self.app.clip_files = []
            self.app.clip_cut = False

    def _act_rename(self, *_a):
        files = self.active_pane.selected_files()
        if len(files) > 1:
            dialogs.batch_rename(self, files)
            return
        if not files:
            return
        gfile = files[0]

        def do(new_name):
            err = ops.rename(gfile, new_name)
            if err:
                self.toast(err)

        dialogs.prompt_text(self, "Rename", gfile.get_basename(), "Rename", do)

    def _act_batch_rename(self, *_a):
        files = self.active_pane.selected_files()
        if files:
            dialogs.batch_rename(self, files)

    def _act_duplicate(self, *_a):
        files = self.active_pane.selected_files()
        if not files:
            return
        dest = self.active_pane.current_dir.get_path()
        ops.transfer(
            files, dest, move=False,
            on_done=lambda errors: self.on_ops_done("Duplicated", len(files), errors),
        )

    def _act_trash(self, *_a):
        files = self.active_pane.selected_files()
        if not files:
            return
        errors = ops.trash(files)
        if errors:
            self.toast(errors[0])
        else:
            self.toast(f"Moved {len(files)} item{'s' if len(files) != 1 else ''} to trash")

    def _act_delete(self, *_a):
        files = self.active_pane.selected_files()
        if not files:
            return
        names = ", ".join(f.get_basename() for f in files[:3])
        if len(files) > 3:
            names += f" and {len(files) - 3} more"

        def do():
            ops.delete(
                files,
                on_done=lambda errors: self.on_ops_done("Deleted", len(files), errors),
            )

        dialogs.confirm(
            self,
            "Delete permanently?",
            f"{names} will be deleted. This cannot be undone.",
            "Delete",
            do,
        )

    def _act_new_folder(self, *_a):
        cwd = self.active_pane.current_dir.get_path()

        def do(name):
            err = ops.make_directory(cwd, name)
            if err:
                self.toast(err)

        dialogs.prompt_text(self, "New Folder", "", "Create", do)

    def _act_new_file(self, *_a):
        cwd = self.active_pane.current_dir.get_path()

        def do(name):
            err = ops.make_file(cwd, name)
            if err:
                self.toast(err)

        dialogs.prompt_text(self, "New File", "", "Create", do)

    def _act_properties(self, *_a):
        files = self.active_pane.selected_files()
        target = files[0] if files else self.active_pane.current_dir
        dialogs.properties(self, target)

    def _act_copy_path(self, *_a):
        files = self.active_pane.selected_files()
        if not files:
            files = [self.active_pane.current_dir]
        text = "\n".join(f.get_path() or f.get_uri() for f in files)
        self.get_clipboard().set(text)
        self.toast("Path copied")

    def _act_add_bookmark(self, *_a):
        path = self.active_pane.current_dir.get_path()
        name = os.path.basename(path) or path
        config.append_bookmark(name, path)
        self.places.refresh()
        self.toast(f"Bookmarked {name}")

    def _act_open_selected_in_tab(self, *_a):
        for info in self.active_pane.selected_items():
            if info_is_dir(info):
                self.open_new_tab(info_file(info))

    def _act_open_with(self, _action, param):
        app_info = Gio.DesktopAppInfo.new(param.get_string())
        files = self.active_pane.selected_files()
        if app_info and files:
            try:
                app_info.launch(files, None)
            except GLib.Error as e:
                self.toast(e.message)

    def _act_run_custom(self, _action, param):
        try:
            action_cfg = config.get()["actions"][int(param.get_string())]
        except (IndexError, ValueError):
            return
        err = ops.run_custom_action(
            action_cfg.get("command", ""),
            self.active_pane.selected_files(),
            self.active_pane.current_dir.get_path() or "/",
        )
        if err:
            self.toast(err)

    def _act_open_config(self, *_a):
        config.ensure_user_config()
        self.launch_file(Gio.File.new_for_path(config.CONFIG_FILE))

    def _act_reload_config(self, *_a):
        config.load()
        if config.load_error():
            self.toast(f"Config error: {config.load_error()}")
            return
        self.app.apply_theme()
        self.app.apply_accels()
        self.places.refresh()
        self.toast("Config reloaded")

    def _act_about(self, *_a):
        about = Adw.AboutDialog(
            application_name="hyprfm",
            version=__version__,
            comments="A fast, customizable file manager for Hyprland",
            website="https://github.com/iamanuclearwarhead/hyprfm",
            license_type=Gtk.License.MIT_X11,
        )
        about.present(self)

    # ---------------------------------------------------------------- menus

    def _build_main_menu(self):
        menu = Gio.Menu()

        s1 = Gio.Menu()
        s1.append("New Tab", "win.new-tab")
        s1.append("Split View", "win.split")
        menu.append_section(None, s1)

        s2 = Gio.Menu()
        s2.append("List View", "win.view-list")
        s2.append("Grid View", "win.view-grid")
        s2.append("Show Hidden Files", "win.show-hidden")
        s2.append("Filter", "win.filter")
        menu.append_section(None, s2)

        s3 = Gio.Menu()
        s3.append("Terminal Panel", "win.terminal-panel")
        s3.append("Open Terminal Here", "win.open-terminal")
        menu.append_section(None, s3)

        s4 = Gio.Menu()
        s4.append("Edit Config", "win.open-config")
        s4.append("Reload Config", "win.reload-config")
        menu.append_section(None, s4)

        s5 = Gio.Menu()
        s5.append("Keyboard Shortcuts", "win.shortcuts")
        s5.append("About hyprfm", "win.about")
        menu.append_section(None, s5)

        return menu

    def _custom_actions_section(self, items):
        section = Gio.Menu()
        content_type = items[0].get_content_type() if items else None
        for i, action_cfg in enumerate(config.get()["actions"]):
            patterns = action_cfg.get("mimetypes", [])
            if patterns and items:
                if not content_type or not any(
                    fnmatch.fnmatch(content_type, p) for p in patterns
                ):
                    continue
            elif patterns and not items:
                continue
            item = Gio.MenuItem.new(action_cfg.get("name", f"Action {i}"), None)
            item.set_action_and_target_value(
                "win.run-custom", GLib.Variant("s", str(i))
            )
            section.append_item(item)
        return section

    def build_item_menu(self, items):
        menu = Gio.Menu()
        single = len(items) == 1
        dirs = [i for i in items if info_is_dir(i)]

        s_open = Gio.Menu()
        s_open.append("Open", "win.open-selected")
        # win.open-selected handled through activate; simpler: reuse rename of
        # first item -- instead we register a tiny inline action below.
        self._ensure_open_selected_action()
        if single and not dirs:
            content_type = items[0].get_content_type()
            if content_type:
                apps = Gio.AppInfo.get_all_for_type(content_type)[:10]
                if apps:
                    submenu = Gio.Menu()
                    for app_info in apps:
                        app_id = app_info.get_id()
                        if not app_id:
                            continue
                        entry = Gio.MenuItem.new(app_info.get_name(), None)
                        entry.set_action_and_target_value(
                            "win.open-with", GLib.Variant("s", app_id)
                        )
                        submenu.append_item(entry)
                    s_open.append_submenu("Open With", submenu)
        if dirs:
            s_open.append("Open in New Tab", "win.open-new-tab")
        menu.append_section(None, s_open)

        s_clip = Gio.Menu()
        s_clip.append("Cut", "win.cut")
        s_clip.append("Copy", "win.copy")
        if self.app.clip_files:
            s_clip.append("Paste", "win.paste")
        menu.append_section(None, s_clip)

        s_edit = Gio.Menu()
        s_edit.append("Rename", "win.rename")
        if not single:
            s_edit.append("Batch Rename", "win.batch-rename")
        s_edit.append("Duplicate", "win.duplicate")
        menu.append_section(None, s_edit)

        s_rm = Gio.Menu()
        s_rm.append("Move to Trash", "win.trash")
        s_rm.append("Delete Permanently", "win.delete")
        menu.append_section(None, s_rm)

        s_misc = Gio.Menu()
        s_misc.append("Copy Path", "win.copy-path")
        menu.append_section(None, s_misc)

        custom = self._custom_actions_section(items)
        if custom.get_n_items():
            menu.append_section(None, custom)

        s_props = Gio.Menu()
        s_props.append("Properties", "win.properties")
        menu.append_section(None, s_props)
        return menu

    def _ensure_open_selected_action(self):
        if self.lookup_action("open-selected") is None:
            def do_open(*_a):
                for info in self.active_pane.selected_items():
                    self.active_pane.open_info(info)

            self._add_action("open-selected", do_open)

    def build_background_menu(self):
        menu = Gio.Menu()

        s_new = Gio.Menu()
        s_new.append("New Folder", "win.new-folder")
        s_new.append("New File", "win.new-file")
        if self.app.clip_files:
            s_new.append("Paste", "win.paste")
        menu.append_section(None, s_new)

        s_sel = Gio.Menu()
        s_sel.append("Select All", "win.select-all")
        menu.append_section(None, s_sel)

        s_misc = Gio.Menu()
        s_misc.append("Open Terminal Here", "win.open-terminal")
        s_misc.append("Add Bookmark", "win.add-bookmark")
        menu.append_section(None, s_misc)

        custom = self._custom_actions_section([])
        if custom.get_n_items():
            menu.append_section(None, custom)

        s_props = Gio.Menu()
        s_props.append("Properties", "win.properties")
        menu.append_section(None, s_props)
        return menu
