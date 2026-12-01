"""Color themes. Named presets; config can override individual roles.

Roles map to curses color names. `curses` colors: black red green yellow blue
magenta cyan white + `-1` (default). We degrade gracefully on low-color
terminals and honor NO_COLOR.
"""

from __future__ import annotations

import os

# role -> (foreground, background)
ROLES = (
    "border", "title", "header", "text", "dim", "selected",
    "cpu", "mem", "disk", "net", "ok", "warn", "crit", "accent",
    "tab", "tab_active", "footer", "popup",
)

_COLOR_NAMES = {
    "black": 0, "red": 1, "green": 2, "yellow": 3, "blue": 4,
    "magenta": 5, "cyan": 6, "white": 7, "default": -1, "-1": -1,
}

THEMES: dict[str, dict[str, tuple[str, str]]] = {
    "default": {
        "border": ("cyan", "default"),
        "title": ("cyan", "default"),
        "header": ("black", "cyan"),
        "text": ("white", "default"),
        "dim": ("white", "default"),
        "selected": ("black", "cyan"),
        "cpu": ("green", "default"),
        "mem": ("blue", "default"),
        "disk": ("magenta", "default"),
        "net": ("yellow", "default"),
        "ok": ("green", "default"),
        "warn": ("yellow", "default"),
        "crit": ("red", "default"),
        "accent": ("magenta", "default"),
        "tab": ("cyan", "default"),
        "tab_active": ("black", "cyan"),
        "footer": ("black", "cyan"),
        "popup": ("white", "black"),
    },
    "mono": {r: ("white", "default") for r in ROLES} | {
        "header": ("black", "white"), "selected": ("black", "white"),
        "tab_active": ("black", "white"), "footer": ("black", "white"),
        "popup": ("white", "black"),
    },
    "gruvbox": {
        "border": ("yellow", "default"),
        "title": ("yellow", "default"),
        "header": ("black", "yellow"),
        "text": ("white", "default"),
        "dim": ("white", "default"),
        "selected": ("black", "yellow"),
        "cpu": ("green", "default"),
        "mem": ("blue", "default"),
        "disk": ("magenta", "default"),
        "net": ("red", "default"),
        "ok": ("green", "default"),
        "warn": ("yellow", "default"),
        "crit": ("red", "default"),
        "accent": ("magenta", "default"),
        "tab": ("yellow", "default"),
        "tab_active": ("black", "yellow"),
        "footer": ("black", "yellow"),
        "popup": ("white", "black"),
    },
    "nord": {
        "border": ("cyan", "default"),
        "title": ("blue", "default"),
        "header": ("black", "blue"),
        "text": ("white", "default"),
        "dim": ("cyan", "default"),
        "selected": ("black", "blue"),
        "cpu": ("green", "default"),
        "mem": ("cyan", "default"),
        "disk": ("magenta", "default"),
        "net": ("yellow", "default"),
        "ok": ("green", "default"),
        "warn": ("yellow", "default"),
        "crit": ("red", "default"),
        "accent": ("magenta", "default"),
        "tab": ("blue", "default"),
        "tab_active": ("black", "blue"),
        "footer": ("black", "blue"),
        "popup": ("white", "black"),
    },
}

DEFAULT_THEME = "default"


def theme_names() -> list[str]:
    return sorted(THEMES)


def no_color() -> bool:
    return bool(os.environ.get("NO_COLOR"))


class Theme:
    """Resolved theme; `pairs` maps role -> curses pair number."""

    def __init__(self, name: str = DEFAULT_THEME,
                 overrides: dict[str, tuple[str, str]] | None = None,
                 color_enabled: bool = True):
        base = dict(THEMES.get(name, THEMES[DEFAULT_THEME]))
        if overrides:
            base.update(overrides)
        self.name = name if name in THEMES else DEFAULT_THEME
        self.roles = base
        self.color_enabled = color_enabled and not no_color()
        self.pairs: dict[str, int] = {r: 0 for r in ROLES}

    def apply(self, curses_mod) -> None:
        """Initialize curses color pairs. Safe on low-color terminals."""
        self.pairs = {r: 0 for r in ROLES}
        if not self.color_enabled:
            return
        try:
            if not curses_mod.has_colors():
                self.color_enabled = False
                return
            curses_mod.start_color()
            try:
                curses_mod.use_default_colors()
                default_bg = -1
            except curses_mod.error:
                default_bg = curses_mod.COLOR_BLACK
            ncolors = getattr(curses_mod, "COLORS", 8) or 8
            pair_no = 1
            for role in ROLES:
                fg_name, bg_name = self.roles.get(role, ("white", "default"))
                fg = _color_no(curses_mod, fg_name, ncolors)
                bg = _color_no(curses_mod, bg_name, ncolors)
                if bg == -1:
                    bg = default_bg
                try:
                    curses_mod.init_pair(pair_no, fg, bg)
                    self.pairs[role] = pair_no
                    pair_no += 1
                except curses_mod.error:
                    self.pairs[role] = 0
        except curses_mod.error:
            self.color_enabled = False

    def attr(self, curses_mod, role: str, extra: int = 0) -> int:
        if not self.color_enabled:
            return extra
        return curses_mod.color_pair(self.pairs.get(role, 0)) | extra


def _color_no(curses_mod, name: str, ncolors: int) -> int:
    key = name.strip().lower()
    if key in ("default", "-1", ""):
        return -1
    n = _COLOR_NAMES.get(key)
    if n is None:
        return -1
    if n >= ncolors:  # low-color terminal
        return curses_mod.COLOR_WHITE if ncolors <= 8 else n
    return n
