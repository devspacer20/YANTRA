"""Config loading. XDG-conformant. Pure stdlib (tomllib on 3.11+).

Config file: $XDG_CONFIG_HOME/ytop/config.toml  (default ~/.config/ytop/config.toml)

Everything has a sensible default; a missing/broken config never crashes.
CLI flags override config. Keep it tiny and easy to read.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore

from .theme import DEFAULT_THEME

# Sort keys offered on the Processes tab.
SORT_KEYS = ("cpu", "mem", "pid", "name", "user", "state", "ppid", "threads", "command", "io")

TABS = ("processes", "cpu", "memory", "disk", "network", "system")


def config_dir() -> str:
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(xdg, "ytop")


def default_config_path() -> str:
    return os.path.join(config_dir(), "config.toml")


@dataclass
class Config:
    refresh_ms: int = 1000            # live refresh interval
    sort_key: str = "cpu"             # default sort on Processes tab
    sort_reverse: bool = True         # descending by default
    filter: str = ""                  # initial filter
    tab: str = "processes"            # initial tab
    theme: str = DEFAULT_THEME
    mouse: bool = True
    color: bool = True
    unicode: bool = True              # block/sparkline glyphs vs ASCII
    show_kernel_threads: bool = True
    tree: bool = False                # process tree view
    confirm_kill: bool = True
    popup: bool = False
    # keymap overrides: action -> key string (applied on top of defaults)
    keymap: dict[str, str] = field(default_factory=dict)
    # theme role overrides: role -> [fg, bg]
    theme_overrides: dict[str, tuple[str, str]] = field(default_factory=dict)

    def clamp_refresh(self) -> int:
        return max(100, min(60000, int(self.refresh_ms)))


def _as_bool(v: Any, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return default


def load_config(path: str | None = None) -> Config:
    """Load Config from TOML; fall back to defaults on any error."""
    cfg = Config()
    p = path or default_config_path()
    if not p or not os.path.isfile(p) or tomllib is None:
        return cfg
    try:
        with open(p, "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, ValueError):
        return cfg
    if not isinstance(data, dict):
        return cfg
    _apply(cfg, data)
    return cfg


def _apply(cfg: Config, data: dict) -> None:
    g = data.get("general", data)  # allow flat or [general] table
    if isinstance(g, dict):
        if "refresh_ms" in g:
            try: cfg.refresh_ms = int(g["refresh_ms"])
            except (ValueError, TypeError): pass
        if "sort_key" in g and g["sort_key"] in SORT_KEYS:
            cfg.sort_key = str(g["sort_key"])
        if "sort_reverse" in g:
            cfg.sort_reverse = _as_bool(g["sort_reverse"], cfg.sort_reverse)
        if "tab" in g and g["tab"] in TABS:
            cfg.tab = str(g["tab"])
        if "theme" in g:
            cfg.theme = str(g["theme"])
        if "mouse" in g:
            cfg.mouse = _as_bool(g["mouse"], cfg.mouse)
        if "color" in g:
            cfg.color = _as_bool(g["color"], cfg.color)
        if "unicode" in g:
            cfg.unicode = _as_bool(g["unicode"], cfg.unicode)
        if "show_kernel_threads" in g:
            cfg.show_kernel_threads = _as_bool(g["show_kernel_threads"], cfg.show_kernel_threads)
        if "tree" in g:
            cfg.tree = _as_bool(g["tree"], cfg.tree)
        if "confirm_kill" in g:
            cfg.confirm_kill = _as_bool(g["confirm_kill"], cfg.confirm_kill)

    keys = data.get("keymap")
    if isinstance(keys, dict):
        cfg.keymap = {str(k): str(v) for k, v in keys.items()}

    t = data.get("theme_overrides")
    if isinstance(t, dict):
        for role, pair in t.items():
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                cfg.theme_overrides[str(role)] = (str(pair[0]), str(pair[1]))
