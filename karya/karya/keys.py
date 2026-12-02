"""Keymap. action -> key specs. Pure + testable.

Key specs are small strings: "enter", "esc", "space", "tab", "backtab",
"up", "down", "left", "right", "home", "end", "pgup", "pgdn", "del",
"backspace", "f1".."f63", single characters, or "C-x" for Ctrl+x.
`app.py` translates curses key codes into these specs; this module only
holds defaults + matching. Nothing here needs curses.
"""

from __future__ import annotations

DEFAULT_KEYMAP: dict[str, list[str]] = {
    # global
    "quit": ["q", "esc", "C-c"],
    "help": ["?", "f1"],
    # navigation
    "move_up": ["up", "k", "C-p"],
    "move_down": ["down", "j", "C-n"],
    "page_up": ["pgup", "C-b"],
    "page_down": ["pgdn", "C-f"],
    "home": ["home", "g"],
    "end": ["end", "G"],
    # tasks
    "toggle": ["enter"],            # mark work done (and undone)
    "add": ["a", "n", "+"],         # add a task
    "remove": ["d", "x", "del"],    # remove a task
}


def match(spec: str | None, keymap: dict[str, list[str]]) -> str | None:
    """Return the action bound to `spec`, or None."""
    if spec is None:
        return None
    for action, keys in keymap.items():
        if spec in keys:
            return action
    return None
