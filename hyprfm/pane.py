"""FilePane: one browsable directory view (breadcrumbs, list/grid, filter,
status bar). A tab holds one pane, or two when split view is on."""

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from . import config, ops

ATTRIBUTES = ",".join(
    [
        "standard::name",
        "standard::display-name",
        "standard::type",
        "standard::icon",
        "standard::symbolic-icon",
        "standard::size",
        "standard::is-hidden",
        "standard::is-symlink",
        "standard::content-type",
        "time::modified",
        "thumbnail::path",
        "thumbnail::is-valid",
    ]
)


def info_file(info):
    return info.get_attribute_object("standard::file")


def info_is_dir(info):
    return info.get_file_type() == Gio.FileType.DIRECTORY


class FilePane(Gtk.Box):
    def __init__(self, win, path):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.add_css_class("file-pane")
        self.set_hexpand(True)
        self.set_vexpand(True)

        cfg = config.get()
        self.show_hidden = cfg["general"]["show_hidden"]
        self.filter_text = ""
        self.current_dir = None
        self.back_stack = []
        self.forward_stack = []
        self.on_location_changed = None
        self._popover = None

        self._build_pathbar()
        self._build_filterbar()
        self._build_views()
        self._build_statusbar()

        # Track focus so the window knows which pane is "active".
        focus = Gtk.EventControllerFocus()
        focus.connect("enter", lambda *a: self.win.set_active_pane(self))
        self.add_controller(focus)

        self.navigate(path, record=False)

    # ------------------------------------------------------------- path bar

    def _build_pathbar(self):
        self.path_stack = Gtk.Stack()
        self.path_stack.add_css_class("hyprfm-pathbar")

        self.crumbs_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.crumbs_box.add_css_class("hyprfm-crumbs")
        crumbs_scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
            vscrollbar_policy=Gtk.PolicyType.NEVER,
            child=self.crumbs_box,
        )
        crumbs_scroll.set_hexpand(True)

        crumbs_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        crumbs_row.append(crumbs_scroll)
        self.path_stack.add_named(crumbs_row, "crumbs")

        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.connect("activate", self._on_path_entry_activate)
        entry_key = Gtk.EventControllerKey()
        entry_key.connect("key-pressed", self._on_path_entry_key)
        self.path_entry.add_controller(entry_key)
        self.path_stack.add_named(self.path_entry, "entry")

        # Click on empty crumb area also opens the entry (like Dolphin).
        crumb_click = Gtk.GestureClick()
        crumb_click.connect("released", lambda *a: self.edit_path())
        crumbs_scroll.add_controller(crumb_click)

        self.append(self.path_stack)

    def _rebuild_crumbs(self):
        box = self.crumbs_box
        while (child := box.get_first_child()) is not None:
            box.remove(child)

        path = self.current_dir.get_path() or "/"
        home = os.path.expanduser("~")
        segments = []  # (label_or_None, icon_or_None, full_path)
        if path == home or path.startswith(home + os.sep):
            segments.append((None, "user-home-symbolic", home))
            rest = path[len(home):].strip(os.sep)
        else:
            segments.append((None, "drive-harddisk-symbolic", "/"))
            rest = path.strip(os.sep)
        acc = segments[0][2]
        if rest:
            for part in rest.split(os.sep):
                acc = os.path.join(acc, part)
                segments.append((part, None, acc))

        for i, (label, icon, full) in enumerate(segments):
            if i > 0:
                sep = Gtk.Label(label="/")
                sep.add_css_class("dim-label")
                box.append(sep)
            btn = Gtk.Button()
            if icon:
                btn.set_icon_name(icon)
            else:
                btn.set_label(label)
            btn.add_css_class("flat")
            btn.add_css_class("hyprfm-crumb")
            if i == len(segments) - 1:
                btn.add_css_class("hyprfm-crumb-current")
            btn.connect("clicked", lambda _b, p=full: self.navigate(p))
            box.append(btn)

    def edit_path(self):
        self.path_entry.set_text(self.current_dir.get_path() or "")
        self.path_stack.set_visible_child_name("entry")
        self.path_entry.grab_focus()
        self.path_entry.set_position(-1)

    def _on_path_entry_activate(self, entry):
        self.path_stack.set_visible_child_name("crumbs")
        self.navigate(entry.get_text().strip())

    def _on_path_entry_key(self, _c, keyval, _kc, _state):
        if keyval == Gdk.KEY_Escape:
            self.path_stack.set_visible_child_name("crumbs")
            self.grab_view_focus()
            return True
        return False

    # ----------------------------------------------------------- filter bar

    def _build_filterbar(self):
        self.filter_entry = Gtk.SearchEntry(placeholder_text="Filter by name")
        self.filter_entry.set_hexpand(True)
        self.filter_entry.connect("search-changed", self._on_filter_changed)
        self.filter_entry.connect("stop-search", lambda *a: self.set_filter_visible(False))
        self.filter_bar = Gtk.SearchBar()
        self.filter_bar.set_child(self.filter_entry)
        self.filter_bar.connect_entry(self.filter_entry)
        self.append(self.filter_bar)

    def set_filter_visible(self, visible):
        self.filter_bar.set_search_mode(visible)
        if visible:
            self.filter_entry.grab_focus()
        else:
            self.filter_entry.set_text("")
            self.grab_view_focus()

    def toggle_filter(self):
        self.set_filter_visible(not self.filter_bar.get_search_mode())

    def _on_filter_changed(self, entry):
        self.filter_text = entry.get_text().casefold()
        self.filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_status()

    # ---------------------------------------------------------------- views

    def _build_views(self):
        cfg = config.get()
        self.dirlist = Gtk.DirectoryList(attributes=ATTRIBUTES)
        self.dirlist.set_monitored(True)
        self.dirlist.connect("notify::loading", self._on_loading_changed)

        self.filter = Gtk.CustomFilter.new(self._filter_func)
        filter_model = Gtk.FilterListModel(model=self.dirlist, filter=self.filter)

        # Column view is created first so its click-column sorter can drive
        # the sort model (shared with the grid view).
        self.column_view = Gtk.ColumnView()
        self.column_view.set_enable_rubberband(True)
        self.column_view.add_css_class("hyprfm-list")
        self.column_view.set_single_click_activate(cfg["general"]["single_click"])

        name_col = self._make_column("Name", self._setup_name_cell, self._bind_name_cell)
        name_col.set_expand(True)
        name_col.set_sorter(self._make_sorter(self._cmp_name))
        size_col = self._make_column("Size", self._setup_label_cell, self._bind_size_cell)
        size_col.set_fixed_width(110)
        size_col.set_sorter(self._make_sorter(self._cmp_size))
        date_col = self._make_column("Modified", self._setup_label_cell, self._bind_date_cell)
        date_col.set_fixed_width(190)
        date_col.set_sorter(self._make_sorter(self._cmp_mtime))
        for col in (name_col, size_col, date_col):
            self.column_view.append_column(col)

        sort_model = Gtk.SortListModel(
            model=filter_model, sorter=self.column_view.get_sorter()
        )
        self.selection = Gtk.MultiSelection(model=sort_model)
        self.selection.connect("selection-changed", lambda *a: self._update_status())
        self.selection.connect("items-changed", lambda *a: self._update_status())
        self.column_view.set_model(self.selection)
        self.column_view.connect("activate", self._on_activate)

        sort_cols = {"name": name_col, "size": size_col, "modified": date_col}
        initial = sort_cols.get(cfg["general"]["sort_by"], name_col)
        self.column_view.sort_by_column(initial, Gtk.SortType.ASCENDING)

        grid_factory = Gtk.SignalListItemFactory()
        grid_factory.connect("setup", self._setup_grid_cell)
        grid_factory.connect("bind", self._bind_grid_cell)
        self.grid_view = Gtk.GridView(model=self.selection, factory=grid_factory)
        self.grid_view.set_enable_rubberband(True)
        self.grid_view.set_max_columns(24)
        self.grid_view.add_css_class("hyprfm-grid")
        self.grid_view.set_single_click_activate(cfg["general"]["single_click"])
        self.grid_view.connect("activate", self._on_activate)

        self.view_stack = Gtk.Stack()
        for name, view in (("list", self.column_view), ("grid", self.grid_view)):
            scroll = Gtk.ScrolledWindow(child=view)
            scroll.set_vexpand(True)
            self.view_stack.add_named(scroll, name)
        self.view_mode = cfg["general"]["default_view"]
        if self.view_mode not in ("list", "grid"):
            self.view_mode = "list"
        self.view_stack.set_visible_child_name(self.view_mode)
        self.append(self.view_stack)

        for view in (self.column_view, self.grid_view):
            click = Gtk.GestureClick()
            click.set_button(0)
            click.connect("pressed", self._on_view_pressed, view)
            view.add_controller(click)

            drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
            drop.connect("drop", self._on_drop)
            view.add_controller(drop)

    def _make_column(self, title, setup, bind):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        return Gtk.ColumnViewColumn(title=title, factory=factory)

    def _make_sorter(self, cmp):
        def wrapped(a, b, *_):
            if config.general("directories_first"):
                da, db = info_is_dir(a), info_is_dir(b)
                if da != db:
                    return -1 if da else 1
            return cmp(a, b)

        return Gtk.CustomSorter.new(wrapped)

    @staticmethod
    def _cmp_name(a, b):
        ka = GLib.utf8_collate_key_for_filename(a.get_display_name(), -1)
        kb = GLib.utf8_collate_key_for_filename(b.get_display_name(), -1)
        return (ka > kb) - (ka < kb)

    @staticmethod
    def _cmp_size(a, b):
        return (a.get_size() > b.get_size()) - (a.get_size() < b.get_size())

    @staticmethod
    def _cmp_mtime(a, b):
        ta = a.get_attribute_uint64("time::modified")
        tb = b.get_attribute_uint64("time::modified")
        return (ta > tb) - (ta < tb)

    def _filter_func(self, info, *_):
        if not self.show_hidden and (
            info.get_is_hidden() or info.get_name().startswith(".")
        ):
            return False
        if self.filter_text and self.filter_text not in info.get_display_name().casefold():
            return False
        return True

    # cell factories -------------------------------------------------------

    def _setup_name_cell(self, _f, item):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon = Gtk.Image()
        icon.set_pixel_size(config.appearance("icon_size_list"))
        label = Gtk.Label(xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(icon)
        box.append(label)
        item.set_child(box)

    def _bind_name_cell(self, _f, item):
        box = item.get_child()
        info = item.get_item()
        box._list_item = item
        icon = box.get_first_child()
        label = icon.get_next_sibling()
        gicon = info.get_icon()
        if gicon:
            icon.set_from_gicon(gicon)
        label.set_label(info.get_display_name())

    def _setup_label_cell(self, _f, item):
        label = Gtk.Label(xalign=1)
        label.add_css_class("dim-label")
        label.add_css_class("numeric")
        item.set_child(label)

    def _bind_size_cell(self, _f, item):
        info = item.get_item()
        label = item.get_child()
        label._list_item = item
        if info_is_dir(info):
            label.set_label("—")
        else:
            label.set_label(GLib.format_size(info.get_size()))

    def _bind_date_cell(self, _f, item):
        info = item.get_item()
        label = item.get_child()
        label._list_item = item
        dt = info.get_modification_date_time()
        label.set_label(dt.format(config.general("date_format")) if dt else "")

    def _setup_grid_cell(self, _f, item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(4)
        box.set_margin_end(4)
        icon = Gtk.Image()
        icon.set_pixel_size(config.appearance("icon_size_grid"))
        label = Gtk.Label(justify=Gtk.Justification.CENTER)
        label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        label.set_lines(2)
        label.set_wrap(True)
        label.set_max_width_chars(15)
        box.append(icon)
        box.append(label)
        item.set_child(box)

    def _bind_grid_cell(self, _f, item):
        box = item.get_child()
        info = item.get_item()
        box._list_item = item
        icon = box.get_first_child()
        label = icon.get_next_sibling()
        thumb = info.get_attribute_byte_string("thumbnail::path")
        if thumb and info.get_attribute_boolean("thumbnail::is-valid"):
            icon.set_from_file(thumb)
        else:
            gicon = info.get_icon()
            if gicon:
                icon.set_from_gicon(gicon)
        label.set_label(info.get_display_name())
        label.set_tooltip_text(info.get_display_name())

    # ------------------------------------------------------------ statusbar

    def _build_statusbar(self):
        self.status_label = Gtk.Label(xalign=0)
        self.status_label.add_css_class("pane-status")
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.append(self.status_label)

    def _update_status(self):
        total = self.selection.get_n_items()
        items = self.selected_items()
        text = f"{total} item{'s' if total != 1 else ''}"
        if items:
            size = sum(i.get_size() for i in items if not info_is_dir(i))
            text += f"  ·  {len(items)} selected"
            if size:
                text += f" ({GLib.format_size(size)})"
        if self._free_space:
            text += f"  ·  {self._free_space} free"
        self.status_label.set_label(text)

    _free_space = ""

    def _query_free_space(self):
        try:
            fsinfo = self.current_dir.query_filesystem_info(
                "filesystem::free", None
            )
            self._free_space = GLib.format_size(
                fsinfo.get_attribute_uint64("filesystem::free")
            )
        except GLib.Error:
            self._free_space = ""

    # ------------------------------------------------------------ selection

    def selected_items(self):
        bitset = self.selection.get_selection()
        return [
            self.selection.get_item(bitset.get_nth(i))
            for i in range(bitset.get_size())
        ]

    def selected_files(self):
        return [info_file(i) for i in self.selected_items()]

    def select_all(self):
        self.selection.select_all()

    def invert_selection(self):
        current = self.selection.get_selection().copy()
        self.selection.select_all()
        for i in range(current.get_size()):
            self.selection.unselect_item(current.get_nth(i))

    # ----------------------------------------------------------- navigation

    def navigate(self, target, record=True):
        if isinstance(target, str):
            path = os.path.expanduser(target)
            if not os.path.isabs(path) and self.current_dir:
                path = os.path.join(self.current_dir.get_path() or "/", path)
            gfile = Gio.File.new_for_path(os.path.normpath(path))
        else:
            gfile = target
        ftype = gfile.query_file_type(Gio.FileQueryInfoFlags.NONE, None)
        if ftype != Gio.FileType.DIRECTORY:
            self.win.toast(f"Not a folder: {gfile.get_path()}")
            return
        if record and self.current_dir:
            self.back_stack.append(self.current_dir)
            self.forward_stack.clear()
        self.current_dir = gfile
        self.dirlist.set_file(gfile)
        self._rebuild_crumbs()
        self._query_free_space()
        self._update_status()
        if self.on_location_changed:
            self.on_location_changed(self)

    def go_back(self):
        if self.back_stack:
            self.forward_stack.append(self.current_dir)
            self.navigate(self.back_stack.pop(), record=False)

    def go_forward(self):
        if self.forward_stack:
            self.back_stack.append(self.current_dir)
            self.navigate(self.forward_stack.pop(), record=False)

    def go_up(self):
        parent = self.current_dir.get_parent()
        if parent:
            self.navigate(parent)

    def reload(self):
        self.dirlist.set_file(self.current_dir)
        self._query_free_space()

    def _on_loading_changed(self, dirlist, _p):
        if not dirlist.is_loading():
            error = dirlist.get_error()
            if error:
                self.win.toast(error.message)
            self._update_status()

    # -------------------------------------------------------------- actions

    def set_view_mode(self, mode):
        self.view_mode = mode
        self.view_stack.set_visible_child_name(mode)
        self.grab_view_focus()

    def set_show_hidden(self, show):
        self.show_hidden = show
        self.filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_status()

    def grab_view_focus(self):
        view = self.column_view if self.view_mode == "list" else self.grid_view
        view.grab_focus()

    def _on_activate(self, _view, position):
        info = self.selection.get_item(position)
        if info is None:
            return
        self.open_info(info)

    def open_info(self, info):
        gfile = info_file(info)
        ftype = gfile.query_file_type(Gio.FileQueryInfoFlags.NONE, None)
        if ftype == Gio.FileType.DIRECTORY:
            self.navigate(gfile)
        else:
            self.win.launch_file(gfile)

    # -------------------------------------------------- context menu / DnD

    def _pick_list_item(self, view, x, y):
        widget = view.pick(x, y, Gtk.PickFlags.DEFAULT)
        while widget is not None and widget is not view:
            if hasattr(widget, "_list_item"):
                return widget._list_item
            widget = widget.get_parent()
        return None

    def _on_view_pressed(self, gesture, _n, x, y, view):
        button = gesture.get_current_button()
        if button not in (2, 3):
            return
        self.win.set_active_pane(self)
        item = self._pick_list_item(view, x, y)
        if button == 2:
            if item is not None:
                info = item.get_item()
                if info_is_dir(info):
                    self.win.open_new_tab(info_file(info))
            return
        # Right click: fix up selection, then show the menu.
        if item is not None:
            pos = item.get_position()
            if not self.selection.is_selected(pos):
                self.selection.select_item(pos, True)
            menu = self.win.build_item_menu(self.selected_items())
        else:
            self.selection.unselect_all()
            menu = self.win.build_background_menu()
        self._show_menu(menu, view, x, y)

    def _show_menu(self, menu, view, x, y):
        if self._popover is not None:
            self._popover.unparent()
        popover = Gtk.PopoverMenu.new_from_model(menu)
        popover.set_parent(view)
        popover.set_has_arrow(False)
        popover.set_halign(Gtk.Align.START)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        popover.set_pointing_to(rect)
        self._popover = popover
        popover.popup()

    def _on_drop(self, _target, value, _x, _y):
        files = value.get_files()
        dest = self.current_dir.get_path()
        if not files or not dest:
            return False
        ops.transfer(
            files, dest, move=False,
            on_done=lambda errors: self.win.on_ops_done("Copied", len(files), errors),
        )
        return True
