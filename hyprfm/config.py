import copy
import os
import shutil
import tomllib

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "hyprfm"
)
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.toml")
USER_CSS_FILE = os.path.join(CONFIG_DIR, "style.css")
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

DEFAULTS = {
    "general": {
        "start_dir": "~",
        "show_hidden": False,
        "default_view": "list",
        "sort_by": "name",
        "directories_first": True,
        "single_click": False,
        "terminal": "",
        "terminal_sync": True,
        "date_format": "%d %b %Y  %H:%M",
    },
    "window": {
        "width": 1160,
        "height": 720,
        "sidebar_width": 210,
    },
    "appearance": {
        "accent": "#3584e4",
        "font": "",
        "icon_size_list": 16,
        "icon_size_grid": 64,
        "css": "",
    },
    "places": {
        "special_dirs": [
            "documents",
            "downloads",
            "music",
            "pictures",
            "videos",
            "desktop",
        ],
    },
    "keybindings": {
        "back": "<Alt>Left",
        "forward": "<Alt>Right",
        "up": "<Alt>Up",
        "home": "<Alt>Home",
        "reload": "F5",
        "new-tab": "<Ctrl>t",
        "close-tab": "<Ctrl>w",
        "split": "F3",
        "terminal-panel": "F4",
        "open-terminal": "<Shift>F4",
        "edit-path": "<Ctrl>l",
        "filter": "<Ctrl>f",
        "show-hidden": "<Ctrl>h",
        "view-list": "<Ctrl>1",
        "view-grid": "<Ctrl>2",
        "copy": "<Ctrl>c",
        "cut": "<Ctrl>x",
        "paste": "<Ctrl>v",
        "select-all": "<Ctrl>a",
        "invert-selection": "<Ctrl><Shift>a",
        "rename": "F2",
        "batch-rename": "<Ctrl>F2",
        "duplicate": "<Ctrl>d",
        "trash": "Delete",
        "delete": "<Shift>Delete",
        "new-folder": "<Ctrl><Shift>n",
        "new-file": "<Ctrl><Shift>e",
        "properties": "<Alt>Return",
        "copy-path": "<Ctrl><Shift>c",
        "add-bookmark": "<Ctrl>b",
    },
    "bookmarks": [],
    "actions": [],
}

_config = None
_load_error = None


def _deep_merge(base, override):
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def ensure_user_config():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_FILE):
        shutil.copy(os.path.join(DATA_DIR, "config.default.toml"), CONFIG_FILE)


def load():
    global _config, _load_error
    _load_error = None
    user = {}
    try:
        with open(CONFIG_FILE, "rb") as f:
            user = tomllib.load(f)
    except FileNotFoundError:
        pass
    except (tomllib.TOMLDecodeError, OSError) as e:
        _load_error = str(e)
    _config = _deep_merge(DEFAULTS, user)
    return _config


def get():
    if _config is None:
        load()
    return _config


def load_error():
    return _load_error


def general(key):
    return get()["general"][key]


def appearance(key):
    return get()["appearance"][key]


def start_dir():
    return os.path.expanduser(general("start_dir"))


def terminal_command():
    cmd = general("terminal")
    if cmd:
        return cmd
    for candidate in ("kitty", "foot", "alacritty", "wezterm", "ghostty",
                      "gnome-terminal", "konsole", "xterm"):
        if shutil.which(candidate):
            return candidate
    return "xterm"


def append_bookmark(name, path):
    ensure_user_config()
    block = f'\n[[bookmarks]]\nname = "{name}"\npath = "{path}"\n'
    with open(CONFIG_FILE, "a", encoding="utf-8") as f:
        f.write(block)
    load()
