# hyprfm

A fast, deeply customizable file manager built for Hyprland.
Dolphin's functionality, Nautilus' looks: GTK4 + libadwaita, native Wayland.

## Features

- Split view (F3) with an active-pane indicator, like Dolphin
- Tabs (Ctrl+T), middle-click a folder to open it in a new tab
- List and grid views (Ctrl+1 / Ctrl+2), sortable columns, rubber-band selection
- Breadcrumb path bar; Ctrl+L for an editable location bar
- Embedded terminal panel (F4) that follows your navigation, external terminal on Shift+F4
- Batch rename with live preview (`#` counters, `{name}` placeholder)
- Full file operations: copy/cut/paste, trash, permanent delete, duplicate, rename, new file/folder, drag-and-drop
- Name filter (Ctrl+F), hidden files toggle (Ctrl+H), invert selection
- Sidebar with places, custom bookmarks and mounted devices
- Open With menu, custom context-menu actions (like Dolphin service menus)
- Properties dialog, copy path, free-space indicator
- Live directory monitoring - changes on disk show up immediately

## Customization

Everything lives in `~/.config/hyprfm/config.toml` (created on first run):

- **Every keybinding** is rebindable under `[keybindings]` (GTK accelerator syntax)
- **Accent color, font, icon sizes and arbitrary CSS** under `[appearance]`
- **Full theming** via `~/.config/hyprfm/style.css` (GTK4 CSS, loaded last so it wins)
- **Sidebar bookmarks** via `[[bookmarks]]` blocks
- **Custom context-menu actions** via `[[actions]]` blocks, with `%f` / `%F` / `%d`
  placeholders and optional mimetype filters:

  ```toml
  [[actions]]
  name = "Edit with GIMP"
  command = "gimp %f"
  mimetypes = ["image/*"]
  ```

- Behavior: single-click open, start directory, default view/sorting,
  directories-first, terminal command, date format, window size

Apply changes without restarting: menu, then Reload Config.

## Install

Dependencies (Arch):

```sh
sudo pacman -S gtk4 libadwaita python-gobject
sudo pacman -S vte4        # optional: embedded terminal panel
```

Run from the repo:

```sh
python -m hyprfm
```

Or install it:

```sh
pipx install .          # or: pip install --user .
hyprfm
```

To make it the default file manager:

```sh
cp hyprfm/data/hyprfm.desktop ~/.local/share/applications/
xdg-mime default hyprfm.desktop inode/directory
```

## Hyprland tips

```conf
# ~/.config/hypr/hyprland.conf
bind = $mainMod, E, exec, hyprfm

# Float the small dialogs
windowrulev2 = float, class:(dev.hyprfm.HyprFM), title:(Properties|Batch Rename|Keyboard Shortcuts)
```

hyprfm is plain GTK4/Wayland, so it inherits your GTK theme, cursor and
scaling settings. Set `GTK_THEME` or use `~/.config/hyprfm/style.css` to
restyle it completely.

## Keybindings (defaults)

| Key | Action |
| --- | --- |
| F3 | Toggle split view |
| F4 / Shift+F4 | Terminal panel / external terminal |
| F2 / Ctrl+F2 | Rename / batch rename |
| F5 | Reload |
| Ctrl+T / Ctrl+W | New / close tab |
| Ctrl+L | Edit path |
| Ctrl+F | Filter |
| Ctrl+H | Toggle hidden files |
| Ctrl+1 / Ctrl+2 | List / grid view |
| Ctrl+D | Duplicate |
| Delete / Shift+Delete | Trash / delete permanently |
| Ctrl+Shift+N / Ctrl+Shift+E | New folder / new file |
| Ctrl+B | Bookmark current folder |
| Alt+Left / Right / Up | Back / forward / up |
| Alt+Return | Properties |

All of these are rebindable.

## Roadmap

- Copy progress dialog for large transfers
- Undo for file operations
- Drag sources (drag out of hyprfm), thumbnailer integration
- Archive extract/compress helpers
- Trash browsing

## License

MIT
