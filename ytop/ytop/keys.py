"""Keymap. Action -> key spec. Config can override. Pure + testable.

Key specs are small strings: "q", "Q", "enter", "space", "tab", "backtab",
"up", "down", "left", "right", "home", "end", "pgup", "pgdn", "f1".."f12",
"esc", single chars, or "C-x" for Ctrl+x. We match against curses key codes
in app.py; this module only defines defaults + name parsing.
"""

from __future__ import annotations

# action -> list of key specs (any one triggers)
DEFAULT_KEYMAP: dict[str, list[str]] = {
    "quit": ["q", "C-c"],
    "help": ["?", "f1"],
    "refresh": ["r"],
    "pause": ["space"],
    # tabs
    "tab_next": ["right", "tab", "l"],
    "tab_prev": ["left", "backtab", "h"],
    "tab_1": ["1"], "tab_2": ["2"], "tab_3": ["3"],
    "tab_4": ["4"], "tab_5": ["5"], "tab_6": ["6"],
    # navigation (no bare 'k' here: 'k' sends a custom signal on Processes)
    "move_up": ["up", "C-p"],
    "move_down": ["down", "j", "C-n"],
    "page_up": ["pgup", "C-b"],
    "page_down": ["pgdn", "C-f"],
    "home": ["home", "g"],
    "end": ["end", "G"],
    # processes
    "sort_next": ["s"],
    "sort_prev": ["S"],
    "sort_reverse": ["i", "I"],          # invert order
    "sort_cpu": ["c"], "sort_mem": ["m"], "sort_pid": ["p"], "sort_name": ["n"],
    "filter": ["/", "f"],
    "filter_clear": ["C-u"],
    "tree": ["t"],
    "kill_term": ["x", "del", "C-k"],    # SIGTERM
    "kill_kill": ["K", "C-x"],           # SIGKILL
    "kill_signal": ["k"],                # choose custom signal
    "renice": ["R"],
    "detail": ["enter", "d"],            # per-process / per-tab full popup
    "tab_detail": ["D"],                # force tab-level full popup
    # popup mode
    "popup_toggle": ["P", "C-p"],        # overlay "running things"
    "popup_close": ["esc", "q"],
}

# ordered sort cycle
SORT_CYCLE = ["cpu", "mem", "pid", "name", "user", "state", "ppid", "threads", "command", "io"]


def build_keymap(overrides: dict[str, str] | None = None) -> dict[str, list[str]]:
    km = {k: list(v) for k, v in DEFAULT_KEYMAP.items()}
    if overrides:
        for action, key in overrides.items():
            km[action] = [key]
    return km
