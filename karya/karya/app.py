"""Application state + curses event loop + key handling.

Single-threaded, no timers: render, read one key, repeat. A todo list has
no live data, so there's nothing to refresh on a clock. Every mutation is
saved immediately (atomic write) via store.save().
"""

from __future__ import annotations

import curses
import time

from . import keys, model, render, store

_PAGE_STEP = 10

# curses key code -> our spec name. Built once; curses constants are ints.
_SPECIAL = {
    curses.KEY_UP: "up",
    curses.KEY_DOWN: "down",
    curses.KEY_LEFT: "left",
    curses.KEY_RIGHT: "right",
    curses.KEY_HOME: "home",
    curses.KEY_END: "end",
    curses.KEY_PPAGE: "pgup",
    curses.KEY_NPAGE: "pgdn",
    curses.KEY_DC: "del",
    curses.KEY_BACKSPACE: "backspace",
    curses.KEY_ENTER: "enter",
    10: "enter",      # \n
    13: "enter",      # \r
    9: "tab",
    27: "esc",
    127: "backspace",
    8: "backspace",
    32: "space",
}


def key_name(ch: int) -> str | None:
    """Translate a curses key code into a key spec string (or None)."""
    if ch < 0:
        return None
    if ch in _SPECIAL:
        return _SPECIAL[ch]
    if curses.KEY_F1 <= ch <= curses.KEY_F63:
        return f"f{ch - curses.KEY_F0}"
    if 1 <= ch <= 26:  # Ctrl+letter
        return "C-" + chr(ch + ord("a") - 1)
    if 32 <= ch < 127:
        return chr(ch)
    return None


class TodoApp:
    def __init__(self, stdscr, tasks: list[model.Task], store_path,
                 app_name: str = "karya", initial_status: str = "",
                 corrupt: bool = False, corrupt_backed_up: bool = False):
        self.stdscr = stdscr
        self.tasks = tasks
        self.store_path = store_path
        self.app_name = app_name
        self.keymap = keys.DEFAULT_KEYMAP
        self.running = True

        self.selected = 0
        self.top = 0

        # modal state
        self.mode = "none"          # none | add | help
        self.input_buffer = ""
        self.prompt = ""

        # status line
        self.status = initial_status
        self._status_until = time.monotonic() + 5.0 if initial_status else 0.0

        # corrupt-file protection
        self.corrupt = corrupt
        self._backed_up = corrupt_backed_up

    # ---------------- persistence ----------------
    def _save(self) -> None:
        if self.corrupt and not self._backed_up:
            if store.backup(self.store_path) is not None:
                self._backed_up = True
        try:
            store.save(self.store_path, self.tasks)
        except OSError as e:
            self.set_status(f"could not save: {e}", 5.0)

    # ---------------- status ----------------
    def set_status(self, msg: str, seconds: float = 3.0) -> None:
        self.status = msg
        self._status_until = time.monotonic() + seconds

    def _clear_status_if_expired(self, now: float) -> None:
        if self.status and now >= self._status_until:
            self.status = ""

    # ---------------- main loop ----------------
    def loop(self) -> None:
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self.stdscr.keypad(True)
        try:
            curses.set_escdelay(25)
        except (curses.error, AttributeError):
            pass

        while self.running:
            self._clear_status_if_expired(time.monotonic())
            self.top = render.render(
                self.stdscr, self.tasks, self.selected, self.top,
                self.mode, self.input_buffer, self.prompt,
                self.status, self.app_name,
            )
            try:
                ch = self.stdscr.getch()
            except KeyboardInterrupt:
                break
            self.handle_key(ch)

    # ---------------- key handling ----------------
    def handle_key(self, ch: int) -> None:
        if ch == curses.KEY_RESIZE:
            return
        if self.mode == "add":
            self._handle_add_key(ch)
            return

        spec = key_name(ch)
        if spec is None:
            return

        if self.mode == "help":
            # any key closes help; q/esc/? also just closes
            self.mode = "none"
            return

        action = keys.match(spec, self.keymap)
        if action:
            self._dispatch(action)

    def _dispatch(self, action: str) -> None:
        n = len(self.tasks)

        if action == "quit":
            self.running = False
            return
        if action == "help":
            self.mode = "help"
            return

        # navigation
        if action == "move_up":
            self.selected = model.clamp_index(self.selected - 1, n); return
        if action == "move_down":
            self.selected = model.clamp_index(self.selected + 1, n); return
        if action == "page_up":
            self.selected = model.clamp_index(self.selected - _PAGE_STEP, n); return
        if action == "page_down":
            self.selected = model.clamp_index(self.selected + _PAGE_STEP, n); return
        if action == "home":
            self.selected = 0; return
        if action == "end":
            self.selected = max(0, n - 1); return

        # tasks
        if action == "toggle":
            if model.toggle_task(self.tasks, self.selected):
                self._save()
            return
        if action == "add":
            self.mode = "add"
            self.input_buffer = ""
            self.prompt = "add: "
            return
        if action == "remove":
            if model.remove_task(self.tasks, self.selected):
                self.selected = model.clamp_index(self.selected, len(self.tasks))
                self._save()
                self.set_status("removed")
            return

    def _handle_add_key(self, ch: int) -> None:
        spec = key_name(ch)

        if spec == "esc":
            self._cancel_add(); return
        if spec == "enter":
            self._submit_add(); return
        if spec == "backspace":
            self.input_buffer = self.input_buffer[:-1]; return
        if spec == "C-u":
            self.input_buffer = ""; return
        # printable ASCII
        if 32 <= ch < 127:
            self.input_buffer += chr(ch); return
        # ignore everything else (arrows, tabs, ctrl, non-ASCII in v0.1)

    def _submit_add(self) -> None:
        text = self.input_buffer
        if model.add_task(self.tasks, text):
            self.selected = len(self.tasks) - 1   # jump to the new task
            self._save()
            self.set_status("added")
        else:
            self.set_status("empty task ignored")
        self._reset_input()

    def _cancel_add(self) -> None:
        self._reset_input()

    def _reset_input(self) -> None:
        self.mode = "none"
        self.input_buffer = ""
        self.prompt = ""


def run(stdscr, tasks: list[model.Task], store_path,
        app_name: str = "karya", initial_status: str = "",
        corrupt: bool = False) -> None:
    app = TodoApp(stdscr, tasks, store_path, app_name=app_name,
                  initial_status=initial_status, corrupt=corrupt)
    app.loop()
