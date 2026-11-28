# hyprfm

a fast, deeply customizable file manager built for hyprland.
dolphin's functionality, nautilus' looks: gtk4 + libadwaita, native wayland.

## features

- split view (f3) with an active-pane indicator, like dolphin
- tabs (ctrl+t), middle-click a folder to open it in a new tab
- list and grid views (ctrl+1 / ctrl+2), sortable columns, rubber-band selection
- breadcrumb path bar; ctrl+l for an editable location bar
- embedded terminal panel (f4) that follows your navigation, external terminal on shift+f4
- batch rename with live preview (`#` counters, `{name}` placeholder)
- full file operations: copy/cut/paste, trash, permanent delete, duplicate, rename, new file/folder, drag-and-drop
- name filter (ctrl+f), hidden files toggle (ctrl+h), invert selection
- sidebar with places, custom bookmarks and mounted devices
- open with menu, custom context-menu actions (like dolphin service menus)
- properties dialog, copy path, free-space indicator
- live directory monitoring: changes on disk show up immediately

## customization

everything lives in `~/.config/hyprfm/config.toml` (created on first run):

- **every keybinding** is rebindable under `[keybindings]` (gtk accelerator syntax)
- **accent color, font, icon sizes and arbitrary css** under `[appearance]`
- **full theming** via `~/.config/hyprfm/style.css` (gtk4 css, loaded last so it wins)
- **sidebar places** under `[places]` (`special_dirs` selects which xdg user directories to show)
- **sidebar bookmarks** via `[[bookmarks]]` blocks
- **custom context-menu actions** via `[[actions]]` blocks, with `%f` / `%F` / `%d`
  placeholders and optional mimetype filters:

  ```toml
  [[actions]]
  name = "edit with gimp"
  command = "gimp %f"
  mimetypes = ["image/*"]
  ```

- behavior: single-click open, start directory, default view/sorting,
  directories-first, terminal command, date format, window size

apply changes without restarting: menu, then reload config.

## install

dependencies (arch):

```sh
sudo pacman -S gtk4 libadwaita python-gobject
sudo pacman -S vte4        # optional: embedded terminal panel
```

run from the repo:

```sh
python -m hyprfm
```

or install it:

```sh
pipx install .          # or: pip install --user .
hyprfm
```

to make it the default file manager:

```sh
cp hyprfm/data/hyprfm.desktop ~/.local/share/applications/
xdg-mime default hyprfm.desktop inode/directory
```

## hyprland tips

```conf
# ~/.config/hypr/hyprland.conf
bind = $mainMod, e, exec, hyprfm

# float the small dialogs
windowrulev2 = float, class:(dev.hyprfm.HyprFM), title:(Properties|Batch Rename|Keyboard Shortcuts)
```

hyprfm is plain gtk4/wayland, so it inherits your gtk theme, cursor and
scaling settings. set `GTK_THEME` or use `~/.config/hyprfm/style.css` to
restyle it completely.

## keybindings (defaults)

| key | action |
| --- | --- |
| f3 | toggle split view |
| f4 / shift+f4 | terminal panel / external terminal |
| f2 / ctrl+f2 | rename / batch rename |
| f5 | reload |
| ctrl+t / ctrl+w | new / close tab |
| ctrl+l | edit path |
| ctrl+f | filter |
| ctrl+h | toggle hidden files |
| ctrl+1 / ctrl+2 | list / grid view |
| ctrl+d | duplicate |
| delete / shift+delete | trash / delete permanently |
| ctrl+shift+n / ctrl+shift+e | new folder / new file |
| ctrl+b | bookmark current folder |
| alt+left / right / up | back / forward / up |
| alt+return | properties |

all of these are rebindable.

## roadmap

- copy progress dialog for large transfers
- undo for file operations
- drag sources (drag out of hyprfm), thumbnailer integration
- archive extract/compress helpers
- trash browsing

## license

mit
